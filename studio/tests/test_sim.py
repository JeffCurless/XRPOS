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

"""The simulated robot."""

import json
import math
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import xrpstudio
from xrpstudio import model
from xrpstudio.compiler import compile_source
from xrpstudio.sim import Robot, Simulation
from xrpstudio.world import WORLD_DIR, World, WorldError, load_all

EXAMPLES = Path(xrpstudio.__file__).parent / "examples"
WORLDS = {w.name: w for w in load_all()}
BIG_FLOOR = World({"size": [1000, 1000], "start": [500, 500, 0]})


class Run(Simulation):
    """A simulation that remembers what happened."""

    def __init__(self, world, slip):
        self.out: list[str] = []
        self.bumped = False
        super().__init__(world, slip, self.out.append)


def run(source, world=BIG_FLOOR, ms=60000, slip=0.0, press_at=None):
    sim = Run(world, slip)
    sim.start(compile_source(source))
    while sim.running and sim.program_ms < ms:
        if press_at is not None:
            sim.robot.button = press_at <= sim.program_ms < press_at + 200
        sim.advance(10)
        sim.bumped |= sim.robot.touching
    sim.advance(500)                        # roll to a stop
    return sim


class Moves(unittest.TestCase):
    def test_drive(self):
        for cm in (30, -30, 100):
            r = run(f"drive({cm})").robot
            self.assertAlmostEqual(r.x - 500, cm, delta=1)
            self.assertAlmostEqual(r.y, 500, delta=0.5)

    def test_turn_and_direction(self):
        for deg in (90, -90, 180, 360):
            r = run(f"turn({deg})").robot
            self.assertAlmostEqual(r.angle, deg, delta=2)

    def test_positive_turn_is_left(self):
        r = run("turn(90)\ndrive(20)").robot
        self.assertGreater(r.y, 515)

    def test_set_speed_keeps_going_during_wait(self):
        r = run("set_speed(20, 20)\nwait(3)").robot
        self.assertAlmostEqual(r.x - 500, 60, delta=3)

    def test_turns_take_as_long_as_the_real_robot(self):
        # xrptest turncal, 2026-12-03, XRPOS 0.4.8: mean times of the encoder turns.
        for effort, real_ms in ((0.5, 891), (0.3, 1348)):
            r = Robot(BIG_FLOOR)
            for ms in r.f_turn(90, effort):
                for _ in range(ms):
                    r.step()
            self.assertAlmostEqual(r.ms, real_ms, delta=real_ms * 0.1)

    def test_gyro_turns_survive_a_slippery_floor(self):
        self.assertAlmostEqual(run("turn(90)", slip=0.3).robot.angle, 90, delta=3)
        spin = "set_effort(-0.4, 0.4)\nwait(1)"
        self.assertLess(run(spin, slip=0.3).robot.angle,
                        0.9 * run(spin).robot.angle)

    def test_blocked_drive_gives_up(self):
        w = World({"size": [100, 100], "start": [50, 50, 0]})
        # The wheels of the simulated robot slip against the wall.
        sim = run("drive(200)\nprint(1)", w)
        self.assertTrue(sim.bumped)
        self.assertAlmostEqual(sim.robot.x, 100 - model.BODY_RADIUS_CM, delta=0.1)

    def test_same_every_time(self):
        a, b = (run("set_effort(-0.4, 0.4)\nwait(2)", slip=0.3) for _ in "ab")
        self.assertEqual(a.robot.angle, b.robot.angle)


class Sensors(unittest.TestCase):
    def test_distance(self):
        w = World({"size": [100, 100], "start": [50, 50, 0]})
        self.assertAlmostEqual(Robot(w).range_cm(), 50 - model.RANGE_AHEAD_CM, delta=0.1)

    def test_nothing_in_range_gives_999(self):
        self.assertEqual(run("print(distance())").out, ["999"])

    def test_line_sides(self):
        for y, left_darker in ((51, True), (49, False)):
            w = World({"size": [100, 100], "start": [20, 50, 0],
                       "lines": [{"width": 1, "points": [[0, y], [100, y]]}]})
            r = Robot(w)
            self.assertEqual(r.line(+1) > r.line(-1), left_darker)

    def test_button(self):
        sim = run("wait_button()\nprint(1)", press_at=1000)
        self.assertEqual(sim.out, ["1"])
        self.assertGreater(sim.program_ms, 1200)

    def test_heading_stays_in_range(self):
        self.assertTrue(350 < float(run("turn(-5)\nprint(heading())").out[0]) < 360)


