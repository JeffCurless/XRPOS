# XRPOS C API (vs. XRPLib)

Include `xrp/xrp.h`. Every call starts the library on first use
(`xrp_init()`). That first use calibrates the gyro for about 1 s, so keep
the robot still when a program starts.

| XRPLib (Python) | XRPOS (C) |
|---|---|
| `from XRPLib.defaults import *` | `#include "xrp/xrp.h"` |
| `left_motor`, `right_motor`, `motor_three`, `motor_four` | `xrp_left_motor`, `xrp_right_motor`, `xrp_motor3`, `xrp_motor4` |
| `m.set_effort(e)` | `encoded_motor_set_effort(&m, e)` |
| `m.set_speed(rpm)` | `encoded_motor_set_speed(&m, rpm)` |
| `m.get_speed()` | `encoded_motor_get_speed(&m)` (wheel RPM) |
| `m.get_position()` / `_counts()` | `encoded_motor_get_position(&m)` / `_counts(&m)` |
| `m.reset_encoder_position()` | `encoded_motor_reset_encoder_position(&m)` |
| `drivetrain.set_effort(l, r)` | `drivetrain_set_effort(l, r)` |
| `drivetrain.set_speed(l, r)` (cm/s) | `drivetrain_set_speed(l, r)` |
| `drivetrain.arcade(s, t)` | `drivetrain_arcade(s, t)` |
| `drivetrain.straight(cm, effort, timeout)` | `drivetrain_straight(cm, effort, timeout_ms)` |
| `drivetrain.turn(deg, effort, timeout, use_imu)` | `drivetrain_turn(deg, effort, timeout_ms, use_imu)` |
| `drivetrain.stop()` | `drivetrain_stop()` |
| `drivetrain.get_left_encoder_position()` | `drivetrain_get_left_position_cm()` |
| `rangefinder.distance()` | `rangefinder_distance_cm()` (negative = no echo) |
| `reflectance.get_left()` / `get_right()` | `reflectance_get_left()` / `reflectance_get_right()` |
| `servo_two.set_angle(deg)` | `servo_set_angle(XRP_SERVO_2, deg)` |
| `servo_two.free()` | `servo_free(XRP_SERVO_2)` |
| `imu.get_yaw()` / `get_heading()` | `imu_get_yaw()` / `imu_get_heading()` |
| `imu.calibrate()` | `imu_calibrate(ms)` |
| `imu.get_acc_rates()` | `imu_get_accel(g[3])` |
| `board.wait_for_button()` | `board_wait_for_button(timeout_ms)` |
| `board.led_on()` | `board_led_set(true)` |
| `board.get_battery_voltage()` | `board_get_battery_voltage()` |
| `PID(...)` | `xrp_pid_t` + `pid_init` / `pid_update` / `pid_is_done` |

## Conventions
- Effort is −1..1. Positive drives the robot forward; the left motor's
  mirror flip is handled inside the library.
- A positive turn or yaw is counter-clockwise (a left turn).
- Blocking moves (`straight`, `turn`) run in the caller's thread and return
  `false` on timeout.

## Motor watchdog
If no motion call (`*_set_effort` with non-zero effort, `*_set_speed`) or
`xrp_feed()` arrives for **500 ms** while a motor is driven, the control
thread stops every motor. A killed or hung app therefore cannot leave the
robot driving. Loops that hold a speed should call `set_effort`/`set_speed`
or `xrp_feed()` every iteration.

If the firmware itself crashes (a bad pointer, a stack overflow), picoOS stops
both cores, and the control thread with them. Before it prints the reason it
calls `panic_hook()` in `src/xrp/motor.c`, which brakes all four motors. Servos keep
their position. The robot then does nothing until it is reset or switched off
and on.

## Writing an app
```c
#include "xrp/xrp.h"
#include "kernel/syscall.h"
#include "kernel/mem.h"

void my_app(void *arg)
{
    if (arg != NULL) { kfree(arg); }      /* `run my_app <arg>` string */
    board_wait_for_button(0);
    drivetrain_straight(20.0f, 0.5f, 5000u);
    drivetrain_turn(90.0f, 0.5f, 4000u, true);
}
```
`stop` in the shell makes `straight` and `turn` return `false`. A loop that sets
efforts itself should end when `xrp_stop_count()` changes, as the demos do.

To add the app:
1. Add it to `src/apps/app_table.c`.
2. Add its source file to `XRP_APP_SOURCES` in `CMakeLists.txt`.
3. Rebuild.

Apps use only `xrp/*.h` plus picoOS APIs. Only `src/xrp/` talks to the Pico SDK.
