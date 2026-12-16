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

"""The C interpreter (src/vm/xvm.c) must do exactly what the Python one does.

Builds it with the PC's compiler and compares traces.  Skipped without gcc.
"""

import random
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

from xrpstudio import lang
from xrpstudio.compiler import compile_source
from xrpstudio.vm import VM, VMError

from .test_language import StudentMistakes

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
EXAMPLES = ROOT / "studio" / "xrpstudio" / "examples"
MAX_MS = 3000
FLAGS = ["-std=c11", "-O1", "-g", "-Wall", "-Wextra", "-Wshadow", "-Wdouble-promotion",
         "-Werror", "-ffp-contract=off", "-fsanitize=address,undefined",
         "-fno-sanitize-recover=all"]


class Stopped(Exception):
    pass


class FakeRobot:
    """The same pretend robot as src/vm/test/xvm_run.c."""

    def __init__(self):
        self.trace, self.calls = [], 0

    def print(self, text):
        self.trace.append(text)

    def call(self, fid, args):
        self.trace.append(f"call {fid}" + "".join(
            " " + struct.pack(">f", a).hex() for a in args))
        v = (self.calls * 37 % 101) / 4
        self.calls += 1
        yield 10
        return v


def python_trace(prog):
    robot, ms = FakeRobot(), 0
    try:
        for t in VM(prog, robot).run():
            ms += t
            if ms > MAX_MS:
                raise Stopped
        robot.trace.append(f"done {ms}")
    except Stopped:
        robot.trace.append("stopped")
    except VMError as e:
        robot.trace.append(f"error {e.line} {e.message}")
    return "\n".join(robot.trace)


@unittest.skipUnless(shutil.which("gcc") and (SRC / "vm" / "xvm.c").exists(),
                     "needs gcc and the firmware source")
