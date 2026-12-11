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

"""The compiler and the Python VM."""

# The tests compare with what Python itself makes of their own small programs.
# pylint: disable=eval-used

import unittest
import zlib

from xrpstudio import lang
from xrpstudio.compiler import CompileError, compile_source
from xrpstudio.pcode import MAX_FILE, FormatError, Program
from xrpstudio.vm import VM, VMError


class FakeRobot:
    """Remembers every call; sensors give the next number from a list."""

    def __init__(self, answers=()):
        self.lines, self.calls = [], []
        self.ms = 0
        self.answers = iter(answers)

    def print(self, text):
        self.lines.append(text)

    def call(self, fid, args):
        self.calls.append((lang.BY_ID[fid].name, *args))
        return next(self.answers, 0.0)
        yield


def run(source, answers=(), limit=100000):
    prog = Program.from_bytes(compile_source(source).to_bytes())
    robot = FakeRobot(answers)
    ms = 0
    for t in VM(prog, robot).run():
        ms += t
        if ms > limit:
            raise AssertionError("program never ends")
    robot.ms = ms
    return robot


class Values(unittest.TestCase):
    def shows(self, expr, want, setup=""):
        self.assertEqual(run(f"{setup}\nprint({expr})").lines, [want], expr)

    def test_arithmetic_matches_python(self):
        for e in ("1 + 2 * 3", "(1 + 2) * 3", "7 - 10", "7 / 2", "7 // 2", "-7 // 2",
                  "7 % 3", "-7 % 3", "7 % -3", "-7 // -2", "2 ** 10", "2 ** -2",
                  "-2 ** 2", "5.5 % 2", "-(3 + 4)", "+5", "200 * 300", "abs(-4)",
                  "min(3, 1, 2)", "max(3, 1, 2)", "int(-2.7)", "round(2.5)",
                  "round(3.5)", "round(-2.5)", "round(2.6)"):
            self.shows(e, f"{eval(e):.6g}")

    def test_numbers_are_32_bit(self):
        self.shows("16777216 + 1", "1.67772e+07")
        self.shows("1 / 3", "0.333333")

    def test_comparisons_and_logic(self):
        for e in ("1 < 2", "2 <= 2", "3 > 4", "3 >= 4", "1 == 1", "1 != 1",
                  "1 < 2 < 3", "1 < 2 > 3", "3 > 2 > 1 > 0", "not 0", "not 5",
                  "True and False", "0 or 7", "3 and 4", "0 and 4", "1 or 2 and 0",
                  "5 if 1 > 2 else 6"):
            self.shows(e, f"{eval(e):g}")

    def test_logic_skips_what_it_need_not_do(self):
        r = run("if 0 and button():\n  pass\nif 1 or button():\n  pass")
        self.assertEqual(r.calls, [])

    def test_middle_of_a_chain_is_worked_out_once(self):
        r = run("if 1 < distance() < 10:\n  print(1)", [5.0])
        self.assertEqual((r.lines, len(r.calls)), (["1"], 1))

    def test_printing(self):
        r = run('d = 12.345\nprint("d is", d, "cm")\nprint(f"{d:.1f}cm {d}")\n'
                'print()\nprint("a" + str(d) + "b")\nprint("caf\u00e9")')
        self.assertEqual(r.lines, ["d is 12.345 cm", "12.3cm 12.345", "",
                                   "a12.345b", "caf\u00e9"])

    def test_line_breaks_in_text(self):
        # Each line is printed by itself: the robot marks every line it sends.
        r = run('print("one\\ntwo", 3, "\\n")\nprint("a\\r\\nb\\rc")\n'
                'print(f"x\\n{1}\\n")')
        self.assertEqual(r.lines, ["one", "two 3 ", "", "a", "b", "c", "x", "1", ""])

    def test_long_text(self):
        s = "x" * 700
        self.assertEqual(run(f'print("{s}")').lines, [s])


