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

"""The simulated robot: the host a VM talks to in place of the real one.

The moves are the same control loops as xrp/drivetrain.c, run every 10 ms
against a simple model of the motors.  Nothing here uses the real clock: call
Simulation.advance(ms) and that much robot time passes.
"""

import math
import random

from . import lang, model
from .model import PID
from .vm import VM

STEP_MS = 1
TRAIL_MAX = 3000


class Wheel:
    def __init__(self):
        self.effort = 0.0
        self.rpm = 0.0              # true speed
        self.measured = 0.0         # what the firmware works out, filtered
        self.cm = 0.0               # encoder distance
        self.target = None          # RPM when set_speed is in charge
        self.pid = None
        self._prev_cm = 0.0

    def set_effort(self, e):
        self.target = None
        self.effort = max(-1.0, min(1.0, e))

    def set_speed(self, cm_s):
        rpm = cm_s / model.WHEEL_CIRC_CM * 60.0
        if rpm == 0:
            self.set_effort(0.0)
            return
        if self.target is None:
            self.pid = PID(model.SPEED_KP, model.SPEED_KI, model.SPEED_KD,
                           max_integral=model.SPEED_MAX_I)
        self.target = rpm

    def control(self, dt):
        inst = (self.cm - self._prev_cm) / model.WHEEL_CIRC_CM / dt * 60.0
        self._prev_cm = self.cm
        self.measured += model.SPEED_ALPHA * (inst - self.measured)
        if self.target is not None:
            ff = model.KV * self.target + math.copysign(model.KS, self.target)
            fb = self.pid.update(self.target - self.measured, dt)
            self.effort = max(-1.0, min(1.0, ff + fb))

    def move(self, dt, drag):
        """Advance the motor; return the distance rolled in cm."""
        free = max(0.0, abs(self.effort) - model.KS - drag) / model.KV
        goal = math.copysign(free, self.effort)
        self.rpm += (goal - self.rpm) * min(1.0, dt / model.MOTOR_TAU_S)
        d = self.rpm / 60.0 * model.WHEEL_CIRC_CM * dt
        self.cm += d
        return d


