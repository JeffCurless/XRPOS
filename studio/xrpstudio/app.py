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

"""The XRP Studio window: an editor, the simulator and the program's output."""

import keyword
import math
import queue
import re
import threading
import time
import tkinter as tk
import webbrowser
from collections.abc import Callable
from functools import partial
from pathlib import Path
from tkinter import filedialog, font, messagebox, ttk

from . import lang, model
from .compiler import CompileError, compile_source
from .link import START_UP, LinkError, RobotLink, TcpLink, open_link, program_name
from .sim import Robot, Simulation
from .vm import VMError
from .world import load_all

EXAMPLES = Path(__file__).parent / "examples"
ICON = Path(__file__).parent / "icon.png"
VERSION_FILE = Path(__file__).parents[2] / "VERSION"    # the XRPOS project's
REPO_URL = "https://github.com/JeffCurless/XRPOS"
FRAME_MS = 25
SPEED_END = 10                  # the speed slider goes from -this to this; 0 is normal
SPEED_SNAP = 0.8                # closer to the middle than this is the middle
SHORT_HOLD_MS, LONG_HOLD_MS = 50, 1000
TOP_SPEED = 5
SHOW_LINE_MS = 150              # at normal speed, show only lines that last this long
MAX_OUTPUT_LINES = 1000
SLIP = 0.3

NEW_PROGRAM = "# My XRP program\n\ndrive(30)\nturn(90)\n"

TOKEN = re.compile(
    r"(?P<comment>#[^\n]*)"
    r"|(?P<string>[fF]?(?:\"[^\"\n]*\"|'[^'\n]*'))"
    r"|(?P<number>\b\d+(?:\.\d*)?\b)"
    r"|(?P<word>\b[A-Za-z_]\w*\b)")
COLORS = {"comment": "#6a737d", "string": "#0a6b3d", "number": "#9a4a00",
          "keyword": "#a0278f", "robot": "#0b57b0"}


def studio_version() -> str:
    """XRP Studio's version, which is that of the XRPOS project it came with."""
    try:
        return VERSION_FILE.read_text(encoding="utf-8").strip() or "unknown"
    except OSError:
        return "unknown"


def hold_ms(speed: float) -> float:
    """How long to hold each line, for a place on the speed slider."""
    if speed >= 0:
        return 0.0
    part = (-speed - 1) / (SPEED_END - 1)
    return float(SHORT_HOLD_MS * (LONG_HOLD_MS / SHORT_HOLD_MS) ** part)


def time_factor(speed: float) -> float:
    """How fast robot time passes, for a place on the speed slider."""
    return float(TOP_SPEED ** (max(0.0, speed) / SPEED_END))


class Editor(ttk.Frame):
    """A text box with line numbers, colours and an error line."""

    def __init__(self, parent, fixed, on_change):
        super().__init__(parent)
        self.on_change = on_change
        self.numbers = tk.Canvas(self, width=44, background="#f0f0f0",
                                 highlightthickness=0)
        self.text = tk.Text(self, wrap="none", undo=True, font=fixed, width=62,
                            background="white", foreground="#1f2328",
                            insertbackground="black", padx=6, pady=4,
                            borderwidth=0, highlightthickness=0)
        self.bar = ttk.Scrollbar(self, command=self.text.yview)
        self.text.configure(yscrollcommand=self._scrolled)
        self.fixed = fixed
        across = ttk.Scrollbar(self, orient="horizontal", command=self.text.xview)
        self.text.configure(xscrollcommand=across.set)
        across.pack(side="bottom", fill="x")
        self.numbers.pack(side="left", fill="y")
        self.bar.pack(side="right", fill="y")
        self.text.pack(side="left", fill="both", expand=True)
        for tag, color in COLORS.items():
            self.text.tag_configure(tag, foreground=color)
        self.text.tag_configure("running", background="#fff3c4")
        self.text.tag_configure("error", background="#ffd7d5")
        self.text.tag_raise("sel")
        self.text.bind("<<Modified>>", self._modified)
        self.text.bind("<Configure>", lambda e: self.draw_numbers())
        self.text.bind("<Tab>", self._tab)
        self.text.bind("<Return>", self._newline)
        self.text.bind("<BackSpace>", self._backspace)

    def get(self):
        return self.text.get("1.0", "end-1c")

    def set(self, source):
        self.text.delete("1.0", "end")
        self.text.insert("1.0", source)
        self.text.edit_reset()
        self.text.mark_set("insert", "1.0")
        self.colour()
        self.after_idle(self.draw_numbers)

    def _scrolled(self, first, last):
        self.bar.set(first, last)
        self.draw_numbers()

    def draw_numbers(self):
        self.numbers.delete("all")
        i = self.text.index("@0,0")
        while True:
            box = self.text.dlineinfo(i)
            if box is None:
                break
            self.numbers.create_text(36, box[1], anchor="ne", font=self.fixed,
                                     fill="#8b949e", text=i.partition(".")[0])
            nxt = self.text.index(f"{i}+1line")
            if nxt == i:
                break
            i = nxt

    def _modified(self, _event):
        if self.text.edit_modified():
            self.text.edit_modified(False)
            self.mark("error", None)
            self.colour()
            self.after_idle(self.draw_numbers)
            self.on_change()

    def colour(self):
        for tag in COLORS:
            self.text.tag_remove(tag, "1.0", "end")
        for n, line in enumerate(self.get().split("\n"), 1):
            for m in TOKEN.finditer(line):
                kind = m.lastgroup or ""
                if kind == "word":
                    w = m.group()
                    if w in lang.FUNCS or w in ("print", "range"):
                        kind = "robot"
                    elif keyword.iskeyword(w):
                        kind = "keyword"
                    else:
                        continue
                self.text.tag_add(kind, f"{n}.{m.start()}", f"{n}.{m.end()}")

    def mark(self, tag, line):
        self.text.tag_remove(tag, "1.0", "end")
        if line:
            self.text.tag_add(tag, f"{line}.0", f"{line + 1}.0")

    def _tab(self, _event):
        col = int(self.text.index("insert").split(".")[1])
        self.text.insert("insert", " " * (4 - col % 4))
        return "break"

    def _newline(self, _event):
        before = self.text.get("insert linestart", "insert")
        indent = before[:len(before) - len(before.lstrip(" "))]
        if before.split("#")[0].rstrip().endswith(":"):
            indent += "    "
        if self.text.tag_ranges("sel"):
            self.text.delete("sel.first", "sel.last")
        self.text.insert("insert", "\n" + indent)
        self.text.see("insert")
        return "break"

    def _backspace(self, _event):
        before = self.text.get("insert linestart", "insert")
        if self.text.tag_ranges("sel") or not before or before.strip(" "):
            return None
        self.text.delete(f"insert-{(len(before) - 1) % 4 + 1}c", "insert")
        return "break"


