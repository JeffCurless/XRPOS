# MIT License with Commons Clause
#
# Copyright (c) 2026 Jeff Curless
#
# Required Notice: Copyright (c) 2026 Jeff Curless.
#
# This software is licensed under the MIT License, subject to the Commons Clause
# License Condition v1.0. You may use, copy, modify, and distribute this software,
# but you may not sell the software itself, offer it as a paid service, or use it
# in a product or service whose value derives substantially from the software
# without prior written permission from the copyright holder.

"""The Python pcode VM, used by the simulator.

It must behave exactly like the C VM on the robot (src/vm/xvm.c): same limits, same
32-bit arithmetic, same messages.  Change both together.

run() is a generator.  It yields a number of milliseconds whenever time should
pass, so the caller owns the clock and no threads are needed.
"""

import math
import struct
from collections.abc import Callable, Generator
from typing import Protocol

from . import lang
from .pcode import CALL_MAX, INSTR_PER_MS, OPCODE, OPERANDS, STACK_MAX, Program

_F32 = struct.Struct("<f")
UNSET = math.nan                # a variable that has no value yet; no sum can give it
FLT_MIN = 2.0 ** -126           # the RP2040 rounds anything smaller to 0
WHOLE_MAX = 16777216.0          # past this a float32 cannot count in ones


class VMError(Exception):
    """The program did something wrong while running."""

    def __init__(self, line: int, message: str) -> None:
        super().__init__(f"Line {line}: {message}")
        self.line = line
        self.message = message


class _Fault(Exception):
    pass


class Host(Protocol):
    """Does the robot's work.

    It can also have tick_ms: how long INSTR_PER_MS instructions, or one print,
    really take (default 1).
    """

    def call(self, fid: int, args: list[float], /) -> Generator[int, None, float]:
        """Do robot function fid: yield milliseconds, return a number."""

    def print(self, text: str, /) -> None:
        """One finished line of output."""


def f32(x: float) -> float:
    """Round to a 32-bit float, as the robot does after every operation."""
    try:
        v: float = _F32.unpack(_F32.pack(x))[0]
    except OverflowError:
        raise _Fault("the answer is too big") from None
    if not math.isfinite(v):
        raise _Fault("the answer is too big")
    return 0.0 if abs(v) < FLT_MIN else v


def fmt(v: float) -> str:
    return f"{v + 0.0:.6g}"


def fmt_fixed(v: float, places: int) -> str:
    # 999999995904 is 1e12 as a 32-bit float
    return fmt(v) if abs(v) >= 999999995904 else f"{v + 0.0:.{places}f}"


def _mod(a: float, b: float) -> float:
    if b == 0:
        raise _Fault("cannot divide by zero")
    m = math.fmod(a, b)
    if m != 0 and (m < 0) != (b < 0):
        m = f32(m + b)
    return f32(m)


def _div(a: float, b: float) -> float:
    if b == 0:
        raise _Fault("cannot divide by zero")
    return f32(a / b)


def _fdiv(a: float, b: float) -> float:
    m = _mod(a, b)
    return float(math.floor(f32(f32(f32(a - m) / b) + 0.5)))


def _pow(a: float, b: float) -> float:
    if b != math.floor(b) or abs(b) > 32:
        raise _Fault("** only works with whole powers from -32 to 32")
    r = 1.0
    for _ in range(int(abs(b))):
        r = f32(r * a)
    return _div(1.0, r) if b < 0 else r


def _round(x: float) -> float:
    f = math.floor(x)
    d = x - f
    if d > 0.5 or (d == 0.5 and f % 2 != 0):
        f += 1
    return float(f)


_BIN: dict[int, Callable[[float, float], float]] = {
    OPCODE["ADD"]: lambda a, b: f32(a + b),
    OPCODE["SUB"]: lambda a, b: f32(a - b),
    OPCODE["MUL"]: lambda a, b: f32(a * b),
    OPCODE["DIV"]: _div, OPCODE["FDIV"]: _fdiv,
    OPCODE["MOD"]: _mod, OPCODE["POW"]: _pow,
    OPCODE["EQ"]: lambda a, b: float(a == b),
    OPCODE["NE"]: lambda a, b: float(a != b),
    OPCODE["LT"]: lambda a, b: float(a < b),
    OPCODE["LE"]: lambda a, b: float(a <= b),
    OPCODE["GT"]: lambda a, b: float(a > b),
    OPCODE["GE"]: lambda a, b: float(a >= b),
}
_PURE: dict[int, Callable[..., float]] = {
    32: abs,
    33: lambda a, b: b if b < a else a,
    34: lambda a, b: b if b > a else a,
    35: lambda x: float(math.trunc(x)),
    36: _round,
}


def check_args(f: lang.Func, args: list[float]) -> None:
    for spec, v in zip(f.args, args):
        if spec.whole and v != math.floor(v):
            raise _Fault(f"{f.name}(): {spec.name} must be a whole number")
        if not spec.lo <= v <= spec.hi:
            raise _Fault(f"{f.name}(): {spec.name} must be between "
                         f"{fmt(spec.lo)} and {fmt(spec.hi)}, not {fmt(v)}")


