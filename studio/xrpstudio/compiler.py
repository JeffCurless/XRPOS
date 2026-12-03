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

"""Compile the student language (a small part of Python) to pcode.

compile_source(text) -> pcode.Program, or raises CompileError with the line
and a message written for a student.

Python's own parser does the parsing.  compile_tree() takes the parsed tree,
so a blocks editor can later build the same tree and share everything here.
"""

import ast
import difflib
import math
import re
import struct
from collections.abc import Callable, Iterable
from typing import NoReturn

from . import lang
from .pcode import (FLAG_USES_BUTTON, MAX_FILE, OPERANDS, OPCODE,
                    Function, Program)


class CompileError(Exception):
    def __init__(self, line: int, message: str) -> None:
        super().__init__(f"Line {line}: {message}")
        self.line = line
        self.message = message


BINOPS: dict[type[ast.operator], str] = {
    ast.Add: "ADD", ast.Sub: "SUB", ast.Mult: "MUL", ast.Div: "DIV",
    ast.FloorDiv: "FDIV", ast.Mod: "MOD", ast.Pow: "POW"}
CMPOPS: dict[type[ast.cmpop], str] = {
    ast.Eq: "EQ", ast.NotEq: "NE", ast.Lt: "LT", ast.LtE: "LE",
    ast.Gt: "GT", ast.GtE: "GE"}

NOT_SUPPORTED: dict[type[ast.AST], str] = {
    ast.Import: "import is not needed: the robot functions are always ready to use",
    ast.ImportFrom: "import is not needed: the robot functions are always ready to use",
    ast.ClassDef: "classes are not supported",
    ast.Try: "try/except is not supported",
    ast.With: "'with' is not supported",
    ast.List: "lists are not supported",
    ast.Tuple: "use one variable at a time (no commas here)",
    ast.Dict: "dictionaries are not supported",
    ast.Set: "sets are not supported",
    ast.ListComp: "lists are not supported",
    ast.Subscript: "lists and [ ] are not supported",
    ast.Attribute: "names with a dot are not supported: use drive(30), "
                   "not robot.drive(30)",
    ast.Lambda: "lambda is not supported",
    ast.AsyncFunctionDef: "async is not supported",
    ast.Raise: "raise is not supported",
    ast.Assert: "assert is not supported",
    ast.Delete: "del is not supported",
    ast.Match: "match is not supported: use if and elif",
    ast.Nonlocal: "nonlocal is not supported",
    ast.JoinedStr: "text can only be used inside print()",
}
RESERVED = set(lang.FUNCS) | {"print", "range", "str"}

# Part of what print() shows: text, or a number and how many decimals it gets.
Piece = str | tuple[ast.expr, int | None]


class _Scope:
    """Variables of one function, or of the main program."""

    def __init__(self, main: bool) -> None:
        self.main = main
        self.names: dict[str, int] = {}     # local variable -> slot
        self.globals: set[str] = set()      # names declared 'global'
        self.used = 0
        self.nslots = 0         # most ever used at once

    def slot(self, n: int = 1) -> int:
        """Reserve n slots in a row; return the first."""
        self.used += n
        self.nslots = max(self.nslots, self.used)
        return self.used - n

    def release(self, n: int = 1) -> None:
        """Give back the slots reserved last, for hidden temporary values."""
        self.used -= n


def compile_source(text: str) -> Program:
    if "\0" in text:
        raise CompileError(text[:text.index("\0")].count("\n") + 1,
                           "this line has a character that cannot be used")
    try:
        tree = ast.parse(text)
    except SyntaxError as e:
        msg = str(e.msg or "this is not valid Python")
        msg = msg.replace("perhaps you forgot", "did you forget")
        raise CompileError(e.lineno or 1, msg) from None
    except ValueError:
        raise CompileError(1, "this is not valid Python") from None
    except (RecursionError, MemoryError):
        raise CompileError(1, "the program is too deeply nested") from None
    return compile_tree(tree)


