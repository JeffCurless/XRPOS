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

"""Check the student book against XRP Studio:  check.py <output folder>

Runs every program in programs/ on the simulated robot, and compares the results
the text quotes (FACTS).  Writes the parts of the book that come from Studio: what
each program prints, the table of robot functions and the error messages.
"""

import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "studio"))

from xrpstudio import lang                                          # noqa: E402
from xrpstudio.compiler import CompileError, compile_source         # noqa: E402
from xrpstudio.sim import Simulation                                # noqa: E402
from xrpstudio.world import load_all                                # noqa: E402

WORLDS = {w.name: w for w in load_all()}
WORLD = {"avoid": "Obstacles", "bump_count": "Obstacles", "maze": "Maze",
         "line_look": "Line course", "line_if": "Line course",
         "line_follow": "Line course", "line_timer": "Line course"}
# The sensor only looks ahead, so this one brushes a wall with its side (chapter 8).
MAY_TOUCH = {"avoid"}
ENDLESS = {"avoid", "line_if", "line_follow", "guard", "button_squares"}

# What the text says: program -> (seconds, cm from the start at the end).
FACTS = {"square": (9.7, 2.3), "ten_squares": (97.2, 22.9),
         "better_squares": (96.8, 0.9),
         # chapter 11: the speed table and "6.8 seconds"
         "park2": (5.6, 127.0), "park3": (6.8, 122.7)}

BROKEN = (HERE / "programs" / "broken.txt").read_text(encoding="utf-8")

# Mistakes for chapter 3 and appendix B: (name, program).
ERRORS = [
    ("spelling", "driv(30)\nturn(90)"),
    ("bracket", "drive(30\nturn(90)"),
    ("novalue", "drive()"),
    ("nobrackets", "stop"),
    ("colon", "for side in range(4)\n    drive(40)"),
    ("indent", "for side in range(4):\ndrive(40)"),
    ("badindent", "drive(40)\n    turn(90)"),
    ("variable", "size = 40\ndrive(sise)"),
    ("capital", "led(true)"),
    ("equals", "size == 40"),
    ("reserved", "distance = 40"),
    ("order", "square(40)\ndef square(size):\n    drive(size)"),
    ("toomany", "turn(90, 0.5, 3)"),
    ("import", "import XRPLib"),
    ("dot", "robot.drive(30)"),
    ("fix1", BROKEN),
    ("fix2", BROKEN.replace("(40\n", "(40)\n")),
    ("fix3", BROKEN.replace("(40\n", "(40)\n").replace("Drive", "drive")),
    ("addtext", 'print("Lap " + 3)'),
]


def run(source, world="Open floor", ms=300000, slip=0.0):
    """Run a program to its end, or for ms. A waiting robot gets its button."""
    out = []
    sim = Simulation(WORLDS[world], slip, out.append)
    sim.start(compile_source(source))
    sim.bumped = False
    while sim.running and sim.program_ms < ms:
        sim.robot.button = (sim.robot.waiting_for_button
                            and sim.program_ms % 1000 > 700)
        sim.advance(10)
        sim.bumped |= sim.robot.touching
    sim.ended = not sim.running
    sim.stop()
    sim.advance(500)
    sim.out = out
    x, y, _ = sim.robot.world.start
    sim.off = math.hypot(sim.robot.x - x, sim.robot.y - y)
    return sim


def tex(s):
    for a, b in (("{", r"\{"), ("}", r"\}"), ("_", r"\_"),
                 ("&", r"\&"), ("%", r"\%"), ("#", r"\#"), ("^", r"\^{}"),
                 ("'", r"\textquotesingle{}"), ('"', r"\textquotedbl{}")):
        s = s.replace(a, b)
    return s


def main():
    out_dir = Path(sys.argv[1])
    out_dir.mkdir(parents=True, exist_ok=True)
    bad = 0
    for p in sorted((HERE / "programs").rglob("*.py")):
        name, source = p.stem, p.read_text(encoding="utf-8")
        sim = run(source, WORLD.get(name, "Open floor"),
                  60000 if name in ENDLESS else 300000)
        problems = []
        if sim.bumped != (name in MAY_TOUCH):
            problems.append("touched a wall" if sim.bumped else "never touched a wall")
        if sim.ended == (name in ENDLESS):
            problems.append("did not end" if not sim.ended else "ended")
        if max(map(len, source.split("\n"))) > 62:
            problems.append("a line is too long for the page")
        if name in FACTS:
            t, off = FACTS[name]
            if abs(sim.program_ms / 1000 - t) > 0.1 or abs(sim.off - off) > 0.1:
                problems.append(f"the text says {t} s and {off} cm")
        bad += bool(problems)
        print(f"{name:17}{sim.program_ms / 1000:7.1f} s  {sim.off:5.1f} cm from start"
              f"  yaw {sim.robot.yaw:7.1f}  {'; '.join(problems) or 'ok'}")
        (out_dir / f"{name}.out").write_text("\n".join(sim.out) + "\n", encoding="utf-8")

    with open(out_dir / "errors.tex", "w", encoding="utf-8") as f:
        for name, source in ERRORS:
            try:
                compile_source(source)
            except CompileError as e:
                msg = f"Line {e.line}: {e.message}"
                print(f"{name:11}{msg}")
                f.write(f"\\expandafter\\def\\csname err@{name}\\endcsname"
                        f"{{{tex(msg)}}}\n")
            else:
                print(f"{name}: no error!")
                bad += 1

    with open(out_dir / "functions.tex", "w", encoding="utf-8") as f:
        for fn in lang.FUNCS.values():
            f.write(f"\\fn{{{tex(lang.signature(fn))}}}{{{tex(fn.help)}}}\n")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