class VM:
    """Runs one program."""

    def __init__(self, prog: Program, host: Host) -> None:
        self.prog = prog
        self.host = host
        self.pc = 0
        self.tick_ms: int = getattr(host, "tick_ms", 1)
        # For the simulator only; src/vm/xvm.c has nothing like it.  With trace on, run()
        # also yields 0 ms, with new_line set, just before it starts each source line.
        # It changes nothing that the program does.
        self.trace = False
        self.new_line = False

    @property
    def line(self) -> int:
        return self.prog.line_at(self.pc)

    def run(self) -> Generator[int, None, None]:
        try:
            yield from self._run()
        except _Fault as e:
            raise VMError(self.line, str(e)) from None

    def _run(self) -> Generator[int, None, None]:
        p = self.prog
        code = p.code
        st = [UNSET] * p.funcs[0].nlocals
        glob = [UNSET] * p.nglobals
        frames: list[tuple[int, int]] = []  # (return address, base of caller's locals)
        bp = 0
        pc = 0
        count = 0
        out: list[str] = []
        O = OPCODE
        (HALT, CONST, INT, LDG, STG, LDL, STL, POP) = (
            O[n] for n in "HALT CONST INT LDG STG LDL STL POP".split())
        (NEG, NOT, JMP, JZ, JZK, JNZK, CALL, RET, SYS, FORPREP, FORNEXT,
         PSTR, PNUM, PFIX, PNL) = (
            O[n] for n in ("NEG NOT JMP JZ JZK JNZK CALL RET SYS FORPREP FORNEXT "
                           "PSTR PNUM PFIX PNL").split())
        binop = _BIN
        # Only these addresses start a line.  The hidden jumps and returns after an "if"
        # that was skipped also have a line number, but of a line that did not run.
        starts = dict(p.lines) if self.trace else {}

        while True:
            self.pc = pc
            op = code[pc]
            fmt_ = OPERANDS[op]
            args = fmt_.unpack_from(code, pc + 1)
            pc += 1 + fmt_.size

            # A jump back to the top of a "while" has the line number of the top, which is
            # about to be reported itself.
            if self.pc in starts and not (
                    op == JMP and starts.get(args[0]) == starts[self.pc]):
                self.new_line = True
                yield 0

            count += 1
            if count >= INSTR_PER_MS:
                count = 0
                yield self.tick_ms

            if op in binop:
                b = st.pop()
                st[-1] = binop[op](st[-1], b)
            elif op == CONST:
                st.append(p.consts[args[0]])
            elif op == INT:
                st.append(float(args[0]))
            elif op in (LDG, LDL):
                v = glob[args[0]] if op == LDG else st[bp + args[0]]
                if v is UNSET:
                    raise _Fault("a variable is used here before it has a value")
                st.append(v)
            elif op == STG:
                glob[args[0]] = st.pop()
            elif op == STL:
                st[bp + args[0]] = st.pop()
            elif op == POP:
                st.pop()
            elif op == NEG:
                st[-1] = -st[-1]
            elif op == NOT:
                st[-1] = float(st[-1] == 0)
            elif op == JMP:
                pc = args[0]
            elif op == JZ:
                if st.pop() == 0:
                    pc = args[0]
            elif op in (JZK, JNZK):
                if (st[-1] == 0) == (op == JZK):
                    pc = args[0]
                else:
                    st.pop()
            elif op == CALL:
                f = p.funcs[args[0]]
                if len(frames) >= CALL_MAX:
                    raise _Fault("too many functions inside functions")
                frames.append((pc, bp))
                bp = len(st) - f.nparams
                st.extend([UNSET] * (f.nlocals - f.nparams))
                pc = f.addr
            elif op == RET:
                v = st.pop()
                del st[bp:]
                pc, bp = frames.pop()
                st.append(v)
            elif op == SYS:
                func = lang.BY_ID[args[0]]
                n = len(func.args)
                a = st[len(st) - n:] if n else []
                del st[len(st) - n:]
                check_args(func, a)
                if func.id in _PURE:
                    v = _PURE[func.id](*a)
                else:
                    v = yield from self.host.call(func.id, a)
                st.append(f32(v))
            elif op == FORPREP:
                base = bp + args[0]
                for v in st[base:base + 3]:
                    if v != math.floor(v) or abs(v) > WHOLE_MAX:
                        raise _Fault("range() needs whole numbers")
                if st[base + 2] == 0:
                    raise _Fault("range() cannot count in steps of 0")
            elif op == FORNEXT:
                base = bp + args[0]
                i, end, step = st[base:base + 3]
                if (i < end) if step > 0 else (i > end):
                    st[base] = f32(i + step)
                    st.append(i)
                else:
                    pc = args[1]
            elif op == PSTR:
                out.append(p.strings[args[0]])
            elif op == PNUM:
                out.append(fmt(st.pop()))
            elif op == PFIX:
                out.append(fmt_fixed(st.pop(), args[0]))
            elif op == PNL:
                self.host.print("".join(out))
                out.clear()
                yield self.tick_ms
            elif op == HALT:
                return

            if len(st) > STACK_MAX:
                raise _Fault("the program needs too much memory here")
