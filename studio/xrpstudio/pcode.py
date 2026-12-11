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

"""The .xpc program file: what the compiler writes and both VMs run.

All numbers are little-endian.

  Header, 20 bytes
    4s  magic "XVM1"
    B   format version
    B   flags (bit 0: the program calls button())
    H   size of the whole file
    I   CRC-32 of everything after this field
    B   number of global variables
    B   number of functions (function 0 is the main program)
    B   number of constants
    B   number of strings
    H   bytes of code
    H   entries in the line table
  Constants   float32 each
  Functions   H address, B parameters, B local slots (parameters included)
  Strings     B length, then UTF-8 bytes, one after another
  Code        one-byte opcode, then its operands
  Lines       H address, H source line; sorted by address
"""

import struct
import zlib
from dataclasses import dataclass, field

MAGIC = b"XVM1"
VERSION = 1
FLAG_USES_BUTTON = 0x01
MAX_FILE = 32768            # XVM_MAX_FILE in src/vm/xvm.h; the format allows 65535
OLD_MAX_FILE = 4096         # what XRPOS before 0.5.2 accepts
HEADER = struct.Struct("<4sBBHIBBBBHH")
CRC_FROM = 12               # the CRC covers bytes from here to the end

# Limits the VMs enforce while running.
STACK_MAX = 128             # values: local variables plus working space
CALL_MAX = 16               # functions inside functions
INSTR_PER_MS = 200          # both VMs let 1 ms pass per this many instructions

# name: (opcode, operand struct)
OPS = {
    "HALT": (0, ""), "CONST": (1, "B"), "INT": (2, "b"),
    "LDG": (3, "B"), "STG": (4, "B"), "LDL": (5, "B"), "STL": (6, "B"),
    "POP": (7, ""),
    "ADD": (8, ""), "SUB": (9, ""), "MUL": (10, ""), "DIV": (11, ""),
    "FDIV": (12, ""), "MOD": (13, ""), "POW": (14, ""),
    "NEG": (15, ""), "NOT": (16, ""),
    "EQ": (17, ""), "NE": (18, ""), "LT": (19, ""),
    "LE": (20, ""), "GT": (21, ""), "GE": (22, ""),
    "JMP": (23, "H"),       # jump
    "JZ": (24, "H"),        # pop; jump if it was 0
    "JZK": (25, "H"),       # if top is 0 jump and keep it, else pop it
    "JNZK": (26, "H"),      # if top is not 0 jump and keep it, else pop it
    "CALL": (27, "B"),      # arguments are on the stack, first one deepest
    "RET": (28, ""),        # pop the result, leave the function, push it
    "SYS": (29, "B"),       # lang.py function id; always pushes a result
    "FORPREP": (30, "B"),   # locals n, n+1, n+2 = counter, stop, step: check
    "FORNEXT": (31, "BH"),  # push the counter and step it, or jump if done
    "PSTR": (32, "B"),      # print a string
    "PNUM": (33, ""),       # pop and print a number
    "PFIX": (34, "B"),      # pop and print with this many decimals
    "PNL": (35, ""),        # end the printed line
}
OPCODE = {n: v[0] for n, v in OPS.items()}
OP_NAME = {v[0]: n for n, v in OPS.items()}
OPERANDS = {v[0]: struct.Struct("<" + v[1]) for v in OPS.values()}


class FormatError(Exception):
    """The file is not a program this version can run."""


@dataclass
class Function:
    addr: int
    nparams: int
    nlocals: int
    name: str = ""          # not stored in the file


@dataclass
class Program:
    nglobals: int = 0
    flags: int = 0
    consts: list[float] = field(default_factory=list)
    funcs: list[Function] = field(default_factory=list)
    strings: list[str] = field(default_factory=list)
    code: bytes = b""
    lines: list[tuple[int, int]] = field(default_factory=list)  # (address, source line)

    def to_bytes(self) -> bytes:
        body = bytearray()
        for c in self.consts:
            body += struct.pack("<f", c)
        for f in self.funcs:
            body += struct.pack("<HBB", f.addr, f.nparams, f.nlocals)
        for s in self.strings:
            raw = s.encode("utf-8")
            body += bytes([len(raw)]) + raw
        body += self.code
        for addr, line in self.lines:
            body += struct.pack("<HH", addr, line)
        counts = struct.pack("<BBBBHH", self.nglobals, len(self.funcs),
                             len(self.consts), len(self.strings),
                             len(self.code), len(self.lines))
        crc = zlib.crc32(counts + body)
        return (struct.pack("<4sBBHI", MAGIC, VERSION, self.flags,
                            HEADER.size + len(body), crc) + counts + bytes(body))

    @classmethod
    def from_bytes(cls, data: bytes) -> "Program":
        if len(data) < HEADER.size:
            raise FormatError("not an XRP program")
        (magic, ver, flags, size, crc, ng, nf, nc, ns, ncode, nl) = \
            HEADER.unpack_from(data)
        if magic != MAGIC:
            raise FormatError("not an XRP program")
        if ver != VERSION:
            raise FormatError("made by a different version of XRP Studio")
        if size != len(data) or zlib.crc32(data[CRC_FROM:]) != crc:
            raise FormatError("the program file is damaged")
        try:
            p = cls(nglobals=ng, flags=flags)
            o = HEADER.size
            p.consts = list(struct.unpack_from(f"<{nc}f", data, o))
            o += 4 * nc
            for _ in range(nf):
                p.funcs.append(Function(*struct.unpack_from("<HBB", data, o)))
                o += 4
            for _ in range(ns):
                n = data[o]
                p.strings.append(data[o + 1:o + 1 + n].decode("utf-8"))
                o += 1 + n
            p.code = data[o:o + ncode]
            o += ncode
            p.lines = [struct.unpack_from("<HH", data, o + 4 * i) for i in range(nl)]
            o += 4 * nl
        except (struct.error, IndexError, UnicodeDecodeError):
            raise FormatError("the program file is damaged") from None
        if o != len(data) or nf == 0:
            raise FormatError("the program file is damaged")
        return p

    def line_at(self, pc: int) -> int:
        line = 0
        for addr, ln in self.lines:
            if addr > pc:
                break
            line = ln
        return line

    def disassemble(self) -> str:
        out, pc = [], 0
        while pc < len(self.code):
            op = self.code[pc]
            s = OPERANDS[op]
            args = s.unpack_from(self.code, pc + 1)
            out.append(f"{pc:4d}  line {self.line_at(pc):3d}  {OP_NAME[op]:8s}"
                       + " ".join(map(str, args)))
            pc += 1 + s.size
        return "\n".join(out)