class View(tk.Canvas):
    """The world and robot from above."""

    def __init__(self, parent):
        super().__init__(parent, width=640, height=480, background="#d8dde3",
                         highlightthickness=0)
        self.robot: Robot | None = None
        self.k = 1.0                    # pixels per cm
        self.ox = self.oy = 0.0         # where the world's corner is
        self.bind("<Configure>", lambda e: self.draw_world())

    def show(self, robot):
        self.robot = robot
        self.draw_world()

    def to_screen(self, x, y):
        return self.ox + x * self.k, self.oy - y * self.k

    def draw_world(self):
        self.delete("all")
        if self.robot is None:
            return
        w = self.robot.world
        cw, ch, pad = self.winfo_width(), self.winfo_height(), 16
        self.k = max(0.1, min((cw - 2 * pad) / w.width, (ch - 2 * pad) / w.height))
        self.ox = (cw - w.width * self.k) / 2
        self.oy = (ch + w.height * self.k) / 2
        self.create_rectangle(*self.to_screen(0, 0), *self.to_screen(w.width, w.height),
                              fill="white", outline="#444c56", width=3)
        for i in range(10, int(w.width), 10):
            self.create_line(*self.to_screen(i, 0), *self.to_screen(i, w.height),
                             fill="#e4e8ec" if i % 50 else "#c3cad1")
        for i in range(10, int(w.height), 10):
            self.create_line(*self.to_screen(0, i), *self.to_screen(w.width, i),
                             fill="#e4e8ec" if i % 50 else "#c3cad1")
        for width, pts in w.lines:
            self.create_line(*[c for p in pts for c in self.to_screen(*p)],
                             fill="black", width=width * self.k,
                             capstyle="round", joinstyle="round")
        for x, y, bw, bh in w.boxes:
            self.create_rectangle(*self.to_screen(x, y), *self.to_screen(x + bw, y + bh),
                                  fill="#b98b5e", outline="#7a5630", width=2)
        for x1, y1, x2, y2 in w.inner_walls:
            self.create_line(*self.to_screen(x1, y1), *self.to_screen(x2, y2),
                             fill="#444c56", width=4)
        self.draw_robot()

    def draw_robot(self):
        self.delete("robot")
        r = self.robot
        if r is None:
            return

        def poly(points, **kw):
            self.create_polygon(
                *[c for p in points for c in self.to_screen(*r.ahead(*p))],
                tags="robot", **kw)

        def dot(forward, side, radius, **kw):
            x, y = self.to_screen(*r.ahead(forward, side))
            s = radius * self.k
            self.create_oval(x - s, y - s, x + s, y + s, tags="robot", **kw)

        if len(r.trail) > 1:
            self.create_line(*[c for p in r.trail for c in self.to_screen(*p)],
                             fill="#5aa0f2", width=2, tags="robot")
        half = model.TRACK_WIDTH_CM / 2
        for side in (half, -half):
            poly([(3, side - 1), (3, side + 1), (-3, side + 1), (-3, side - 1)],
                 fill="#24292f")
        poly([(8, 5), (8, -5), (5, -6.5), (-7, -6.5), (-7, 6.5), (5, 6.5)],
             fill="#c8322b" if r.touching else "#2f6fbd", outline="#1b3d66")
        for side in (2, -2):
            dot(8, side, 1.2, fill="#dfe5ea", outline="#57606a")
        for side in (1, -1):
            dot(model.LINE_AHEAD_CM, side * model.LINE_APART_CM / 2, 0.5,
                fill="#ffd33d", outline="")
        dot(-4, 0, 1.2, fill="#4ade80" if r.led else "#1b3d66", outline="white")
        lever = r.servos[1]
        if lever is not None:
            a = math.radians(lever - 90)
            x0, y0 = self.to_screen(*r.ahead(0, 0))
            x1, y1 = self.to_screen(*r.ahead(7 * math.cos(a), 7 * math.sin(a)))
            self.create_line(x0, y0, x1, y1, fill="#ffd33d", width=3, tags="robot")


