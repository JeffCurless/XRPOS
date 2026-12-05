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

"""The simulator's constants must equal the firmware's."""

import re
import unittest
from pathlib import Path

from xrpstudio import model

XRP = Path(__file__).resolve().parents[2] / "src" / "xrp"

SAME = {
    "xrp_board.h": {"XRP_WHEEL_DIAMETER_CM": "WHEEL_DIAMETER_CM",
                    "XRP_TRACK_WIDTH_CM": "TRACK_WIDTH_CM"},
    "servo.h": {"XRP_SERVO_MAX_DEG": "SERVO_MAX_DEG"},
    "encoded_motor.c": {"DEF_KS": "KS", "DEF_KV": "KV", "DEF_KP": "SPEED_KP",
                        "DEF_KI": "SPEED_KI", "DEF_KD": "SPEED_KD",
                        "DEF_MAX_I": "SPEED_MAX_I", "SPEED_ALPHA": "SPEED_ALPHA"},
    "drivetrain.c": {n: n for n in (
        "STRAIGHT_KP", "STRAIGHT_KI", "STRAIGHT_KD", "STRAIGHT_MAX_I",
        "STRAIGHT_TOL_CM", "STRAIGHT_MIN_OUT", "HEADING_KP", "TURN_KP", "TURN_KI",
        "TURN_KD", "TURN_TOL_DEG", "TURN_MIN_OUT")},
    "control.h": {"XRP_CONTROL_PERIOD_MS": "CONTROL_MS"},
    "rangefinder.h": {"XRP_RANGE_MIN_INTERVAL_MS": "RANGE_MIN_INTERVAL_MS"},
}


@unittest.skipUnless(XRP.is_dir(), "the firmware source is not here")
class SameAsFirmware(unittest.TestCase):
    def test_constants(self):
        for name, pairs in SAME.items():
            text = (XRP / name).read_text()
            for c_name, py_name in pairs.items():
                m = re.search(rf"#define\s+{c_name}\s+([-\d.]+)", text)
                if m is None:
                    self.fail(f"{c_name} is not in {name}")
                self.assertEqual(float(m[1]), getattr(model, py_name), c_name)


if __name__ == "__main__":
    unittest.main()
