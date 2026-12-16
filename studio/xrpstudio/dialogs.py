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

"""The windows of the Help menu: Robot functions, Robot info and About."""

import tkinter as tk
import webbrowser
from pathlib import Path
from tkinter import font, ttk

from . import lang

# The XRPOS project's VERSION: copied beside the package by ./package and the
# Windows build, or at the top of a git checkout.
VERSION_FILES = (Path(__file__).parent / "VERSION", Path(__file__).parents[2] / "VERSION")
REPO_URL = "https://github.com/JeffCurless/XRPOS"


def studio_version() -> str:
    """XRP Studio's version, which is that of the XRPOS project it came with."""
    for f in VERSION_FILES:
        try:
            return f.read_text(encoding="utf-8").strip() or "unknown"
        except OSError:
            continue
    return "unknown"


def robot_functions(root: tk.Tk, name_color: str) -> tk.Toplevel:
    """Every robot function, with its help text."""
    win = tk.Toplevel(root)
    win.title("Robot functions")
    t = tk.Text(win, width=84, height=34, wrap="word", padx=12, pady=10,
                font=font.nametofont("TkDefaultFont"))
    t.tag_configure("name", font=font.nametofont("TkFixedFont"),
                    foreground=name_color, spacing1=6)
    t.tag_configure("text", lmargin1=24, lmargin2=24)
    for f in lang.FUNCS.values():
        t.insert("end", lang.signature(f) + "\n", "name")
        t.insert("end", f.help + "\n", "text")
    t.insert("end", 'print("text", number)\n', "name")
    t.insert("end", "Show something in the output. Numbers can go inside text "
                    'too: print(f"{distance():.1f} cm")\n', "text")
    t.configure(state="disabled")
    t.pack(fill="both", expand=True)
    return win


def robot_info(root: tk.Tk, connection: str,
               info: dict[str, object] | None) -> tk.Toplevel:
    """What RobotLink.info() found out; None for XRPOS before 0.4.17."""
    rows: list[tuple[str, str]] = [("Connection", connection)]
    if info is None:
        rows.append(("XRPOS", "older than 0.4.17, which cannot say more"))
    else:
        rows += [(label, str(info[key])) for label, key in (
            ("XRPOS", "xrpos"), ("picoOS", "picoos"), ("Board", "board"), ("Chip", "chip"))]
        battery = info.get("battery")
        if isinstance(battery, float):
            rows.append(("Battery", f"{battery:.1f} V" + (
                "" if info.get("motor_power") else
                "  (power switch off? The motors and servos will not move)")))
    win = tk.Toplevel(root, padx=20, pady=16)
    win.title("Robot info")
    win.transient(root)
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
    return win


def about(root: tk.Tk, icon: tk.PhotoImage, heading_font: font.Font,
          link_font: font.Font) -> tk.Toplevel:
    """Studio's version, and a link to the project."""
    win = tk.Toplevel(root, padx=24, pady=18)
    win.title("About XRP Studio")
    win.transient(root)
    ttk.Label(win, image=icon).pack()
    ttk.Label(win, text=f"XRP Studio {studio_version()}",
              font=heading_font).pack(pady=(6, 8))
    ttk.Label(win, wraplength=380, justify="center", text=(
        "Write programs for the XRP robot in a small part of Python. Try them "
        "on a simulated robot, then send them to the real one by USB or WiFi."
        )).pack()
    link = ttk.Label(win, text=REPO_URL, foreground="#0b57b0", cursor="hand2",
                     font=link_font)
    link.pack(pady=10)
    link.bind("<Button-1>", lambda _event: webbrowser.open(REPO_URL))
    ttk.Label(win, text="Copyright (c) 2026 Jeff Curless").pack()
    ttk.Button(win, text="Close", command=win.destroy).pack(pady=(12, 0))
    return win