class Flow(unittest.TestCase):
    def test_if_elif_else(self):
        src = ("def size(x):\n  if x < 10:\n    return 1\n  elif x < 20:\n"
               "    return 2\n  else:\n    return 3\n"
               "print(size(5), size(15), size(25))")
        self.assertEqual(run(src).lines, ["1 2 3"])

    def test_loops_match_python(self):
        for rng in ("4", "2, 6", "0, 10, 3", "5, 0, -2", "3, 3", "5, 1"):
            got = run(f"for i in range({rng}):\n  print(i)").lines
            self.assertEqual(got, [str(i) for i in eval(f"range({rng})")], rng)

    def test_break_continue_and_nesting(self):
        src = ("for i in range(5):\n  if i == 1:\n    continue\n  if i == 4:\n"
               "    break\n  n = 0\n  while True:\n    n += 1\n    if n > i:\n"
               "      break\n  print(i, n)")
        self.assertEqual(run(src).lines, ["0 1", "2 3", "3 4"])

    def test_changing_the_loop_variable_does_not_matter(self):
        self.assertEqual(run("for i in range(3):\n  i = 10\n  print(i)").lines,
                         ["10"] * 3)

    def test_functions(self):
        src = ("total = 0\ndef add(n, times=2):\n  global total\n"
               "  total += n * times\n  return total\n"
               "add(1)\nadd(2, 3)\nadd(times=4, n=5)\nprint(total, add(0))")
        self.assertEqual(run(src).lines, ["28 28"])

    def test_locals_are_separate(self):
        src = "x = 1\ndef f():\n  x = 2\n  return x\nprint(f(), x)"
        self.assertEqual(run(src).lines, ["2 1"])

    def test_recursion(self):
        src = ("def fact(n):\n  if n < 2:\n    return 1\n  return n * fact(n - 1)\n"
               "print(fact(8))")
        self.assertEqual(run(src).lines, ["40320"])

    def test_a_busy_loop_still_lets_time_pass(self):
        self.assertGreater(run("x = 0\nwhile x < 1000:\n  x += 1").ms, 10)


class RobotCalls(unittest.TestCase):
    def test_defaults_and_names(self):
        r = run("drive(30)\ndrive(10, 0.3)\nturn(effort=1, degrees=90)\nstop()")
        self.assertEqual([c[:2] for c in r.calls],
                         [("drive", 30.0), ("drive", 10.0), ("turn", 90.0), ("stop",)])
        self.assertEqual([c[2] for c in r.calls[:3]][::2], [0.5, 1.0])

    def test_results(self):
        self.assertEqual(run("print(distance())", [42.0]).lines, ["42"])

    def test_every_function_can_be_called(self):
        for f in lang.FUNCS.values():
            args = ", ".join("1" for _ in f.args)
            run(f"{f.name}({args})")


