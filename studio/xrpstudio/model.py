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

"""The robot's numbers, used by the simulator.

The first group is copied from the firmware; tests/test_model.py fails if the
two ever differ.  The second group is not known exactly: those are estimates
that only affect how the simulation looks.
"""

import math

# --- From src/xrp/xrp_board.h --------------------------------------------------
WHEEL_DIAMETER_CM = 6.0
TRACK_WIDTH_CM = 15.5
SERVO_MAX_DEG = 200.0

# --- From src/xrp/encoded_motor.c (measured on the robot at 6.1 V) -------------
KS = 0.05                   # effort needed to start turning
KV = 0.0037                 # effort per wheel RPM
SPEED_KP, SPEED_KI, SPEED_KD = 0.003, 0.01, 0.0
SPEED_MAX_I = 30.0
SPEED_ALPHA = 0.3

# --- From src/xrp/drivetrain.c -------------------------------------------------
STRAIGHT_KP, STRAIGHT_KI, STRAIGHT_KD = 0.10, 0.04, 0.04
STRAIGHT_MAX_I = 10.0
STRAIGHT_TOL_CM = 0.25
STRAIGHT_MIN_OUT = 0.12
HEADING_KP = 0.075
TURN_KP, TURN_KI, TURN_KD = 0.015, 0.0, 0.0015
TURN_TOL_DEG = 1.5
TURN_MIN_OUT = 0.30

# --- From src/xrp/control.h and src/xrp/rangefinder.h --------------------------
CONTROL_MS = 10
RANGE_MIN_INTERVAL_MS = 60

# --- Measured on the robot, 2026-12-02 --------------------------------------
PROGRAM_TICK_MS = 2         # 200 instructions, or one print()

# --- Estimates --------------------------------------------------------------
# The two marked "fitted" make 90 degree turns take as long as they did on the
# robot in xrptest turncal: 0.89 s at effort 0.5 and 1.35 s at 0.3.
MOTOR_TAU_S = 0.10          # how quickly a wheel changes speed (fitted, see below)
SPIN_DRAG = 0.13            # extra effort lost when spinning on the spot (fitted)
BODY_RADIUS_CM = 10.0       # the robot is a circle when it touches a wall
RANGE_AHEAD_CM = 8.0        # rangefinder, ahead of the middle of the wheels
RANGE_MAX_CM = 400.0
RANGE_CONE_DEG = 7.5        # half the width of the beam
LINE_AHEAD_CM = 6.0         # line sensors, ahead of the middle of the wheels
LINE_APART_CM = 2.0         # distance between the two line sensors
LINE_SPOT_CM = 0.4          # radius of the spot each one sees
LINE_WHITE, LINE_BLACK = 0.1, 0.9
BATTERY_V = 6.0

WHEEL_CIRC_CM = math.pi * WHEEL_DIAMETER_CM


class PID:
    """Same calculation as src/xrp/pid.c."""

    def __init__(self, kp: float, ki: float, kd: float, max_output: float = 1.0,
                 min_output: float = 0.0, max_integral: float = 1.0e9,
                 tolerance: float = 0.0, tolerance_count: int = 1) -> None:
        self.kp, self.ki, self.kd = kp, ki, kd
        self.max_output, self.min_output = max_output, min_output
        self.max_integral = max_integral
        self.tolerance, self.tolerance_count = tolerance, tolerance_count
        self.integral = 0.0
        self.prev: float | None = None
        self.in_tol = 0

    def update(self, error: float, dt: float) -> float:
        self.integral = max(-self.max_integral,
                            min(self.max_integral, self.integral + error * dt))
        deriv = 0.0 if self.prev is None else (error - self.prev) / dt
        self.prev = error
        out = self.kp * error + self.ki * self.integral + self.kd * deriv
        out = max(-self.max_output, min(self.max_output, out))
        if abs(error) <= self.tolerance:
            self.in_tol += 1
        else:
            self.in_tol = 0
            # Only towards the target, so that gentle braking stays gentle.
            if error > 0 and 0 < out < self.min_output:
                out = self.min_output
            elif error < 0 and -self.min_output < out < 0:
                out = -self.min_output
        return out

    @property
    def done(self) -> bool:
        return self.in_tol >= self.tolerance_count
