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

"""Make the student book's screenshots again:  screenshots.py [--print] [name ...]

--print takes the whole-window pictures again in a narrower window, for the 6 x 9 inch
edition, so that the writing in them is still big enough to read.  They go in
images/print.

Opens the real XRP Studio window, with a clock this script controls, so every
picture is taken at the same moment.  Only Studio's own windows are captured, with
ImageMagick's `import`, which needs X or XWayland.  The robot is a pretend one, so
the WiFi name and password shown are invented.
"""

import re
import sys
import time
import tkinter as tk
from pathlib import Path
from subprocess import run

HERE = Path(__file__).resolve().parent
STUDIO = HERE.parents[1] / "studio"
sys.path[:0] = [str(STUDIO), str(STUDIO / "tests")]

from test_link import FakeLink                                      # noqa: E402
from xrpstudio import app as studio                                 # noqa: E402

SIZE = "1120x760"
PRINT_SIZE = "900x640"
PRINT = {"window", "first_running", "error", "square", "ten_squares_running",
         "stop_at_wall"}


class Clock:
    now = 0.0

    def monotonic(self):
        return self.now


clock = Clock()
studio.time = clock
studio.App.tick = lambda self: None         # this script ticks instead
studio.messagebox.askokcancel = lambda *a, **kw: True


class Shooter:
    def __init__(self, only, size=SIZE, folder="images"):
        self.only = only
        self.folder = HERE / folder
        self.folder.mkdir(exist_ok=True)
        self.root = tk.Tk()
        self.root.geometry(size)
        self.app = studio.App(self.root)
        self.settle()

    def settle(self, s=0.3):
        end = time.monotonic() + s
        while time.monotonic() < end:
            self.root.update()
            time.sleep(0.01)

    def load(self, name, world="Open floor"):
        self.app.stop()
        source = (HERE / "programs" / f"{name}.py").read_text(encoding="utf-8")
        self.app.load_text(source, Path(f"{name}.py"))
        self.app.world.set(world)
        self.app.reset()
        self.app.clear_output()
        self.app.behind = 0.0
        self.app._tick()

    def play(self, seconds):
        """Run the program for this long, or to its end if that is sooner."""
        self.app.run()
        self.app.last = clock.now
        self.ticks(seconds)

    def ticks(self, seconds):
        for _ in range(round(seconds * 20)):
            clock.now += 0.05
            self.app._tick()
            if not self.app.sim.running:
                break
        self.settle(0.1)

    def shoot(self, name, win=None):
        if self.only and name not in self.only:
            return
        win = win or self.root
        win.winfo_toplevel().lift()
        self.settle()
        wid = hex(win.winfo_id())
        if win is self.root:            # the menu bar is in the window around it
            tree = run(["xwininfo", "-tree", "-id", wid], check=True,
                       capture_output=True, text=True).stdout
            wid = re.search(r"Parent window id: (0x[0-9a-f]+)", tree)[1]
        out = self.folder / f"{name}.png"
        run(["import", "-window", wid, "-strip", str(out)], check=True)
        print(out.name)

    def program(self, name, seconds=400, world="Open floor", picture=None,
                view=False):
        self.load(name, world)
        self.play(seconds)
        self.shoot(picture or name, self.app.view if view else None)

    def robot_events(self, *events):
        for e in events:
            self.app._robot_event(*e)

    def wait_idle(self):
        while self.app.busy:
            self.app._robot_tick()
            self.settle(0.05)
        self.app._robot_tick()

    def all(self):
        app = self.app
        self.load("first")
        self.shoot("window")
        self.program("first", 0.9, picture="first_running")
        self.program("there_and_back", view=True)
        app.world.set("Open floor")

        # A spelling mistake.
        self.load("first")
        app.load_text("# My XRP program\n\ndriv(30)\nturn(90)\n", Path("first.py"))
        app.run()
        self.shoot("error")

        self.program("square")
        self.program("ten_squares", 46, picture="ten_squares_running")
        self.program("ten_squares", picture="ten_squares_view", view=True)
        self.program("better_squares", picture="better_squares_view", view=True)
        self.program("flower", view=True)
        self.program("growing", view=True)
        self.program("shapes", view=True)
        self.program("stop_at_wall")
        self.program("avoid", 40, "Obstacles", "avoid_view", view=True)
        self.program("line_follow", 12, "Line course", "line_follow_view", view=True)
        self.load("wave")
        self.play(1)
        app.sim.robot.button = True
        self.ticks(0.2)
        app.sim.robot.button = False
        self.ticks(0.5)
        self.shoot("wave")
        self.program("maze", 400, "Maze", view=True)
        self.load("park3")
        self.play(1)
        app.sim.robot.button = True
        self.ticks(0.2)
        app.sim.robot.button = False
        self.ticks(400)
        self.shoot("park_view", app.view)

        # A pretend robot.
        self.load("square")
        FakeLink.name = "USB"
        studio.open_link = FakeLink
        app.connect()
        self.wait_idle()
        app.clear_output()
        self.shoot("connected")
        app.send(run=True)
        self.wait_idle()
        self.robot_events(("button", ""))
        self.shoot("press_button")
        self.robot_events(("start", ""), ("output", "Back at the start!"), ("done", ""))
        self.shoot("robot_done")
        before = set(self.root.winfo_children())
        app.wifi()
        self.wait_idle()
        win = (set(self.root.winfo_children()) - before).pop()
        self.settle()
        self.shoot("wifi", win)
        win.destroy()
        app.robot.close()
        self.root.destroy()


if __name__ == "__main__":
    names = set(sys.argv[1:])
    if "--print" in names:
        Shooter(names - {"--print"} or PRINT, PRINT_SIZE, "images/print").all()
    else:
        Shooter(names).all()