class StudentMistakes(unittest.TestCase):
    """Each mistake gives the right line and a message with these words."""

    COMPILE = [
        ("drve(3)", 1, "Did you mean drive()"),
        ("\nstop", 2, "stop()"),
        ("distance = 3", 1, "already a function"),
        ("x = [1]", 1, "lists"),
        ("import os", 1, "not needed"),
        ("from XRPLib.defaults import *", 1, "not needed"),
        ("if y == 1:\n  pass", 1, "no variable called 'y'"),
        ("speed = 1\nprint(sped)", 2, "Did you mean 'speed'"),
        ("drive()", 1, "needs a value for 'cm'"),
        ("drive(1, 1, 1)", 1, "too many"),
        ("drive(1, speed=1)", 1, "nothing called 'speed'"),
        ("drive(1, cm=1)", 1, "twice"),
        ('print("a" + 3)', 1, "comma"),
        ("for i in 5:\n  pass", 1, "range"),
        ("while true:\n  pass", 1, "True"),
        ("x = 1\nx()", 2, "not a function"),
        ("go()\ndef go():\n  pass", 1, "before its def"),
        ("def a():\n  pass\ndef a():\n  pass", 3, "two functions"),
        ("if 1:\n  def a():\n    pass", 2, "left edge"),
        ('print("hi"', 1, "never closed"),
        ('x = "a"', 1, "inside print"),
        ("xrp.drive(3)", 1, "dot"),
        ("x = 1\nx == 3", 2, "one = sign"),
        ("a, b = 1, 2", 1, "one variable"),
        ("return 5", 1, "inside a function"),
        ("break", 1, "inside a loop"),
        ("x = 1e99", 1, "too big"),
        ("x = print(1)", 1, "line of its own"),
        ("while 1\n  stop()", 1, "':'"),
        ("x = 1\n3 + x", 2, "does not do anything"),
        ("\0", 1, "cannot be used"),
        ('x = 1\nprint("\\ud800")', 2, "cannot be used"),
        ("\n" * 70000 + "stop()", 1, "too many lines"),
        ("x = 1\ndef f(a, b, a):\n  return a", 2, "two parameters are called 'a'"),
        ("drive(**3)", 1, "** is not supported"),
        ("x = " + "(" * 300 + "1" + ")" * 300, 1, ""),
    ]
    RUNTIME = [
        ("x = 0\nprint(1 / x)", 2, "divide by zero"),
        ("x = 0\nprint(1 % x)", 2, "divide by zero"),
        ("x = 0\nprint(0 ** -1)", 2, "divide by zero"),
        ("if 0:\n  x = 1\nprint(x)", 3, "before it has a value"),
        ("def f():\n  print(y)\n  y = 1\nf()", 2, "before it has a value"),
        ("def f():\n  f()\nf()", 2, "too many functions"),
        ("x = 10\nwhile True:\n  x = x * x", 3, "too big"),
        ("drive(30, 50)", 1, "effort must be between 0.1 and 1, not 50"),
        ("servo(3, 90)", 1, "number must be between 1 and 2"),
        ("servo(1.5, 90)", 1, "whole number"),
        ("wait(-1)", 1, "seconds must be between"),
        ("for i in range(2.5):\n  pass", 1, "whole numbers"),
        ("for i in range(1, 5, 0):\n  pass", 1, "steps of 0"),
        ("print(2 ** 0.5)", 1, "whole powers"),
    ]

    def test_compile_errors(self):
        for src, line, words in self.COMPILE:
            with self.subTest(src[:40]), self.assertRaises(CompileError) as c:
                compile_source(src)
            self.assertIn(words, c.exception.message)
            if words:
                self.assertEqual(c.exception.line, line, src[:40])

    def test_runtime_errors(self):
        for src, line, words in self.RUNTIME:
            with self.subTest(src), self.assertRaises(VMError) as c:
                run(src)
            self.assertIn(words, c.exception.message)
            self.assertEqual(c.exception.line, line, src)


class FileFormat(unittest.TestCase):
    def setUp(self):
        self.data = compile_source('drive(30.5)\nprint("hi")').to_bytes()

    def test_round_trip(self):
        self.assertEqual(Program.from_bytes(self.data).to_bytes(), self.data)
        self.assertIn("SYS", Program.from_bytes(self.data).disassemble())

    def test_any_changed_byte_is_noticed(self):
        for i in range(len(self.data)):
            if i == 5:
                continue                # flags: only a hint about the button
            bad = bytearray(self.data)
            bad[i] ^= 0x41
            with self.assertRaises(FormatError):
                Program.from_bytes(bytes(bad))

    def test_cut_short(self):
        for n in range(len(self.data)):
            with self.assertRaises(FormatError):
                Program.from_bytes(self.data[:n])

    def test_bad_contents_with_a_good_crc(self):
        bad = bytearray(self.data)
        bad[13] = 200                   # far too many functions
        bad[8:12] = zlib.crc32(bad[12:]).to_bytes(4, "little")
        with self.assertRaises(FormatError):
            Program.from_bytes(bytes(bad))

    def test_size_limit(self):
        src = "\n".join(f"x{i % 9} = {i}.5 + {i % 7}" for i in range(250))
        self.assertLessEqual(len(compile_source(src).to_bytes()), MAX_FILE)
        big = compile_source("x = 1\n" + "x = x + 1\n" * 2500).to_bytes()
        self.assertGreater(len(big), 16384)     # far past the old 4096
        self.assertEqual(Program.from_bytes(big).to_bytes(), big)
        with self.assertRaises(CompileError) as c:
            compile_source("x = 1\n" + "x = x + 1\n" * 3000)
        self.assertIn("too big for the robot", c.exception.message)


if __name__ == "__main__":
    unittest.main()
