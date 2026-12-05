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

"""The functions a student program can call.

This table is shared by the compiler, the Python VM and the help window.  The
ids and limits are part of the pcode format: the C VM on the robot
(src/vm/xvm.c) must agree, so never renumber them.
"""

import struct
from typing import NamedTuple


class Arg(NamedTuple):
    """One argument, and the range of values that make sense."""
    name: str
    default: float | None       # None: it has to be given
    lo: float
    hi: float
    whole: bool


class Func(NamedTuple):
    id: int
    name: str
    args: list[Arg]
    help: str


def _a(name: str, lo: float, hi: float, default: float | None = None,
       whole: bool = False) -> Arg:
    if abs(lo) < BIG:           # limits are 32-bit too, like every number
        lo, hi = struct.unpack("<2f", struct.pack("<2f", lo, hi))
    return Arg(name, default, lo, hi, whole)


BIG = 3.5e38               # more than any 32-bit float: no limit

_FUNCS = [
    Func(0, "drive", [_a("cm", -1000, 1000), _a("effort", 0.1, 1, 0.5)],
         "Drive straight this many cm (negative = backwards). "
         "Gives True if it got there."),
    Func(1, "turn", [_a("degrees", -3600, 3600), _a("effort", 0.1, 1, 0.5)],
         "Turn using the gyro. Positive = left, negative = right."),
    Func(2, "set_speed", [_a("left", -100, 100), _a("right", -100, 100)],
         "Set each wheel's speed in cm per second, and keep going."),
    Func(3, "set_effort", [_a("left", -1, 1), _a("right", -1, 1)],
         "Set each motor's power from -1 to 1, and keep going."),
    Func(4, "stop", [], "Stop both motors."),
    Func(5, "distance", [],
         "Distance in cm to the nearest thing ahead. 999 = nothing seen."),
    Func(6, "line_left", [], "Left line sensor: near 0 = white, near 1 = black."),
    Func(7, "line_right", [], "Right line sensor: near 0 = white, near 1 = black."),
    Func(8, "yaw", [], "Degrees turned since the start. Left is positive."),
    Func(9, "heading", [], "Like yaw(), but always from 0 to 360."),
    Func(10, "reset_yaw", [], "Make the way the robot faces now 0 degrees."),
    Func(11, "servo", [_a("number", 1, 2, whole=True), _a("degrees", 0, 200)],
         "Move servo 1 or 2. The lever is on servo 2."),
    Func(12, "led", [_a("on", -BIG, BIG)], "Turn the light on (True) or off (False)."),
    Func(13, "button", [], "True while the XRP button is held down."),
    Func(14, "wait_button", [], "Wait until the XRP button is pressed and let go."),
    Func(15, "wait", [_a("seconds", 0, 3600)],
         "Wait. The wheels keep doing what they were doing."),
    Func(16, "time", [], "Seconds since the program started."),
    Func(17, "battery", [], "Battery voltage."),
    Func(32, "abs", [_a("x", -BIG, BIG)], "The number without its minus sign."),
    Func(33, "min", [_a("a", -BIG, BIG), _a("b", -BIG, BIG)], "The smallest number."),
    Func(34, "max", [_a("a", -BIG, BIG), _a("b", -BIG, BIG)], "The largest number."),
    Func(35, "int", [_a("x", -BIG, BIG)], "Drop everything after the decimal point."),
    Func(36, "round", [_a("x", -BIG, BIG)], "The nearest whole number."),
]

FUNCS = {f.name: f for f in _FUNCS}
BY_ID = {f.id: f for f in _FUNCS}

DISTANCE_NONE = 999.0   # what distance() gives when there is no echo


def drive_timeout_ms(cm: float) -> int:
    return 3000 + int(abs(cm) * 200)


def turn_timeout_ms(degrees: float) -> int:
    return 3000 + int(abs(degrees) * 30)


def signature(f: Func) -> str:
    parts = []
    for a in f.args:
        parts.append(a.name if a.default is None else f"{a.name}={a.default:g}")
    return f"{f.name}({', '.join(parts)})"