class Robot:
    """The simulated XRP. All angles are degrees, left is positive."""

    tick_ms = model.PROGRAM_TICK_MS

    def __init__(self, world, slip=0.0, output=None):
        self.world = world
        self.slip = slip            # 0 = perfect grip, 0.5 = very slippery
        self.output = output or (lambda text: None)
        self.reset()

    def reset(self):
        self.x, self.y, self.angle = self.world.start
        self.left, self.right = Wheel(), Wheel()
        self.ms = 0
        self.yaw = 0.0
        self.led = False
        self.servos = [None, None]
        self.button = False
        self.waiting_for_button = False
        self.touching = False
        self.trail = [(self.x, self.y)]
        self._range = (-1000, lang.DISTANCE_NONE)
        self._rng = random.Random(1)        # the same every run
        self._grip = 1.0

    # ---- physics --------------------------------------------------------
    def step(self):
        if self.ms % model.CONTROL_MS == 0:
            self.left.control(model.CONTROL_MS / 1000)
            self.right.control(model.CONTROL_MS / 1000)
        if self.ms % 250 == 0:
            self._grip = 1.0 - self.slip * self._rng.uniform(0.5, 1.5)
        dt = STEP_MS / 1000
        # Tyres scrub sideways when the wheels disagree: most in a spin.
        el, er = self.left.effort, self.right.effort
        total = abs(el) + abs(er)
        drag = model.SPIN_DRAG * abs(er - el) / total if total else 0.0
        dl, dr = self.left.move(dt, drag), self.right.move(dt, drag)
        turned = (dr - dl) / model.TRACK_WIDTH_CM * self._grip
        ahead = (dl + dr) / 2
        mid = math.radians(self.angle) + turned / 2
        x = self.x + ahead * math.cos(mid)
        y = self.y + ahead * math.sin(mid)
        self.x, self.y, self.touching = self.world.push_out(
            x, y, model.BODY_RADIUS_CM)
        self.angle += math.degrees(turned)
        self.yaw += math.degrees(turned)
        self.ms += STEP_MS
        if self.ms % 50 == 0:
            px, py = self.trail[-1]
            if math.hypot(self.x - px, self.y - py) > 0.5:
                self.trail.append((self.x, self.y))
                del self.trail[:-TRAIL_MAX]

    def stop(self):
        self.left.set_effort(0.0)
        self.right.set_effort(0.0)

    # ---- sensors --------------------------------------------------------
    def ahead(self, forward, side=0.0):
        """A point on the robot: cm ahead of the wheels, and cm to the left."""
        a = math.radians(self.angle)
        return (self.x + forward * math.cos(a) - side * math.sin(a),
                self.y + forward * math.sin(a) + side * math.cos(a))

    def line(self, side):
        d = self.world.darkness(*self.ahead(model.LINE_AHEAD_CM,
                                            side * model.LINE_APART_CM / 2))
        return model.LINE_WHITE + d * (model.LINE_BLACK - model.LINE_WHITE)

    def range_cm(self):
        x, y = self.ahead(model.RANGE_AHEAD_CM)
        a = math.radians(self.angle)
        cone = math.radians(model.RANGE_CONE_DEG)
        d = min(self.world.ray(x, y, a + k * cone / 2) for k in range(-2, 3))
        return lang.DISTANCE_NONE if d > model.RANGE_MAX_CM else max(2.0, d)

    # ---- what the VM calls ----------------------------------------------
    def print(self, text):
        self.output(text)

    def call(self, fid, args):
        return getattr(self, "f_" + lang.BY_ID[fid].name)(*args)

    def f_drive(self, cm, effort):
        l0, r0 = self.left.cm, self.right.cm
        pid = PID(model.STRAIGHT_KP, model.STRAIGHT_KI, model.STRAIGHT_KD,
                  max_output=effort, min_output=model.STRAIGHT_MIN_OUT,
                  max_integral=model.STRAIGHT_MAX_I,
                  tolerance=model.STRAIGHT_TOL_CM, tolerance_count=3)
        end = self.ms + lang.drive_timeout_ms(cm)
        while not pid.done and self.ms <= end:
            yield model.CONTROL_MS
            dl, dr = self.left.cm - l0, self.right.cm - r0
            out = pid.update(cm - (dl + dr) / 2, model.CONTROL_MS / 1000)
            corr = model.HEADING_KP * (dl - dr)
            self.left.set_effort(out - corr)
            self.right.set_effort(out + corr)
        self.stop()
        return float(pid.done)

    def f_turn(self, degrees, effort):
        yaw0 = self.yaw
        pid = PID(model.TURN_KP, model.TURN_KI, model.TURN_KD,
                  max_output=effort, min_output=model.TURN_MIN_OUT,
                  tolerance=model.TURN_TOL_DEG, tolerance_count=3)
        end = self.ms + lang.turn_timeout_ms(degrees)
        while not pid.done and self.ms <= end:
            yield model.CONTROL_MS
            out = pid.update(degrees - (self.yaw - yaw0), model.CONTROL_MS / 1000)
            self.left.set_effort(-out)
            self.right.set_effort(out)
        self.stop()
        return float(pid.done)

    def f_set_speed(self, left, right):
        self.left.set_speed(left)
        self.right.set_speed(right)
        return 0.0
        yield

    def f_set_effort(self, left, right):
        self.left.set_effort(left)
        self.right.set_effort(right)
        return 0.0
        yield

    def f_stop(self):
        self.stop()
        return 0.0
        yield

    def f_distance(self):
        at, cm = self._range
        if self.ms - at >= model.RANGE_MIN_INTERVAL_MS:
            cm = self.range_cm()
            yield 32 if cm == lang.DISTANCE_NONE else 1 + int(cm * 0.058)
            self._range = (self.ms, cm)
        return cm

    def f_line_left(self):
        return self.line(+1)
        yield

    def f_line_right(self):
        return self.line(-1)
        yield

    def f_yaw(self):
        return self.yaw
        yield

    def f_heading(self):
        return self.yaw % 360.0
        yield

    def f_reset_yaw(self):
        self.yaw = 0.0
        return 0.0
        yield

    def f_servo(self, number, degrees):
        self.servos[int(number) - 1] = degrees
        return 0.0
        yield

    def f_led(self, on):
        self.led = on != 0
        return 0.0
        yield

    def f_button(self):
        return float(self.button)
        yield

    def f_wait_button(self):
        self.waiting_for_button = True
        try:
            while not self.button:
                yield 10
            yield 20
            while self.button:
                yield 10
        finally:
            self.waiting_for_button = False
        yield 20
        return 0.0

    def f_wait(self, seconds):
        yield round(seconds * 1000)
        return 0.0

    def f_time(self):
        return self.ms / 1000
        yield

    def f_battery(self):
        return model.BATTERY_V
        yield


class Simulation:
    """A robot running a program."""

    def __init__(self, world, slip=0.0, output=None):
        self.robot = Robot(world, slip, output)
        self.vm = None
        self._run = None
        self._owed = 0              # ms until the program continues
        self.program_ms = 0         # how long the program has run

    @property
    def running(self):
        return self._run is not None

    @property
    def line(self):
        return self.vm.line if self.running else None

    def start(self, prog):
        self.robot.reset()
        self.vm = VM(prog, self.robot)
        self._run = self.vm.run()
        self._owed = 0
        self.program_ms = 0

    def stop(self):
        if self._run is not None:
            self._run.close()
            self._run = None
        self.robot.stop()

    def advance(self, ms):
        """Let robot time pass.  Raises VMError if the program fails."""
        for _ in range(0, ms, STEP_MS):
            try:
                while self._run is not None and self._owed <= 0:
                    self._owed += next(self._run)
            except StopIteration:
                self.stop()
            except Exception:
                self.stop()
                raise
            self._owed -= STEP_MS
            if self._run is not None:
                self.program_ms += STEP_MS
            self.robot.step()