class WorldFiles(unittest.TestCase):
    """Worlds that people add themselves."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()     # pylint: disable=consider-using-with
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        shutil.copy(WORLD_DIR / "1_open_floor.json", self.dir)
        patch = mock.patch("xrpstudio.world.WORLD_DIR", self.dir)
        patch.start()
        self.addCleanup(patch.stop)

    def test_a_copy_with_the_same_name_is_listed_too(self):
        shutil.copy(WORLD_DIR / "1_open_floor.json", self.dir / "9_mine.json")
        self.assertEqual([w.name for w in load_all()],
                         ["Open floor", "Open floor (9_mine)"])

    def test_a_bad_file_is_left_out_and_reported(self):
        good = {"size": [100, 100], "start": [50, 50, 0]}
        for text in ("", "[]", '{"size": [100, 100],}',
                     json.dumps({"size": [100, 100]}),
                     json.dumps({**good, "size": [0, 0]}),
                     json.dumps({**good, "size": 5}),
                     json.dumps({**good, "walls": [[1, 2, 3]]}),
                     json.dumps({**good, "boxes": [["a", 2, 3, 4]]}),
                     json.dumps({**good, "lines": [{"points": [], "closed": True}]})):
            with self.subTest(text):
                (self.dir / "9_mine.json").write_text(text, encoding="utf-8")
                problems: list[str] = []
                self.assertEqual([w.name for w in load_all(problems)], ["Open floor"])
                self.assertEqual(len(problems), 1)
                self.assertIn("9_mine.json", problems[0])
                with self.assertRaises(WorldError):
                    load_all()


class Examples(unittest.TestCase):
    def example(self, name, world, **kw):
        return run((EXAMPLES / name).read_text(encoding="utf-8"), WORLDS[world], **kw)

    def test_all_compile(self):
        files = list(EXAMPLES.glob("*.py"))
        self.assertTrue(files)
        for p in files:
            compile_source(p.read_text(encoding="utf-8"))

    def test_square_comes_home(self):
        r = self.example("1_square.py", "Open floor").robot
        x, y, _ = WORLDS["Open floor"].start
        self.assertLess(math.hypot(r.x - x, r.y - y), 5)

    def test_avoid_keeps_moving(self):
        sim = self.example("2_avoid.py", "Obstacles", ms=30000)
        self.assertGreater(len(sim.robot.trail), 200)
        self.assertTrue(sim.out)

    def test_line_follower_stays_on_the_line(self):
        w = WORLDS["Line course"]
        sim = Simulation(w)
        sim.start(compile_source((EXAMPLES / "3_line_follow.py").read_text()))
        while sim.program_ms < 35000:
            sim.advance(50)
            x, y = sim.robot.ahead(model.LINE_AHEAD_CM)
            self.assertGreater(w.darkness(x, y), 0, f"lost at {sim.program_ms} ms")
        self.assertGreater(sim.robot.angle, 360)        # more than one lap

    def test_wave(self):
        self.assertEqual(self.example("4_wave.py", "Open floor", press_at=300).out,
                         ["Press the button", "Goodbye"])

    def test_maze(self):
        sim = self.example("5_maze.py", "Maze")
        self.assertFalse(sim.running or sim.bumped)
        self.assertGreater(sim.robot.y, 125)


class Lines(unittest.TestCase):
    """Stopping at each line, as the window does at slow speed."""

    def lines(self, source):
        sim = Simulation(BIG_FLOOR)
        sim.start(compile_source(source))
        seen = []
        while sim.running:
            if sim.advance(100, by_line=True) < 100:
                seen.append(sim.line)
        return seen

    def test_while(self):
        self.assertEqual(self.lines("x = 0\nwhile x < 2:\n    x = x + 1\nled(1)\n"),
                         [1, 2, 3, 2, 3, 2, 4])

    def test_for(self):
        self.assertEqual(self.lines("for i in range(2):\n    led(i)\nled(1)\n"),
                         [1, 2, 1, 2, 1, 3])

    def test_break(self):
        self.assertEqual(self.lines(
            "x = 0\nwhile True:\n    x = x + 1\n    if x == 2:\n        break\nled(1)\n"),
            [1, 3, 4, 2, 3, 4, 5, 6])

    def test_skipped_lines_are_not_shown(self):
        self.assertEqual(self.lines(
            "x = 1\nif x == 1:\n    if x == 2:\n        led(1)\nelse:\n    led(0)\nx = 3\n"),
            [1, 2, 3, 7])

    def test_function(self):
        seen = self.lines("def f(a):\n    if a == 2:\n        led(1)\n\nf(1)\nled(0)\n")
        self.assertEqual(seen, [5, 2, 6])

    def test_wait_0_is_not_a_line(self):
        self.assertEqual(self.lines("wait(0)\nwait(0)\n"), [1, 2])

    def test_stopping_changes_nothing(self):
        for name, world in (("3_line_follow.py", "Line course"), ("5_maze.py", "Maze"),
                            ("2_avoid.py", "Obstacles")):
            with self.subTest(name):
                prog = compile_source((EXAMPLES / name).read_text())
                results = []
                for by_line in (False, True):
                    out: list[str] = []
                    sim = Simulation(WORLDS[world], 0.3, out.append)
                    sim.start(prog)
                    left = 15000
                    while left:
                        left -= sim.advance(left, by_line)
                    r = sim.robot
                    results.append((r.x, r.y, r.angle, r.ms, sim.program_ms, out))
                self.assertEqual(results[0], results[1])


if __name__ == "__main__":
    unittest.main()
