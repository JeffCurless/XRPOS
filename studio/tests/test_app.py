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

"""The window, with a pretend robot.  Skipped where no window can be opened."""

import tempfile
import threading
import time
import tkinter as tk
import unittest
from pathlib import Path
from tkinter import ttk
from unittest import mock

from xrpstudio import app as studio
from xrpstudio import dialogs, world

from .test_link import FakeLink


class SlowLink(FakeLink):
    """Answers nothing more while it is held."""

    def __init__(self):
        super().__init__()
        self.go = threading.Event()
        self.go.set()

    def write(self, data):
        self.go.wait(2)
        super().write(data)


class Window(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError as e:
            self.skipTest(str(e))
        self.addCleanup(self.close)
        self.root.withdraw()
        self.fake = SlowLink()
        self.messagebox = mock.Mock()       # the app's dialogs, never shown
        for name, value in (("open_link", lambda: self.fake),
                            ("messagebox", self.messagebox)):
            patch = mock.patch.object(studio, name, value)
            patch.start()
            self.addCleanup(patch.stop)

    def close(self):
        for timer in self.root.tk.splitlist(self.root.tk.call("after", "info")):
            self.root.tk.call("after", "cancel", timer)
        self.root.destroy()

    def open(self):
        app = studio.App(self.root)

        def disconnect():
            if app.robot:
                app.robot.close()
        self.addCleanup(disconnect)
        return app

    def wait_idle(self, app):
        end = time.monotonic() + 5
        while app.busy:
            self.assertLess(time.monotonic(), end, "still busy")
            self.root.update()
            time.sleep(0.005)

    def shown(self, app):
        return app.output.get("1.0", "end-1c")

    def test_buttons_are_off_while_the_robot_is_busy(self):
        app = self.open()
        app.connect()
        self.wait_idle(app)

        def off():
            """Whether each button and menu entry is off."""
            return [b.instate(["disabled"])
                    for b in (app.connect_button, app.robot_run_button)] + [
                app.robot_menu.entrycget(label, "state") == "disabled"
                for label in ("Send", "Run at power-on", "Remove start-up", "WiFi...")]

        def press(label):
            win = next(w for w in self.root.winfo_children()
                       if isinstance(w, tk.Toplevel))
            for bar in win.winfo_children():
                for b in bar.winfo_children():
                    if isinstance(b, ttk.Button) and b.cget("text") == label:
                        b.invoke()
                        return
            self.fail(f"no button {label}")

        for what, action in (
                ("send", app.send),
                ("remove start-up", app.remove_start_up),
                ("wifi", app.wifi),
                ("new password", lambda: press("New password")),
                ("wifi off", lambda: press("Turn WiFi off"))):
            with self.subTest(what):
                self.assertFalse(any(off()))
                self.fake.go.clear()
                action()
                self.assertTrue(app.busy)
                self.assertTrue(all(off()))
                self.assertFalse(app.robot_stop_button.instate(["disabled"]))
                self.fake.go.set()
                self.wait_idle(app)

    def test_run_warns_when_the_power_is_off(self):
        app = self.open()
        app.connect()
        self.wait_idle(app)
        app.editor.set('print("hi")\n')
        ask = self.messagebox.askokcancel

        def sent():
            return [line for line in self.fake.seen if line.startswith("prog put")]

        ask.reset_mock()
        app.send(run=True)              # power on: no question
        self.wait_idle(app)
        ask.assert_not_called()
        self.assertEqual(len(sent()), 1)

        self.fake.battery = "0.24|off"
        for answer, puts in ((False, 1), (True, 2)):
            with self.subTest(run_anyway=answer):
                ask.reset_mock()
                ask.return_value = answer
                before = app.robot_label.cget("text")
                app.send(run=True)
                self.wait_idle(app)
                ask.assert_called_once()
                self.assertIn("0.2 V", ask.call_args.args[1])
                self.assertEqual(len(sent()), puts)
                if not answer:          # cancelled: the status is as it was
                    self.assertEqual(app.robot_label.cget("text"), before)

        self.fake.battery = None        # XRPOS 0.4.17 cannot say: just run
        ask.reset_mock()
        app.send(run=True)
        self.wait_idle(app)
        ask.assert_not_called()
        self.assertEqual(len(sent()), 3)

    def toplevel(self, title):
        for w in self.root.winfo_children():
            if isinstance(w, tk.Toplevel) and w.title() == title:
                return w
        return self.fail(f"no window {title}")

    def texts(self, win):
        return [w.cget("text") for w in win.winfo_children() if isinstance(w, ttk.Label)]

    def test_robot_info(self):
        app = self.open()

        def state():
            return app.help_menu.entrycget("Robot info...", "state")

        self.assertEqual(state(), "disabled")
        app.connect()
        self.wait_idle(app)
        self.assertEqual(state(), "normal")
        app.robot_info()
        self.wait_idle(app)
        shown = self.texts(self.toplevel("Robot info"))
        for text in ("pretend", "0.4.18", "0.7.4", "XRP Beta controller (Pico W)",
                     "7.2 V"):
            self.assertIn(text, shown)
        self.assertEqual(app.robot_label.cget("text"), "Connected (pretend)")
        self.toplevel("Robot info").destroy()

        app.robot.link.battery = "3.10|off"
        app.robot_info()
        self.wait_idle(app)
        shown = self.texts(self.toplevel("Robot info"))
        self.assertTrue(any(t.startswith("3.1 V") and "power switch off" in t
                            for t in shown), shown)

    def test_about(self):
        app = self.open()
        with mock.patch.object(dialogs, "webbrowser") as browser:
            app.about()
            win = self.toplevel("About XRP Studio")
            self.assertIn(f"XRP Studio {dialogs.studio_version()}", self.texts(win))
            link = next(w for w in win.winfo_children()
                        if isinstance(w, ttk.Label) and w.cget("text") == dialogs.REPO_URL)
            link.event_generate("<Button-1>")
            browser.open.assert_called_once_with(dialogs.REPO_URL)
        self.assertRegex(dialogs.studio_version(), r"^\d+\.\d+\.\d+$")

    def play(self, app, source, speed, seconds):
        """Run a program on a pretend clock. Returns the line shown in each frame."""
        app.editor.set(source)
        app.speed.set(speed)
        seen = []
        with mock.patch.object(studio, "time") as clock:
            clock.monotonic.return_value = 1000.0
            app.run()
            for _ in range(round(seconds / 0.025)):
                clock.monotonic.return_value += 0.025
                app.tick()
                at = app.editor.text.tag_ranges("running")
                seen.append(int(str(at[0]).split(".", maxsplit=1)[0]) if at else None)
        return seen

    def test_slow_holds_each_line(self):
        seen = self.play(self.open(), "x = 1\nx = 2\nx = 3\nwait(5)\n",
                         -studio.SPEED_END, 3.5)
        for line in (1, 2, 3):
            self.assertAlmostEqual(seen.count(line), 40, delta=2)
        self.assertEqual(seen, sorted(seen))

    def test_moving_the_slider_ends_a_long_hold(self):
        app = self.open()
        self.play(app, "x = 1\nwait(5)\n", -studio.SPEED_END, 0.1)
        self.assertGreater(app.held, 500)
        app.last = None                 # back to the real clock
        app.speed.set(0)
        app.tick()
        self.assertEqual(app.held, 0)

    def test_normal_speed_shows_only_lines_that_last(self):
        app = self.open()
        self.assertEqual(
            set(self.play(app, "x = 0\nwhile True:\n    x = x + 1\n    wait(0.01)\n",
                          0, 1)), {None})
        self.assertIn(1, self.play(app, "drive(30)\n", 0, 1))

    def test_fast_shows_no_line(self):
        self.assertEqual(set(self.play(self.open(), "drive(30)\n", 5, 0.5)), {None})

    def test_the_slider_snaps_to_normal(self):
        app = self.open()
        app.speed_scale.set(0.5)
        self.assertEqual(app.speed.get(), 0)
        app.speed_scale.set(-3)
        self.assertEqual(app.speed.get(), -3)

    def test_a_program_with_a_mistake_says_so(self):
        app = self.open()
        app.editor.set(r'print("\ud800")')
        app.run()
        self.assertIn("Line 1: this text has a character", self.shown(app))

    def test_a_bad_world_file_is_reported(self):
        def load_all(problems):
            problems.append("9_mine.json: 'size' is missing")
            return world.load_all([])
        with mock.patch.object(studio, "load_all", load_all):
            self.assertIn("cannot be used: 9_mine.json", self.shown(self.open()))

    def test_opening_a_file_from_windows(self):
        app = self.open()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "mine.py"
            path.write_text("drive(30)\n", encoding="utf-8-sig")
            with mock.patch("tkinter.filedialog.askopenfilename",
                            return_value=str(path)):
                app.open()
        self.assertEqual(app.editor.get(), "drive(30)\n")


if __name__ == "__main__":
    unittest.main()