def compile_tree(tree: ast.Module) -> Program:
    try:
        return _Compiler().compile(tree)
    except RecursionError:
        raise CompileError(1, "the program is too deeply nested") from None


def _assigned(body: Iterable[ast.stmt]) -> list[tuple[str, int]]:
    """Names given a value in these statements, in order; not inside defs."""
    found: list[tuple[str, int]] = []

    def visit(node: ast.AST) -> None:
        if isinstance(node, (ast.FunctionDef, ast.Lambda)):
            return
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
            if node.id not in [n for n, _ in found]:
                found.append((node.id, node.lineno))
        for child in ast.iter_child_nodes(node):
            visit(child)

    for stmt in body:
        visit(stmt)
    return found


class _Compiler:
    def __init__(self) -> None:
        self.code = bytearray()
        self.consts: dict[bytes, int] = {}      # packed float -> index
        self.strings: dict[str, int] = {}
        self.lines: list[tuple[int, int]] = []  # (address, source line)
        self.line = 1
        self.globals: dict[str, int] = {}       # name -> index
        self.funcs: dict[str, tuple[int, ast.FunctionDef]] = {}     # name -> index, def
        self.flags = 0
        self.scope = _Scope(main=True)
        self.loops: list[tuple[int, list[int]]] = []    # (continue target, breaks)
        self.main_line: int | None = None   # line now being compiled in the main program

    # ---- output ---------------------------------------------------------
    def fail(self, node: ast.AST | int, msg: str) -> NoReturn:
        line = node if isinstance(node, int) else getattr(node, "lineno", self.line)
        raise CompileError(line, msg)

    def emit(self, op: str, *args: int) -> int:
        if not self.lines or self.lines[-1][1] != self.line:
            self.lines.append((len(self.code), self.line))
        at = len(self.code)
        self.code.append(OPCODE[op])
        self.code += OPERANDS[OPCODE[op]].pack(*args)
        if len(self.code) > 0xFFFF:
            self.too_big()
        return at

    def too_big(self) -> NoReturn:
        raise CompileError(1, f"the program is too big for the robot "
                              f"(the limit is {MAX_FILE} bytes)")

    def jump(self, op: str, *args: int) -> int:
        """Emit a jump with an unknown target; return where to patch it."""
        self.emit(op, *args, 0)
        return len(self.code) - 2

    def patch(self, at: int, target: int | None = None) -> None:
        struct.pack_into("<H", self.code, at,
                         len(self.code) if target is None else target)

    def number(self, v: float, node: ast.AST) -> None:
        try:
            raw = struct.pack("<f", float(v))
        except OverflowError:
            self.fail(node, "that number is too big")
        v = struct.unpack("<f", raw)[0]
        if not math.isfinite(v):
            self.fail(node, "that number is too big")
        if v == int(v) and -128 <= v <= 127:
            self.emit("INT", int(v))
            return
        if raw not in self.consts:
            if len(self.consts) == 255:
                self.fail(node, "too many different numbers in one program")
            self.consts[raw] = len(self.consts)
        self.emit("CONST", self.consts[raw])

    def text(self, s: str, node: ast.AST) -> None:
        """Emit code to print s, in pieces of at most 255 bytes."""
        if any("\ud800" <= ch <= "\udfff" for ch in s):     # half a character
            self.fail(node, "this text has a character that cannot be used")
        piece = ""
        for ch in s + "\0":
            if ch == "\0" or len((piece + ch).encode("utf-8")) > 255:
                if piece:
                    if piece not in self.strings:
                        if len(self.strings) == 255:
                            self.fail(node, "too many different pieces of text")
                        self.strings[piece] = len(self.strings)
                    self.emit("PSTR", self.strings[piece])
                piece = ""
            if ch != "\0":
                piece += ch

    # ---- program --------------------------------------------------------
    def compile(self, tree: ast.Module) -> Program:
        main_body: list[ast.stmt] = []
        for stmt in tree.body:
            if isinstance(stmt, ast.FunctionDef):
                self.declare(stmt)
            else:
                main_body.append(stmt)

        for name, line in _assigned(main_body):
            self.check_name(name, line)
            self.globals[name] = len(self.globals)
        for _, fn in self.funcs.values():
            for node in ast.walk(fn):
                if isinstance(node, ast.Global):
                    for name in node.names:
                        self.check_name(name, node.lineno)
                        self.globals.setdefault(name, len(self.globals))
        if len(self.globals) > 64:
            raise CompileError(1, "too many variables (the limit is 64)")

        for stmt in main_body:
            self.main_line = stmt.lineno
            self.stmt(stmt)
        self.main_line = None
        self.emit("HALT")
        if self.scope.nslots > 48:
            raise CompileError(1, "too many loops inside loops")
        table = [Function(0, 0, self.scope.nslots, "main")]
        for name, (_, fn) in self.funcs.items():        # in order of their index
            table.append(self.function(name, fn))
        if any(line > 0xFFFF for _, line in self.lines):
            raise CompileError(1, "the program has too many lines")

        prog = Program(nglobals=len(self.globals), flags=self.flags,
                       consts=[struct.unpack("<f", r)[0] for r in self.consts],
                       funcs=table, strings=list(self.strings),
                       code=bytes(self.code), lines=self.lines)
        if len(prog.to_bytes()) > MAX_FILE:
            self.too_big()
        return prog

    def check_name(self, name: str, line: int) -> None:
        if name in RESERVED:
            hint = f"my_{name}"
            self.fail(line, f"'{name}' is already a function, so it cannot be a "
                            f"variable. Try another name, like {hint}")
        if name in self.funcs:
            self.fail(line, f"'{name}' is already the name of your function. "
                            f"Use a different name for the variable")

    def declare(self, fn: ast.FunctionDef) -> None:
        a = fn.args
        if fn.name in RESERVED:
            self.fail(fn, f"'{fn.name}' is already a function. Choose another name")
        if fn.name in self.funcs:
            self.fail(fn, f"there are two functions called '{fn.name}'")
        if fn.decorator_list:
            self.fail(fn, "decorators (@) are not supported")
        if a.vararg or a.kwarg or a.kwonlyargs or a.posonlyargs:
            self.fail(fn, "only simple parameters are supported")
        if len(a.args) > 8:
            self.fail(fn, "a function can have at most 8 parameters")
        names = [p.arg for p in a.args]
        for name in names:
            if names.count(name) > 1:
                self.fail(fn, f"two parameters are called '{name}'")
        for d in a.defaults:
            if self.constant(d) is None:
                self.fail(d, "a default value must be a plain number")
        if len(self.funcs) == 32:
            self.fail(fn, "too many functions (the limit is 32)")
        self.funcs[fn.name] = (len(self.funcs) + 1, fn)

    def function(self, name: str, fn: ast.FunctionDef) -> Function:
        self.scope = _Scope(main=False)
        self.line = fn.lineno
        addr = len(self.code)
        self.lines.append((addr, self.line))
        for p in fn.args.args:
            self.check_name(p.arg, p.lineno)
            self.scope.names[p.arg] = self.scope.slot()
        for node in ast.walk(fn):
            if isinstance(node, ast.Global):
                self.scope.globals.update(node.names)
        for p in fn.args.args:
            if p.arg in self.scope.globals:
                self.fail(fn, f"'{p.arg}' cannot be both a parameter and global")
        for var, line in _assigned(fn.body):
            if var not in self.scope.globals and var not in self.scope.names:
                self.check_name(var, line)
                self.scope.names[var] = self.scope.slot()
        for stmt in fn.body:
            self.stmt(stmt)
        self.emit("INT", 0)
        self.emit("RET")
        if self.scope.nslots > 48:
            self.fail(fn, f"'{name}' uses too many variables")
        return Function(addr, len(fn.args.args), self.scope.nslots, name)

    # ---- statements -----------------------------------------------------
    def stmt(self, s: ast.stmt) -> None:
        self.line = s.lineno
        m: Callable[[ast.stmt], None] | None = getattr(
            self, "s_" + type(s).__name__, None)
        if m is None:
            self.unsupported(s)
        m(s)

    def unsupported(self, node: ast.AST) -> NoReturn:
        for cls, msg in NOT_SUPPORTED.items():
            if isinstance(node, cls):
                self.fail(node, msg)
        self.fail(node, f"this kind of Python ({type(node).__name__}) "
                        f"is not supported")

    def s_Pass(self, s: ast.Pass) -> None:
        pass

    def s_Global(self, s: ast.Global) -> None:
        if self.scope.main:
            self.fail(s, "'global' is only needed inside a function")

    def s_FunctionDef(self, s: ast.FunctionDef) -> None:
        self.fail(s, "def must be at the left edge, not inside something else")

    def s_Expr(self, s: ast.Expr) -> None:
        v = s.value
        if isinstance(v, ast.Constant) and isinstance(v.value, str):
            return                              # a docstring
        if isinstance(v, ast.Call):
            if isinstance(v.func, ast.Name) and v.func.id == "print":
                self.print(v)
            else:
                self.expr(v)
                self.emit("POP")
            return
        if isinstance(v, ast.Name) and (v.id in RESERVED or v.id in self.funcs):
            self.fail(s, f"to use {v.id}, add brackets: {v.id}()")
        if isinstance(v, ast.Compare) and isinstance(v.ops[0], ast.Eq):
            self.fail(s, "this only compares two values. To set a variable use "
                         "one = sign")
        for cls, msg in NOT_SUPPORTED.items():
            if isinstance(v, cls):
                self.fail(s, msg)
        self.fail(s, "this line does not do anything")

    def store(self, target: ast.expr) -> None:
        if not isinstance(target, ast.Name):
            self.unsupported(target)
        kind, slot = self.lookup(target)
        self.emit("STL" if kind == "local" else "STG", slot)

    def lookup(self, node: ast.Name) -> tuple[str, int]:
        name = node.id
        if name in self.scope.names:
            return "local", self.scope.names[name]
        if name in self.globals:
            return "global", self.globals[name]
        if name in RESERVED or name in self.funcs:
            self.fail(node, f"to use {name}, add brackets: {name}()")
        known = (list(self.scope.names) + list(self.globals))
        near = difflib.get_close_matches(name, known, 1)
        hint = f". Did you mean '{near[0]}'?" if near else ""
        if name.lower() in ("true", "false"):
            hint = f". Did you mean {name.capitalize()}?"
        self.fail(node, f"there is no variable called '{name}'{hint}")

    def s_Assign(self, s: ast.Assign) -> None:
        self.expr(s.value)
        if len(s.targets) == 1:
            self.store(s.targets[0])
            return
        tmp = self.scope.slot()
        self.emit("STL", tmp)
        for t in s.targets:
            self.emit("LDL", tmp)
            self.store(t)
        self.scope.release()

    def s_AugAssign(self, s: ast.AugAssign) -> None:
        if type(s.op) not in BINOPS:
            self.fail(s, "that kind of sum is not supported")
        if not isinstance(s.target, ast.Name):
            self.unsupported(s.target)
        self.load(s.target)
        self.expr(s.value)
        self.emit(BINOPS[type(s.op)])
        self.store(s.target)

    def s_If(self, s: ast.If) -> None:
        self.expr(s.test)
        skip = self.jump("JZ")
        self.block(s.body)
        if s.orelse:
            end = self.jump("JMP")
            self.patch(skip)
            self.block(s.orelse)
            self.patch(end)
        else:
            self.patch(skip)

    def block(self, body: list[ast.stmt]) -> None:
        for b in body:
            self.stmt(b)

    def s_While(self, s: ast.While) -> None:
        if s.orelse:
            self.fail(s, "'else' after a while loop is not supported")
        top = len(self.code)
        const = self.constant(s.test)
        out = None
        if const is None or const == 0:
            self.expr(s.test)
            out = self.jump("JZ")
        self.loops.append((top, []))
        self.block(s.body)
        self.line = s.lineno
        self.patch(self.jump("JMP"), top)
        self.end_loop(out)

    def end_loop(self, out: int | None) -> None:
        _, breaks = self.loops.pop()
        for at in breaks + ([out] if out is not None else []):
            self.patch(at)

    def s_For(self, s: ast.For) -> None:
        if s.orelse:
            self.fail(s, "'else' after a for loop is not supported")
        it = s.iter
        if not (isinstance(it, ast.Call) and isinstance(it.func, ast.Name)
                and it.func.id == "range"):
            self.fail(s, "a for loop needs range, like: for i in range(4):")
        if it.keywords or not 1 <= len(it.args) <= 3:
            self.fail(s, "range needs 1, 2 or 3 numbers")
        if not isinstance(s.target, ast.Name):
            self.fail(s, "a for loop needs one variable, like: for i in range(4):")
        base = self.scope.slot(3)
        args = it.args
        if len(args) == 1:
            self.emit("INT", 0)
            self.expr(args[0])
        else:
            self.expr(args[0])
            self.expr(args[1])
        if len(args) == 3:
            self.expr(args[2])
        else:
            self.emit("INT", 1)
        for k in (2, 1, 0):
            self.emit("STL", base + k)
        self.emit("FORPREP", base)
        top = len(self.code)
        out = self.jump("FORNEXT", base)
        self.store(s.target)
        self.loops.append((top, []))
        self.block(s.body)
        self.line = s.lineno
        self.patch(self.jump("JMP"), top)
        self.end_loop(out)
        self.scope.release(3)

    def s_Break(self, s: ast.Break) -> None:
        if not self.loops:
            self.fail(s, "break only works inside a loop")
        self.loops[-1][1].append(self.jump("JMP"))

    def s_Continue(self, s: ast.Continue) -> None:
        if not self.loops:
            self.fail(s, "continue only works inside a loop")
        self.patch(self.jump("JMP"), self.loops[-1][0])

    def s_Return(self, s: ast.Return) -> None:
        if self.scope.main:
            self.fail(s, "return only works inside a function")
        if s.value is None:
            self.emit("INT", 0)
        else:
            self.expr(s.value)
        self.emit("RET")

    # ---- expressions ----------------------------------------------------
    def constant(self, e: ast.expr) -> float | None:
        """The value of a plain number such as 5, -2.5 or True, else None."""
        if isinstance(e, ast.Constant) and isinstance(e.value, (int, float)):
            return e.value
        if isinstance(e, ast.UnaryOp) and isinstance(e.op, ast.USub):
            v = self.constant(e.operand)
            return None if v is None else -v
        return None

    def expr(self, e: ast.expr) -> None:
        self.line = getattr(e, "lineno", self.line)
        c = self.constant(e)
        if c is not None:
            self.number(c, e)
            return
        m: Callable[[ast.expr], None] | None = getattr(
            self, "e_" + type(e).__name__, None)
        if m is None:
            self.unsupported(e)
        m(e)

    def e_Constant(self, e: ast.Constant) -> None:
        if isinstance(e.value, str):
            self.fail(e, "text can only be used inside print()")
        if e.value is None:
            self.fail(e, "None is not supported. Use 0 or False")
        self.fail(e, "this kind of value is not supported")

    def load(self, e: ast.Name) -> None:
        kind, slot = self.lookup(e)
        self.emit("LDL" if kind == "local" else "LDG", slot)

    def e_Name(self, e: ast.Name) -> None:
        self.load(e)

    def e_BinOp(self, e: ast.BinOp) -> None:
        if type(e.op) not in BINOPS:
            self.fail(e, "that kind of sum is not supported")
        self.expr(e.left)
        self.expr(e.right)
        self.line = e.lineno
        self.emit(BINOPS[type(e.op)])

    def e_UnaryOp(self, e: ast.UnaryOp) -> None:
        if isinstance(e.op, ast.Invert):
            self.fail(e, "~ is not supported. Did you mean 'not'?")
        self.expr(e.operand)
        if isinstance(e.op, ast.USub):
            self.emit("NEG")
        elif isinstance(e.op, ast.Not):
            self.emit("NOT")

    def e_BoolOp(self, e: ast.BoolOp) -> None:
        op = "JZK" if isinstance(e.op, ast.And) else "JNZK"
        ends = []
        for i, v in enumerate(e.values):
            self.expr(v)
            if i < len(e.values) - 1:
                ends.append(self.jump(op))
        for at in ends:
            self.patch(at)

    def e_Compare(self, e: ast.Compare) -> None:
        for op in e.ops:
            if type(op) not in CMPOPS:
                self.fail(e, "use ==, !=, <, >, <= or >= to compare")
        self.expr(e.left)
        ends = []
        for i, (op, right) in enumerate(zip(e.ops, e.comparators)):
            self.expr(right)
            if i == len(e.ops) - 1:
                self.emit(CMPOPS[type(op)])
            else:                               # a < b < c
                tmp = self.scope.slot()
                self.emit("STL", tmp)
                self.emit("LDL", tmp)
                self.emit(CMPOPS[type(op)])
                ends.append(self.jump("JZK"))
                self.emit("LDL", tmp)
                self.scope.release()
        for at in ends:
            self.patch(at)

    def e_IfExp(self, e: ast.IfExp) -> None:
        self.expr(e.test)
        skip = self.jump("JZ")
        self.expr(e.body)
        end = self.jump("JMP")
        self.patch(skip)
        self.expr(e.orelse)
        self.patch(end)

    def e_Call(self, e: ast.Call) -> None:
        if not isinstance(e.func, ast.Name):
            self.unsupported(e.func)
        name = e.func.id
        if name == "print":
            self.fail(e, "print() must be on a line of its own")
        if name == "range":
            self.fail(e, "range only works in a for loop")
        if name == "str":
            self.fail(e, "str() only works inside print()")
        if name in lang.FUNCS:
            f = lang.FUNCS[name]
            if name in ("min", "max") and len(e.args) > 2 and not e.keywords:
                self.expr(e.args[0])
                for a in e.args[1:]:
                    self.expr(a)
                    self.emit("SYS", f.id)
                return
            if name == "button":
                self.flags |= FLAG_USES_BUTTON
            self.arguments(e, name, [(a.name, a.default) for a in f.args],
                           lang.signature(f))
            self.emit("SYS", f.id)
            return
        if name in self.funcs:
            index, fn = self.funcs[name]
            if self.main_line is not None and fn.lineno > self.main_line:
                self.fail(e, f"{name}() is used before its def. Move the def "
                             f"above this line")
            params = [p.arg for p in fn.args.args]
            defaults: list[float | None] = [None] * (len(params) - len(fn.args.defaults))
            defaults += [self.constant(d) for d in fn.args.defaults]
            self.arguments(e, name, list(zip(params, defaults)),
                           f"{name}({', '.join(params)})")
            self.emit("CALL", index)
            return
        if name in self.globals or name in self.scope.names:
            self.fail(e, f"'{name}' is a variable, not a function")
        near = difflib.get_close_matches(
            name, list(lang.FUNCS) + list(self.funcs) + ["print"], 1)
        hint = f". Did you mean {near[0]}()?" if near else ""
        self.fail(e, f"there is no function called '{name}'{hint}")

    def arguments(self, e: ast.Call, name: str,
                  params: list[tuple[str, float | None]], sig: str) -> None:
        """Evaluate the call's arguments in order, filling in defaults."""
        given: dict[str, ast.expr] = {}
        if len(e.args) > len(params):
            self.fail(e, f"{name}() was given too many values. Use it like this: {sig}")
        for (pname, _), a in zip(params, e.args):
            if isinstance(a, ast.Starred):
                self.fail(e, "* is not supported here")
            given[pname] = a
        for k in e.keywords:
            if k.arg is None or k.arg not in [p for p, _ in params]:
                if k.arg is None:
                    self.fail(e, "** is not supported here")
                self.fail(e, f"{name}() has nothing called '{k.arg}'. "
                             f"Use it like this: {sig}")
            if k.arg in given:
                self.fail(e, f"{name}() was given '{k.arg}' twice")
            given[k.arg] = k.value
        for pname, default in params:
            if pname in given:
                self.expr(given[pname])
            elif default is not None:
                self.number(default, e)
            else:
                self.fail(e, f"{name}() needs a value for '{pname}'. "
                             f"Use it like this: {sig}")
        self.line = e.lineno

    # ---- print ----------------------------------------------------------
    def is_text(self, e: ast.expr) -> bool:
        if isinstance(e, ast.JoinedStr):
            return True
        if isinstance(e, ast.Constant):
            return isinstance(e.value, str)
        if isinstance(e, ast.Call):
            return isinstance(e.func, ast.Name) and e.func.id == "str"
        if isinstance(e, ast.BinOp) and isinstance(e.op, ast.Add):
            return self.is_text(e.left) or self.is_text(e.right)
        return False

    def pieces(self, e: ast.expr) -> list[Piece]:
        """Split one print argument into text and (expression, decimals)."""
        if isinstance(e, ast.Constant) and isinstance(e.value, str):
            return [e.value]
        if isinstance(e, ast.JoinedStr):
            out: list[Piece] = []
            for v in e.values:
                if isinstance(v, ast.FormattedValue):
                    out.append((v.value, self.decimals(v)))
                elif isinstance(v, ast.Constant):
                    out.append(str(v.value))
            return out
        if isinstance(e, ast.BinOp) and self.is_text(e):
            if not (self.is_text(e.left) and self.is_text(e.right)):
                self.fail(e, "text and a number cannot be added. Use a comma: "
                             'print("distance", d)')
            return self.pieces(e.left) + self.pieces(e.right)
        if isinstance(e, ast.Call) and self.is_text(e):
            if len(e.args) != 1 or e.keywords:
                self.fail(e, "str() needs one value")
            return self.pieces(e.args[0])
        return [(e, None)]

    def decimals(self, v: ast.FormattedValue) -> int | None:
        if v.conversion != -1:
            self.fail(v, "that kind of { } is not supported")
        if v.format_spec is None:
            return None
        parts = v.format_spec.values if isinstance(v.format_spec, ast.JoinedStr) else []
        if len(parts) == 1 and isinstance(parts[0], ast.Constant):
            m = re.fullmatch(r"\.([0-6])f", str(parts[0].value))
            if m:
                return int(m[1])
        self.fail(v, "only formats like {x:.1f} are supported (0 to 6 decimals)")

    def print(self, e: ast.Call) -> None:
        if e.keywords:
            self.fail(e, "print() only takes the things to print")
        out: list[Piece] = []
        for i, a in enumerate(e.args):
            if i:
                out.append(" ")
            out += self.pieces(a)
        run = ""
        for p in out:
            if isinstance(p, str):
                run += p
                continue
            self.print_text(run, e)
            run = ""
            value, places = p
            self.expr(value)
            if places is None:
                self.emit("PNUM")
            else:
                self.emit("PFIX", places)
        self.print_text(run, e)
        self.emit("PNL")

    def print_text(self, s: str, node: ast.AST) -> None:
        """Print s.  Each line is printed by itself, as the robot sends them."""
        s = s.replace("\0", "").replace("\r\n", "\n").replace("\r", "\n")
        for i, line in enumerate(s.split("\n")):
            if i:
                self.emit("PNL")
            self.text(line, node)
