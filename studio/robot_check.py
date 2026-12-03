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

import queue
import random
import sys
import time
import zlib
from collections.abc import Generator

from xrpstudio.compiler import compile_source
from xrpstudio.link import LinkError, RobotLink, SerialLink, TcpLink
from xrpstudio.pcode import Program
from xrpstudio.vm import VM, VMError

NAME = "zz_check"


class Quiet:
    def __init__(self) -> None:
        self.lines: list[str] = []

    def print(self, text: str) -> None:
        self.lines.append(text)

    def call(self, fid: int, args: list[float]) -> Generator[int, None, float]:
        raise AssertionError("these programs only calculate and print")


Result = tuple[list[str], tuple[str, str]]      # the lines printed, how it ended


def expected(prog: Program) -> Result:
    host = Quiet()
    try:
        for _ in VM(prog, host).run():
            pass
    except VMError as e:
        return host.lines, ("error", f"{e.line} {e.message}")
    return host.lines, ("done", "")


def next_event(robot: RobotLink, seconds: float) -> tuple[str, str]:
    try:
        return robot.events.get(timeout=max(0.1, seconds))
    except queue.Empty:
        raise LinkError("The robot's program went quiet") from None


def on_robot(robot: RobotLink, name: str, limit: float = 30) -> Result:
    while not robot.events.empty():
        robot.events.get_nowait()
    robot.run(name, now=True)
    lines: list[str] = []
    end = time.monotonic() + limit
    while True:
        kind, text = next_event(robot, end - time.monotonic())
        if kind == "output":
            lines.append(text)
        elif kind in ("done", "stopped", "error", "lost"):
            return lines, (kind, text)


def arithmetic(seed: int, n: int = 12) -> str:
    """A program full of awkward sums that must not stop early."""
    rng = random.Random(seed)
    src = []
    for i in range(n):
        a: float = rng.choice((round(rng.uniform(-999, 999), 3), rng.randint(-50, 50),
                        rng.uniform(1, 9) * 10.0 ** rng.randint(-9, 9)))
        b: float = rng.choice((round(rng.uniform(0.01, 99), 2), -rng.randint(1, 20)))
        src += [f"a = {a!r}", f"b = {b!r}",
                "print(a + b, a - b, a * b, a / b, a // b, a % b)",
                f"print(a, f'{{b:.{i % 7}f}}', round(a), int(a), a < b, a ** 3)"]
    return "\n".join(src)


class Checks:
    def __init__(self) -> None:
        self.failed = 0

    def check(self, what: str, ok: bool, detail: object = "") -> None:
        self.failed += not ok
        print(f"{'PASS' if ok else 'FAIL'}  {what}" + ("" if ok else f"\n      {detail}"))

    def same_results(self, robot: RobotLink) -> None:
        programs = {f"arithmetic {s}": arithmetic(s) for s in range(6)}
        programs["functions and loops"] = (
            "def fact(n):\n  if n < 2:\n    return 1\n  return n * fact(n - 1)\n"
            "for i in range(14):\n  print(i, fact(i))")
        programs["an error"] = "print(1)\nx = 0\nprint(1 / x)"
        programs["a long line"] = 'print("' + "caf\u00e9 " * 60 + '")'
        programs["text with line breaks"] = 'print("one\\ntwo\\n")'
        programs["close to the size limit"] = \
            "x = 1\n" + "x = x + 1\n" * 330 + "print(x)"
        for what, src in programs.items():
            prog = compile_source(src)
            data = prog.to_bytes()
            t = time.monotonic()
            robot.send(NAME, data)
            took = time.monotonic() - t
            got, want = on_robot(robot, NAME), expected(prog)
            self.check(f"{what} ({len(data)} bytes, sent in {took:.1f} s)", got == want,
                       f"robot {got}\n      wanted {want}")

    def refusals(self, robot: RobotLink) -> None:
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
                self.check(f"{what} is refused", False, "it was accepted")
            except LinkError as e:
                self.check(f"{what} is refused ({e})", True)
        self.check("the old program is still there after those",
                   on_robot(robot, NAME) == (["42"], ("done", "")))

    def stopping(self, robot: RobotLink) -> None:
        robot.send(NAME, compile_source("while True:\n  wait(0.01)").to_bytes())
        for how in ("prog stop", "stop"):
            robot.run(NAME, now=True)
            while next_event(robot, 5)[0] != "start":
                pass
            time.sleep(0.3)
            t = time.monotonic()
            if how == "stop":
                robot.link.write(b"stop\r")
            else:
                robot.stop()
            kind = next_event(robot, 3)[0]
            self.check(f"'{how}' ends an endless program "
                       f"({(time.monotonic() - t) * 1000:.0f} ms)", kind == "stopped", kind)

    def clean_up(self, robot: RobotLink, before: list[tuple[str, int]]) -> None:
        robot.make_idle()
        if NAME in [name for name, _ in robot.list()]:
            robot.remove(NAME)
        self.check("clean-up", robot.list() == before, robot.list())

    def all(self, robot: RobotLink) -> None:
        # An earlier check that was cut short may have left its program.
        before = [(name, size) for name, size in robot.list() if name != NAME]
        print("robot status:", robot.status())
        try:
            self.same_results(robot)
            self.refusals(robot)
            self.stopping(robot)
        except LinkError as e:
            self.check("talking to the robot", False, e)
        finally:
            self.clean_up(robot, before)


def main() -> int:
    checks = Checks()
    try:
        robot = RobotLink(TcpLink() if "--wifi" in sys.argv[1:] else SerialLink())
        try:
            checks.all(robot)
        finally:
            robot.close()
    except LinkError as e:
        checks.check("talking to the robot", False, e)
    print("\nAll good." if not checks.failed else f"\n{checks.failed} failed.")
    return 1 if checks.failed else 0


if __name__ == "__main__":
    sys.exit(main())