class App:
    def __init__(self, root):
        self.root = root
        self.icon = tk.PhotoImage(master=root, file=ICON)
        root.iconphoto(True, self.icon)     # for the windows it opens too
        self.path: Path | None = None
        self.dirty = False
        problems: list[str] = []
        self.worlds = {w.name: w for w in load_all(problems)}
        self.sim = Simulation(next(iter(self.worlds.values())))
        self.last: float | None = None
        self.behind = 0.0
        self.held = 0.0                 # ms more to hold the line the program is on
        self.shown_line: int | None = None
        self.robot: RobotLink | None = None     # while connected
        self.robot_running = False
        self.busy = False               # a worker thread is talking to the robot
        # Work the threads hand back to the window.
        self.todo: queue.Queue[Callable[[], object]] = queue.Queue()
        self.running_source: str | None = None  # what the robot is running, if we sent it

        fixed = font.nametofont("TkFixedFont").copy()
        fixed.configure(size=12)
        self.big = fixed.copy()         # Tk drops a font nobody holds
        self.big.configure(size=20, weight="bold")
        self.heading_font = font.nametofont("TkDefaultFont").copy()
        self.heading_font.configure(size=16, weight="bold")
        self.link_font = font.nametofont("TkDefaultFont").copy()
        self.link_font.configure(underline=True)
        self.small_icon = self.icon.subsample(4)    # for About
        self._menu()
        self._robot_bar()

        # Before the panes, so that they give up space in a short window, not this.
        self.status = ttk.Label(root, anchor="w", padding=(8, 3))
        self.status.pack(side="bottom", fill="x")

        panes = ttk.PanedWindow(root, orient="horizontal")
        panes.pack(fill="both", expand=True)
        self.editor = Editor(panes, fixed, self._edited)
        panes.add(self.editor, weight=1)
        right = ttk.PanedWindow(panes, orient="vertical")
        panes.add(right, weight=2)
        simulator = ttk.Frame(right)
        self._simulator_bar(simulator)
        self.view = View(simulator)
        self.view.pack(fill="both", expand=True)
        right.add(simulator, weight=3)
        box = ttk.Frame(right)
        self.output = tk.Text(box, height=8, font=fixed, state="disabled", wrap="word",
                              background="#1f2328", foreground="#e6edf3",
                              padx=6, pady=4, borderwidth=0, highlightthickness=0)
        self.output.tag_configure("error", foreground="#ff9b93")
        self.output.tag_configure("note", foreground="#9fb3c8")
        bar = ttk.Scrollbar(box, command=self.output.yview)
        self.output.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        self.output.pack(fill="both", expand=True)
        right.add(box, weight=1)

        self.load_text(NEW_PROGRAM, None)
        self.reset()
        for problem in problems:
            self.write(f"This world cannot be used: {problem}", "error")
        self.robot_says("Not connected")
        root.protocol("WM_DELETE_WINDOW", self.quit)
        for key, fn in (("<F5>", self.run), ("<Escape>", self.stop),
                        ("<Control-s>", self.save), ("<Control-o>", self.open),
                        ("<Control-n>", self.new)):
            root.bind(key, self._key(fn))
        # Text has its own Ctrl-O and Ctrl-N; ours must win.
        self.editor.text.bind("<Control-o>", self._key(self.open))
        self.editor.text.bind("<Control-n>", self._key(self.new))
        self.tick()

    # ---- window ---------------------------------------------------------
    @staticmethod
    def _key(fn: Callable[[], object]) -> Callable[[object], str]:
        """Do fn() for a key, and nothing else that the key would do."""
        def pressed(_event: object) -> str:
            fn()
            return "break"
        return pressed

    def _menu(self):
        bar = tk.Menu(self.root)
        f = tk.Menu(bar, tearoff=False)
        f.add_command(label="New", accelerator="Ctrl+N", command=self.new)
        f.add_command(label="Open...", accelerator="Ctrl+O", command=self.open)
        f.add_command(label="Save", accelerator="Ctrl+S", command=self.save)
        f.add_command(label="Save as...", command=self.save_as)
        f.add_separator()
        f.add_command(label="Quit", command=self.quit)
        bar.add_cascade(label="File", menu=f)
        ex = tk.Menu(bar, tearoff=False)
        for p in sorted(EXAMPLES.glob("*.py")):
            label = p.stem.split("_", 1)[1].replace("_", " ").capitalize()
            ex.add_command(label=label, command=partial(self.example, p))
        bar.add_cascade(label="Examples", menu=ex)
        r = self.robot_menu = tk.Menu(bar, tearoff=False)
        r.add_command(label="Send", command=self.send)
        r.add_separator()
        r.add_command(label="Run at power-on", command=lambda: self.send(start_up=True))
        r.add_command(label="Remove start-up", command=self.remove_start_up)
        r.add_separator()
        r.add_command(label="WiFi...", command=self.wifi)
        bar.add_cascade(label="Robot", menu=r)
        h = self.help_menu = tk.Menu(bar, tearoff=False)
        h.add_command(label="Robot functions", command=self.help)
        h.add_command(label="Robot info...", command=self.robot_info)
        h.add_separator()
        h.add_command(label="About XRP Studio", command=self.about)
        bar.add_cascade(label="Help", menu=h)
        self.root.configure(menu=bar)

    def _robot_bar(self):
        t = ttk.Frame(self.root, padding=6)
        t.pack(fill="x")
        self.connect_button = ttk.Button(t, text="Connect", command=self.connect)
        self.robot_run_button = ttk.Button(t, text="Send and run",
                                           command=lambda: self.send(run=True))
        self.robot_stop_button = ttk.Button(t, text="Stop robot",
                                            command=self.stop_robot)
        self.robot_label = ttk.Label(t)
        for w in (ttk.Label(t, text="Real robot"), self.connect_button,
                  self.robot_run_button, self.robot_stop_button, self.robot_label):
            w.pack(side="left", padx=3)

    def _simulator_bar(self, parent):
        """The simulator's controls, which sit above its world."""
        rows = [ttk.Frame(parent, padding=(6, 3)) for _ in range(3)]
        for row in rows:
            row.pack(fill="x")
        t = rows[0]
        self.run_button = ttk.Button(t, text="Run (F5)", command=self.run)
        self.stop_button = ttk.Button(t, text="Stop (Esc)", command=self.stop)
        for b in (self.run_button, self.stop_button,
                  ttk.Button(t, text="Reset", command=self.reset)):
            b.pack(side="left", padx=3)

        t = rows[1]
        self.speed = tk.DoubleVar(value=0)
        self.speed_scale = ttk.Scale(t, from_=-SPEED_END, to=SPEED_END, length=220,
                                     variable=self.speed, command=self._speed_moved)
        self.speed_scale.bind("<Double-Button-1>", self._speed_normal)
        for w in (ttk.Label(t, text="Speed"), ttk.Label(t, text="Slow"),
                  self.speed_scale, ttk.Label(t, text="Fast")):
            w.pack(side="left", padx=3)

        t = rows[2]
        self.world = tk.StringVar(value=next(iter(self.worlds)))
        self.slip = tk.BooleanVar(value=False)
        worlds = ttk.Combobox(t, textvariable=self.world, state="readonly", width=12,
                              values=list(self.worlds))
        worlds.bind("<<ComboboxSelected>>", lambda e: self.reset())
        self.xrp_button = ttk.Button(t, text="XRP button")
        self.xrp_button.bind("<ButtonPress-1>", lambda e: self._press(True))
        self.xrp_button.bind("<ButtonRelease-1>", lambda e: self._press(False))
        controls: tuple[ttk.Widget, ...] = (
            ttk.Label(t, text="World"), worlds,
            ttk.Checkbutton(t, text="Slippery floor", variable=self.slip,
                            command=self._set_slip),
            self.xrp_button)
        for c in controls:
            c.pack(side="left", padx=3)

    def _speed_moved(self, _value):
        if abs(self.speed.get()) < SPEED_SNAP:
            self.speed.set(0)

    def _speed_normal(self, event):
        if "slider" not in self.speed_scale.identify(event.x, event.y):
            return None                 # two quick clicks beside it: move twice
        self.speed.set(0)
        return "break"

    def _edited(self):
        if not self.dirty:
            self.dirty = True
            self.title()

    def title(self):
        name = self.path.name if self.path else "Untitled"
        self.root.title(f"{'*' if self.dirty else ''}{name} - XRP Studio")

    def write(self, text, tag=None):
        o = self.output
        at_end = o.yview()[1] > 0.99
        o.configure(state="normal")
        o.insert("end", text + "\n", tag or ())
        extra = int(o.index("end-1c").partition(".")[0]) - MAX_OUTPUT_LINES
        if extra > 0:
            o.delete("1.0", f"{extra + 1}.0")
        o.configure(state="disabled")
        if at_end or tag == "error":
            o.see("end")

    def clear_output(self):
        self.output.configure(state="normal")
        self.output.delete("1.0", "end")
        self.output.configure(state="disabled")

    # ---- files ----------------------------------------------------------
    def load_text(self, source, path):
        self.editor.set(source)
        self.root.update_idletasks()    # let the change event arrive first
        self.editor.text.edit_modified(False)
        self.path = path
        self.dirty = False
        self.title()

    def may_discard(self):
        """Offer to save. False means the user changed their mind."""
        if not self.dirty:
            return True
        answer = messagebox.askyesnocancel(
            "XRP Studio", "Save the changes to your program first?")
        if answer is None:
            return False
        return self.save() if answer else True

    def new(self):
        if self.may_discard():
            self.stop()
            self.load_text(NEW_PROGRAM, None)

    def example(self, path):
        if self.may_discard():
            self.stop()
            self.load_text(path.read_text(encoding="utf-8"), None)
            want = {"2_avoid": "Obstacles", "3_line_follow": "Line course",
                    "5_maze": "Maze"}.get(path.stem, "Open floor")
            self.world.set(want)
            self.reset()

    def open(self):
        if not self.may_discard():
            return
        name = filedialog.askopenfilename(
            filetypes=[("Python programs", "*.py"), ("All files", "*")])
        if not name:
            return
        try:
            source = Path(name).read_text(encoding="utf-8-sig")     # Windows may add a mark
        except (OSError, UnicodeDecodeError) as e:
            messagebox.showerror("XRP Studio", f"Cannot open {name}:\n{e}")
            return
        self.stop()
        self.load_text(source, Path(name))

    def save(self):
        return self._save_to(self.path) if self.path else self.save_as()

    def save_as(self):
        name = filedialog.asksaveasfilename(
            defaultextension=".py", filetypes=[("Python programs", "*.py")])
        return self._save_to(Path(name)) if name else False

    def _save_to(self, path):
        try:
            path.write_text(self.editor.get().rstrip("\n") + "\n", encoding="utf-8")
        except OSError as e:
            messagebox.showerror("XRP Studio", f"Cannot save {path}:\n{e}")
            return False
        self.path, self.dirty = path, False
        self.title()
        return True

    def quit(self):
        if self.may_discard():
            if self.robot:
                self.robot.close()
            self.root.destroy()

    # ---- running --------------------------------------------------------
    def run(self):
        self.reset()
        self.clear_output()
        try:
            prog = compile_source(self.editor.get())
        except CompileError as e:
            self.show_error(e)
            return
        self.sim.start(prog)
        self.last = time.monotonic()
        self.behind = 0.0

    def stop(self):
        self.held = 0.0
        if self.sim.running:
            self.sim.stop()
            self.write("Stopped.", "note")

    def reset(self):
        self.held = 0.0
        self.sim.stop()
        self.sim = Simulation(self.worlds[self.world.get()],
                              SLIP if self.slip.get() else 0.0, self.write)
        self.editor.mark("running", None)
        self.editor.mark("error", None)
        self.view.show(self.sim.robot)

    def _press(self, down):
        self.sim.robot.button = down

    def _set_slip(self):
        self.sim.robot.slip = SLIP if self.slip.get() else 0.0

    def show_error(self, e):
        self.write(f"Line {e.line}: {e.message}", "error")
        self.editor.mark("running", None)
        self.editor.mark("error", e.line)
        self.editor.text.see(f"{e.line}.0")

    def tick(self):
        """Called many times a second: catch the simulation up with the clock."""
        try:
            self._tick()
            self._robot_tick()
        finally:
            self.root.after(FRAME_MS, self.tick)

    def _tick(self):
        now = time.monotonic()
        passed = min(0.1, now - (self.last or now))     # do not race after a pause
        self.last = now
        was_running = self.sim.running
        speed = self.speed.get()
        self.behind += passed * 1000 * time_factor(speed)
        try:
            self._advance(hold_ms(speed))
        except VMError as e:
            self.show_error(e)
            was_running = False
        if was_running and not self.sim.running:
            self.write("Finished.", "note")
        self._show_line(speed)
        self.view.draw_robot()
        self._show_status()
        busy = self.sim.running
        self.stop_button.state(["!disabled" if busy else "disabled"])

    def _advance(self, hold):
        """Use up the time we are behind, holding each new line for this many ms."""
        self.held = min(self.held, hold)    # the slider may have moved
        while True:
            # The robot's time stands still while a line is held.
            used = min(self.held, self.behind)
            self.held -= used
            self.behind -= used
            ms = int(self.behind)
            if self.held > 0 or ms == 0:
                break
            # Count it first: the program may fail.
            self.behind -= ms
            passed = self.sim.advance(ms, by_line=hold > 0)
            if passed == ms:
                break
            self.behind += ms - passed
            self.held = hold

    def _show_line(self, speed):
        """Highlight the program's line, unless it would only flicker."""
        line = self.sim.line
        if speed > 0 or (speed == 0 and self.sim.line_ms < SHOW_LINE_MS):
            line = None
        self.editor.mark("running", line)
        if line and line != self.shown_line and speed < 0:
            self.editor.text.see(f"{line}.0")
        self.shown_line = line

    def _show_status(self):
        r = self.sim.robot
        state = "Ready"
        if self.sim.running:
            state = "Waiting for the XRP button" if r.waiting_for_button else "Running"
        d = r.range_cm()
        self.status.configure(text=(
            f"{state}    time {self.sim.program_ms / 1000:.1f} s    "
            f"distance {d:.0f} cm    "
            f"line {r.line(1):.2f} {r.line(-1):.2f}    yaw {r.yaw:.0f}\u00b0    "
            f"speed {self._cm_s(r.left):.0f} {self._cm_s(r.right):.0f} cm/s"
            + ("    touching a wall" if r.touching else "")))

    @staticmethod
    def _cm_s(wheel):
        return wheel.rpm / 60 * model.WHEEL_CIRC_CM

    # ---- the real robot -------------------------------------------------
    # Talking to the robot takes time, so it happens on worker threads.  They
    # never touch the window: they put functions in self.todo, and
    # _robot_tick() calls those on the window's own thread.

    def robot_says(self, text):
        self.robot_label.configure(text=text)
        on = self.robot is not None
        self.connect_button.configure(text="Disconnect" if on else "Connect")
        self.connect_button.state(["disabled" if self.busy else "!disabled"])
        ready = on and not self.busy
        self.robot_run_button.state(["!disabled" if ready else "disabled"])
        for label in ("Send", "Run at power-on", "Remove start-up"):
            self.robot_menu.entryconfigure(label, state="normal" if ready else "disabled")
        self.help_menu.entryconfigure("Robot info...",
                                      state="normal" if ready else "disabled")
        # Over WiFi, changing the WiFi would cut the connection.
        usb = self.robot is not None and not isinstance(self.robot.link, TcpLink)
        self.robot_menu.entryconfigure(
            "WiFi...", state="normal" if usb and not self.busy else "disabled")
        self.robot_stop_button.state(["!disabled" if on else "disabled"])

    def in_background(self, text, work, then):
        """Show text, run work() on a thread, then then(result) in the window."""
        self.busy = True
        self.robot_says(text)           # this also turns the buttons off

        def finish(result, error):
            self.busy = False
            if error is not None:
                self.robot_says("Problem: see the output" if self.robot
                                else "Not connected")
                self.write(f"Robot: {error}", "error")
            else:
                then(result)

        def body():
            result: object = None
            error: object = None
            try:
                result = work()
            except LinkError as e:
                error = e
            # Never leave the buttons stuck.
            except Exception as e:          # pylint: disable=broad-exception-caught
                error = f"unexpected problem: {e!r}"
            self.todo.put(lambda: finish(result, error))

        threading.Thread(target=body, daemon=True).start()

    def connect(self):
        if self.robot is not None:
            self.robot.close()
            self.robot = None
            self.robot_says("Not connected")
            return

        def work():
            robot = RobotLink(open_link())
            try:
                if isinstance(robot.link, TcpLink):
                    robot.link.name = f"{robot.wifi()[1]} by WiFi"
                return robot, robot.status()
            except Exception:
                robot.close()
                raise

        def connected(result):
            robot, status = result
            self.robot = robot
            self.robot_says(f"Connected ({robot.link.name})")
            self.robot_running = status.startswith("running")
            # A start-up program may have run with nobody watching.
            state, _, what = status.partition(" ")
            name, _, last = what.partition(": ")
            if state == "running":
                self.write(f"Robot: {name} is running.", "note")
            elif name == START_UP and robot.events.empty():
                # (Otherwise its output was waiting for us, and says it all.)
                error = re.fullmatch(r"error (\d+) (.*)", last)
                if error:
                    last = f"line {error[1]}: {error[2]}"
                self.write(f"Robot: last result of {name}: {last}",
                           "error" if error or "did not" in last else "note")

        self.in_background("Connecting...", work, connected)

    def send(self, run=False, start_up=False):
        robot, source = self.robot, self.editor.get()
        if robot is None:
            return
        self.editor.mark("error", None)
        try:
            data = compile_source(source).to_bytes()
        except CompileError as e:
            self.show_error(e)
            return
        name = START_UP if start_up else program_name(self.path.stem if self.path else "")
        if name == START_UP and not messagebox.askokcancel(
                "Run at power-on",
                "This program will run by itself every time the robot is switched on "
                "or restarted, without pressing its button.\n\n"
                "Its light blinks for 3 seconds first. Press the robot's button while "
                "it blinks to cancel. Do not switch it on near the edge of a table.",
                icon="warning", parent=self.root):
            return

        def progress(fraction):
            self.todo.put(lambda: self.robot_label.configure(
                text=f"Sending {name}: {fraction * 100:.0f}%"))

        def work():
            if run or start_up:
                robot.make_idle()
            robot.send(name, data, progress)
            if run:
                robot.run(name)

        def sent(_):
            self.write(f"Robot: stored {name} ({len(data)} bytes)", "note")
            if name == START_UP:
                self.write("Robot: it will run each time the robot is switched on. "
                           "Remove start-up in the Robot menu undoes this.", "note")
            if run:
                self.running_source = source
            else:
                self.robot_says(f"{name} is on the robot")

        if not run:
            self.in_background(f"Sending {name}", work, sent)
            return
        # On USB power alone the program would run, but nothing would move.
        status = self.robot_label.cget("text")

        def checked(info):
            if info and info.get("motor_power") is False:
                self.robot_says(status)
                if not messagebox.askokcancel(
                        "Robot power is off",
                        f"The robot's battery reads {info['battery']:.1f} V. Is its "
                        "power switch off?\n\n"
                        "The program can run, but the motors and servos will not "
                        "move. Switch the robot on and press Send and run again, "
                        "or press OK to run it anyway.",
                        icon="warning", default="cancel", parent=self.root):
                    return
            self.in_background(f"Sending {name}", work, sent)

        self.in_background("Checking the robot's power", robot.info, checked)

    def remove_start_up(self):
        robot = self.robot
        if robot is None:
            return

        def work():
            if all(name != START_UP for name, _ in robot.list()):
                return False
            robot.make_idle()
            robot.remove(START_UP)
            return True

        def removed(was_there):
            self.robot_says("No start-up program")
            self.write("Robot: start-up program removed." if was_there else
                       "Robot: there is no start-up program.", "note")

        self.in_background("Removing the start-up program", work, removed)

    def wifi(self):
        """Turn the robot's own network on, and show how to join it."""
        robot = self.robot
        if robot is None:
            return
        self.in_background("Turning WiFi on", lambda: robot.wifi("on"), self.show_wifi)

    def show_wifi(self, result):
        _, name, password, _ = result
        robot = self.robot
        if robot is None:
            return
        self.robot_says("WiFi is on")
        win = tk.Toplevel(self.root, padx=20, pady=16)
        win.title("The robot's WiFi")
        win.transient(self.root)
        for row, (label, value) in enumerate((("Network", name), ("Password", password))):
            ttk.Label(win, text=label).grid(row=row, column=0, sticky="w", padx=(0, 12))
            e = tk.Entry(win, font=self.big, width=12, relief="flat")
            e.insert(0, value)
            e.configure(state="readonly")   # can still be selected and copied
            e.grid(row=row, column=1, sticky="w", pady=4)
        ttk.Label(win, wraplength=430, justify="left", text=(
            "Write these on the robot. The network is now there whenever the robot "
            "is on.\n\nTo use it: unplug the cable, join this network in your "
            "computer's WiFi menu, then press Connect. There is no internet on it. "
            "If your computer goes back to another network, turn off automatic "
            "connection for that one.")).grid(row=2, column=0, columnspan=2, pady=12)

        def change(text, what, then):
            if self.robot is not robot or self.busy:
                return
            win.destroy()
            self.in_background(text, lambda: robot.wifi(what), then)

        def off(_):
            self.robot_says("WiFi is off")
            self.write("Robot: WiFi is off, and stays off at power-on.", "note")

        bar = ttk.Frame(win)
        bar.grid(row=3, column=0, columnspan=2, sticky="e")
        for text, command in (
                ("New password", lambda: change(
                    "Changing the password", "newpass", self.show_wifi)),
                ("Turn WiFi off", lambda: change("Turning WiFi off", "off", off)),
                ("Close", win.destroy)):
            ttk.Button(bar, text=text, command=command).pack(side="left", padx=3)

    def stop_robot(self):
        robot = self.robot
        if robot is None:
            return

        def body():
            try:
                robot.stop()
            except LinkError as e:
                text = f"Robot: could not stop it ({e}). Press its button!"
                self.todo.put(lambda: self.write(text, "error"))

        threading.Thread(target=body, daemon=True).start()

    def _robot_tick(self):
        while not self.todo.empty():
            self.todo.get_nowait()()
        for _ in range(200):                # leave time to draw
            if self.robot is None or self.robot.events.empty() or self.busy:
                break
            self._robot_event(*self.robot.events.get_nowait())

    def _robot_event(self, kind, text):
        if kind in ("start", "done", "stopped", "error"):
            self.robot_running = kind == "start"
        if kind == "output":
            self.write(text)
        elif kind == "button":
            self.robot_says("Put the robot down and press its button")
            self.write("Robot: press the XRP button to start. Keep still for a "
                       "second while the gyro gets ready.", "note")
        elif kind == "countdown":
            self.robot_says("Start-up program: starting soon")
            self.write("Robot: the start-up program is about to run.", "note")
        elif kind == "start":
            self.robot_says("Running. Press the robot's button to stop")
        elif kind in ("done", "stopped"):
            self.robot_says("Finished" if kind == "done" else "Stopped")
            self.write(f"Robot: {'finished' if kind == 'done' else 'stopped'}.", "note")
        elif kind == "error":
            line, _, message = text.partition(" ")
            self.robot_says("The program had a problem")
            self.write(f"Robot: line {line}: {message}", "error")
            if self.running_source == self.editor.get() and line.isdigit():
                self.editor.mark("error", int(line))
                self.editor.text.see(f"{line}.0")
        elif kind == "lost" and self.robot is not None:
            self.robot.close()
            self.robot = None
            self.robot_says("Not connected")
            self.write(f"Robot: {text}.", "error")
            if self.robot_running:
                self.robot_running = False
                self.write("Robot: its program may still be running. Press the "
                           "robot's button to stop it.", "error")

    # ---- help -----------------------------------------------------------
    def help(self):
        win = tk.Toplevel(self.root)
        win.title("Robot functions")
        t = tk.Text(win, width=84, height=34, wrap="word", padx=12, pady=10,
                    font=font.nametofont("TkDefaultFont"))
        t.tag_configure("name", font=font.nametofont("TkFixedFont"),
                        foreground=COLORS["robot"], spacing1=6)
        t.tag_configure("text", lmargin1=24, lmargin2=24)
        for f in lang.FUNCS.values():
            t.insert("end", lang.signature(f) + "\n", "name")
            t.insert("end", f.help + "\n", "text")
        t.insert("end", 'print("text", number)\n', "name")
        t.insert("end", "Show something in the output. Numbers can go inside text "
                        'too: print(f"{distance():.1f} cm")\n', "text")
        t.configure(state="disabled")
        t.pack(fill="both", expand=True)

    def robot_info(self):
        """Ask the connected robot what it runs, and show it."""
        robot = self.robot
        if robot is None:
            return
        status = self.robot_label.cget("text")

        def show(info):
            self.robot_says(status)
            rows = [("Connection", robot.link.name)]
            if info is None:
                rows.append(("XRPOS", "older than 0.4.17, which cannot say more"))
            else:
                rows += [("XRPOS", info["xrpos"]), ("picoOS", info["picoos"]),
                         ("Board", info["board"]), ("Chip", info["chip"])]
                if "battery" in info:
                    rows.append(("Battery", f"{info['battery']:.1f} V" + (
                        "" if info["motor_power"] else
                        "  (power switch off? The motors and servos will not move)")))
            win = tk.Toplevel(self.root, padx=20, pady=16)
            win.title("Robot info")
            win.transient(self.root)
            for row, (label, value) in enumerate(rows):
                ttk.Label(win, text=label).grid(row=row, column=0, sticky="w",
                                                padx=(0, 12), pady=2)
                ttk.Label(win, text=value).grid(row=row, column=1, sticky="w", pady=2)
            if info is None or info["xrpos"] != studio_version():
                ttk.Label(win, wraplength=380, justify="left", text=(
                    f"This XRP Studio came with XRPOS {studio_version()}.")).grid(
                        row=len(rows), column=0, columnspan=2, sticky="w", pady=(10, 0))
            ttk.Button(win, text="Close", command=win.destroy).grid(
                row=len(rows) + 1, column=1, sticky="e", pady=(12, 0))

        self.in_background("Asking the robot", robot.info, show)

    def about(self):
        win = tk.Toplevel(self.root, padx=24, pady=18)
        win.title("About XRP Studio")
        win.transient(self.root)
        ttk.Label(win, image=self.small_icon).pack()
        ttk.Label(win, text=f"XRP Studio {studio_version()}",
                  font=self.heading_font).pack(pady=(6, 8))
        ttk.Label(win, wraplength=380, justify="center", text=(
            "Write programs for the XRP robot in a small part of Python. Try them "
            "on a simulated robot, then send them to the real one by USB or WiFi."
            )).pack()
        link = ttk.Label(win, text=REPO_URL, foreground="#0b57b0", cursor="hand2",
                         font=self.link_font)
        link.pack(pady=10)
        link.bind("<Button-1>", lambda _event: webbrowser.open(REPO_URL))
        ttk.Label(win, text="Copyright (c) 2026 Jeff Curless").pack()
        ttk.Button(win, text="Close", command=win.destroy).pack(pady=(12, 0))


def main():
    root = tk.Tk()
    root.geometry("1280x760")
    App(root)
    root.mainloop()