@unittest.skipIf(sys.platform == "win32", "MinGW gcc has no address or undefined sanitizer")
class SameAsRobot(unittest.TestCase):
    tmp: Path
    exe: Path

    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()     # pylint: disable=consider-using-with
        cls.addClassCleanup(tmp.cleanup)
        cls.tmp = Path(tmp.name)
        cls.exe = cls.tmp / "xvm_run"
        subprocess.run(["gcc", *FLAGS, f"-I{SRC}", str(SRC / "vm/xvm.c"),
                        str(SRC / "vm/test/xvm_run.c"), "-lm", "-o", str(cls.exe)],
                       check=True)

    def c_traces(self, files):
        """Run many program files; a crash or sanitizer report fails the test."""
        names = []
        for i, data in enumerate(files):
            p = self.tmp / f"{i}.xpc"
            p.write_bytes(data)
            names.append(str(p))
        r = subprocess.run([str(self.exe), str(MAX_MS), *names], capture_output=True,
                           check=False)
        self.assertEqual(r.returncode, 0, r.stderr.decode(errors="replace")[-3000:])
        out = r.stdout.decode("utf-8", errors="replace").split("\n=====\n")
        self.assertEqual(len(out), len(files) + 1)
        return out[:-1]

    def compare(self, sources):
        progs = [compile_source(s) for s in sources]
        for src, prog, got in zip(sources, progs,
                                  self.c_traces([p.to_bytes() for p in progs])):
            self.assertEqual(got, python_trace(prog), src)

    def test_examples(self):
        self.compare([p.read_text(encoding="utf-8") for p in EXAMPLES.glob("*.py")])

    def test_runtime_errors(self):
        self.compare([src for src, _, _ in StudentMistakes.RUNTIME])

    def test_language(self):
        self.compare([
            'print("a" + str(1.5), f"{2/3:.3f}", "caf\u00e9")',
            'print("' + "long " * 130 + '")',
            "def fact(n):\n  if n < 2:\n    return 1\n  return n * fact(n - 1)\n"
            "for i in range(14):\n  print(i, fact(i))",
            "a = b = 3\nprint(a, b, 1 < a < 5 < 4, a and 0 or 7, not a)",
            "for i in range(10, 0, -3):\n  for j in range(i):\n    if j == 2:\n"
            "      continue\n    if j > 4:\n      break\n    print(i, j)",
            "x = 0\nwhile True:\n  x += 1",
            r'print("one\ntwo", 3, "\n")',
            "def deep(a, b, c, d):\n  e = a\n  f = b\n  g = c\n  h = d\n"
            "  return deep(e, f, g, h) + 1\nprint(deep(1, 2, 3, 4))",
            "def many(n):\n" + "".join(f"  v{i} = n\n" for i in range(40)) +
            "  if n == 0:\n    return 0\n  return many(n - 1)\nprint(many(5))",
            "x = 1\nprint(" + "(x + " * 125 + "x" + ")" * 125 + ")",
            "x = 1\nprint(" + "(x + " * 135 + "x" + ")" * 135 + ")",
        ])

    def test_big_program(self):
        """Past the old 4096-byte limit: long jumps, late functions, many lines."""
        body = "".join(f"    if n % {k % 97 + 2} == {k % 5}:\n        t = t + {k % 50}.25\n"
                       for k in range(600))
        src = ("def work(n):\n    t = 0\n" + body + "    return t\n"
               "def last(a, b=2):\n    return a * b\n"
               "total = 0\nfor i in range(30):\n    total = total + work(i)\n"
               "    if i % 10 == 0:\n        print(i, f\"{total:.2f}\", yaw())\n"
               "print(\"total\", total, last(total))\n")
        self.assertGreater(len(compile_source(src).to_bytes()), 12000)
        self.compare([src])

    def test_many_loops_do_not_run_out_of_room(self):
        self.compare(["".join(f"for i in range({n % 3}):\n  print(i)\n"
                              for n in range(60))])

    def test_argument_limits(self):
        sources = []
        for f in lang.FUNCS.values():
            good = [a.lo if abs(a.lo) < 1e30 else 1 for a in f.args]
            sources.append(f"{f.name}({', '.join(map(repr, good))})")
            for i, a in enumerate(f.args):
                for v in (a.lo, a.hi, a.lo * 1.01 - 0.01, a.hi * 1.01 + 0.01, 1.5):
                    if abs(v) < 3.3e38:
                        args = good[:i] + [v] + good[i + 1:]
                        sources.append(f"print({f.name}({', '.join(map(repr, args))}))")
        self.compare(sources)

    def numbers(self, rng, n):
        special = [0.0, 1.0, -1.0, 0.5, 2.5, 3.5, 1e-5, 99999.5, 999999.5, 1234565.0,
                   100000.0, 1000000.0, 0.0001, 0.00012345, 1e12, 9.99e11, 1e-38, 3e38,
                   16777216.0, 8388608.5, 0.1, 0.05, 0.15, 0.25, 0.035, 1.005]
        out = []
        for _ in range(n):
            k = rng.random()
            if k < 0.2:
                v = rng.choice(special) * rng.choice((1, -1))
            elif k < 0.5:
                v = float(rng.randint(-1000, 1000))
            elif k < 0.8:
                v = round(rng.uniform(-1000, 1000), rng.randint(0, 4))
            else:
                v = rng.uniform(1, 10) * 10.0 ** rng.randint(-37, 37) * rng.choice((1, -1))
            out.append(v)
        return out

    def test_random_arithmetic_and_printing(self):
        rng = random.Random(2026)
        ops = "+ - * / // % < <= > >= == !=".split()
        sources = []
        for _ in range(1500):
            a, b = self.numbers(rng, 2)     # pylint: disable=unbalanced-tuple-unpacking
            sources.append(
                f"a = {a!r}\nb = {b!r}\n"
                f"print(a, b, f'{{a:.{rng.randint(0, 6)}f}}')\n"
                f"print(int(a), round(a), abs(b), min(a, b), max(a, b))\n"
                f"print(a ** {rng.randint(-4, 4)})\n"
                + "".join(f"print(a {op} b)\n" for op in rng.sample(ops, 4)))
        self.compare(sources)

    def test_damaged_programs_never_crash(self):
        rng = random.Random(7)
        seeds = [compile_source(p.read_text(encoding="utf-8")).to_bytes()
                 for p in EXAMPLES.glob("*.py")]
        seeds.append(compile_source(
            "def f(a, b=2):\n  for i in range(a):\n    b += i\n  return b\n"
            "x = 3\nprint('hi', f(x), f'{x:.2f}', 1 < x < 9)").to_bytes())
        files = []
        for n in range(6000):
            d = bytearray(rng.choice(seeds))
            for _ in range(rng.randint(1, 6)):
                d[rng.randrange(12, len(d))] = rng.choice(
                    (rng.randrange(256), rng.randrange(40), 0, 255))
            if n % 10 == 0:
                d = d[:rng.randrange(len(d))]
            if len(d) >= 12:            # make it look undamaged
                d[6:8] = struct.pack("<H", len(d))
                d[8:12] = struct.pack("<I", zlib.crc32(d[12:]))
            files.append(bytes(d))
        for i in range(0, len(files), 1000):
            self.c_traces(files[i:i + 1000])

    def test_program_built_into_the_firmware(self):
        text = (SRC / "apps" / "vmtest_prog.h").read_text()
        src = "\n".join(re.findall(r"^ \*     (.*)$", text, re.M))
        body = text[text.index("vmtest_prog[] = {"):]
        data = bytes(int(h, 16) for h in re.findall(r"0x([0-9A-F]{2}),", body))
        prog = compile_source(src)
        self.assertEqual(prog.to_bytes(), data)
        want = re.findall(r'VMTEST_EXPECT "(.*)"', text)[0]
        got = python_trace(prog).split("\n")[:-1]
        self.assertEqual("".join(g + "/" for g in got), want)

    def test_a_wrong_crc_is_refused(self):
        d = bytearray(compile_source("drive(30)").to_bytes())
        d[-1] ^= 1
        self.assertEqual(self.c_traces([bytes(d), b"", b"XVM1", d[:15]]), [
            "refused the program file is damaged", "refused not an XRP program",
            "refused not an XRP program", "refused not an XRP program"])


if __name__ == "__main__":
    unittest.main()
