#!/usr/bin/env python3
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

"""Check a real robot over USB:  python3 studio/robot_check.py

Sends programs that only calculate and print, and compares what the robot
prints with the Python interpreter.  Nothing moves.  The programs it stores are
removed again.

Uses the USB cable, or with --wifi the robot's own network, which this computer
has to have joined.
"""

import random
import sys
import time
import zlib

from xrpstudio.compiler import compile_source
from xrpstudio.link import LinkError, RobotLink, SerialLink, TcpLink
from xrpstudio.vm import VM, VMError

NAME = "zz_check"


class Quiet:
    def __init__(self):
        self.lines = []

    def print(self, text):
        self.lines.append(text)


def expected(prog):
    host = Quiet()
    try:
        for _ in VM(prog, host).run():
            pass
    except VMError as e:
        return host.lines, ("error", f"{e.line} {e.message}")
    return host.lines, ("done", "")


def on_robot(robot, name, limit=30):
    while not robot.events.empty():
        robot.events.get_nowait()
    robot.run(name, now=True)
    lines, end = [], time.monotonic() + limit
    while True:
        kind, text = robot.events.get(timeout=max(0.1, end - time.monotonic()))
        if kind == "output":
            lines.append(text)
        elif kind in ("done", "stopped", "error", "lost"):
            return lines, (kind, text)


def arithmetic(seed, n=12):
    """A program full of awkward sums that must not stop early."""
    rng = random.Random(seed)
    src = []
    for i in range(n):
        a = rng.choice((round(rng.uniform(-999, 999), 3), rng.randint(-50, 50),
                        rng.uniform(1, 9) * 10.0 ** rng.randint(-9, 9)))
        b = rng.choice((round(rng.uniform(0.01, 99), 2), -rng.randint(1, 20)))
        src += [f"a = {a!r}", f"b = {b!r}",
                f"print(a + b, a - b, a * b, a / b, a // b, a % b)",
                f"print(a, f'{{b:.{i % 7}f}}', round(a), int(a), a < b, a ** 3)"]
    return "\n".join(src)


def main():
    failed = 0

    def check(what, ok, detail=""):
        nonlocal failed
        failed += not ok
        print(f"{'PASS' if ok else 'FAIL'}  {what}" + ("" if ok else f"\n      {detail}"))

    try:
        robot = RobotLink(TcpLink() if "--wifi" in sys.argv[1:] else SerialLink())
        before = robot.list()
        print("robot status:", robot.status())

        programs = {"arithmetic %d" % s: arithmetic(s) for s in range(6)}
        programs["functions and loops"] = (
            "def fact(n):\n  if n < 2:\n    return 1\n  return n * fact(n - 1)\n"
            "for i in range(14):\n  print(i, fact(i))")
        programs["an error"] = "print(1)\nx = 0\nprint(1 / x)"
        programs["a long line"] = 'print("' + "caf\u00e9 " * 60 + '")'
        programs["close to the size limit"] = \
            "x = 1\n" + "x = x + 1\n" * 330 + "print(x)"
        for what, src in programs.items():
            prog = compile_source(src)
            data = prog.to_bytes()
            t = time.monotonic()
            robot.send(NAME, data)
            took = time.monotonic() - t
            got, want = on_robot(robot, NAME), expected(prog)
            check(f"{what} ({len(data)} bytes, sent in {took:.1f} s)", got == want,
                  f"robot {got}\n      wanted {want}")

        good = compile_source("print(42)").to_bytes()
        robot.send(NAME, good)
        bad = bytearray(good)
        bad[-1] ^= 1
        for what, commands in {
            "a damaged transfer": [f"put {NAME} {len(bad)}", f"data 0 {bad.hex()}",
                                   f"end {zlib.crc32(good):08x}"],
            "a transfer with a piece missing": [f"put {NAME} {len(good)}",
                                                f"data 0 {good[:20].hex()}",
                                                f"end {zlib.crc32(good):08x}"],
            "a file that is not a program": [f"put {NAME} 40", f"data 0 {'00' * 40}",
                                             f"end {zlib.crc32(bytes(40)):08x}"],
            "a bad name": ["put ../x 100"],
        }.items():
            try:
                for c in commands:
                    robot.command(c)
                check(f"{what} is refused", False, "it was accepted")
            except LinkError as e:
                check(f"{what} is refused ({e})", True)
        check("the old program is still there after those",
              on_robot(robot, NAME) == (["42"], ("done", "")))

        robot.send(NAME, compile_source("while True:\n  wait(0.01)").to_bytes())
        for how in ("prog stop", "stop"):
            robot.run(NAME, now=True)
            while robot.events.get(timeout=5)[0] != "start":
                pass
            time.sleep(0.3)
            t = time.monotonic()
            if how == "stop":
                robot.link.write(b"stop\r")
            else:
                robot.stop()
            kind = robot.events.get(timeout=3)[0]
            check(f"'{how}' ends an endless program "
                  f"({(time.monotonic() - t) * 1000:.0f} ms)", kind == "stopped", kind)

        robot.remove(NAME)
        check("clean-up", robot.list() == before, robot.list())
        robot.close()
    except LinkError as e:
        check("talking to the robot", False, e)
    print("\nAll good." if not failed else f"\n{failed} failed.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
