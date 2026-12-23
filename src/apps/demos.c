/*
 * MIT License with Commons Clause
 *
 * Copyright (c) 2026 Jeff Curless
 *
 * Required Notice: Copyright (c) 2026 Jeff Curless.
 *
 * This software is licensed under the MIT License, subject to the Commons Clause
 * License Condition v1.0. You may use, copy, modify, and distribute this software,
 * but you may not sell the software itself, offer it as a paid service, or use it
 * in a product or service whose value derives substantially from the software
 * without prior written permission from the copyright holder.
 */

/*
 * demos.c — example robot programs.  Each waits for the XRP user button
 * before moving, and the looping ones stop on a second press.
 *
 *   run square       drive a 30 cm square
 *   run linefollow   follow a black line (sensors straddle it)
 *   run avoid        drive forward, turn away from obstacles
 *   run lever        wave the servo-2 lever
 */

#include "demos.h"
#include "xrp/xrp.h"
#include "kernel/syscall.h"
#include "kernel/mem.h"
#include "shell/shell.h"

#define D(x) ((double)(x))

static void free_arg(void *arg)
{
    if (arg != NULL) { kfree(arg); }
}

static bool wait_start(const char *name)
{
    shell_print("[%s] press the XRP button to start\r\n", name);
    return board_wait_for_button(60000u);
}

void demo_square(void *arg)
{
    free_arg(arg);
    if (!wait_start("square")) { return; }
    for (int side = 0; side < 4; side++) {
        if (!drivetrain_straight(30.0f, 0.5f, 5000u)) { break; }
        if (!drivetrain_turn(90.0f, 0.5f, 4000u, true)) { break; }
    }
    drivetrain_stop();
    shell_print("[square] done, heading %.1f\r\n", D(imu_get_heading()));
}

/*
 * Line follower: both sensors straddle the black line.  When the left
 * sensor sees more black than the right, the line is drifting left, so
 * turn left (positive turn), and vice versa.
 */
void demo_linefollow(void *arg)
{
    free_arg(arg);
    if (!wait_start("linefollow")) { return; }
    shell_println("[linefollow] running; press the button to stop");

    const float base = 0.30f;
    const float kp   = 0.60f;
    uint32_t stops = xrp_stop_count();
    while (!board_is_button_pressed() && xrp_stop_count() == stops) {
        float err = reflectance_get_left() - reflectance_get_right();
        drivetrain_arcade(base, kp * err);
        sys_sleep(10);
    }
    drivetrain_stop();
    while (board_is_button_pressed()) { sys_sleep(10); }
    shell_println("[linefollow] stopped");
}

/* Obstacle avoider: cruise forward; if something is closer than 20 cm,
 * back up a little and turn right. */
void demo_avoid(void *arg)
{
    free_arg(arg);
    if (!wait_start("avoid")) { return; }
    shell_println("[avoid] running; press the button to stop");

    uint32_t stops = xrp_stop_count();
    while (!board_is_button_pressed() && xrp_stop_count() == stops) {
        float d = rangefinder_distance_cm();
        if (d >= 0.0f && d < 20.0f) {
            shell_print("[avoid] obstacle at %.1f cm\r\n", D(d));
            drivetrain_straight(-5.0f, 0.4f, 2000u);
            /* The turn only sees a `stop` typed after it begins. */
            if (xrp_stop_count() != stops) { break; }
            drivetrain_turn(-90.0f, 0.5f, 3000u, true);
        } else {
            drivetrain_set_effort(0.4f, 0.4f);
        }
        sys_sleep(20);
    }
    drivetrain_stop();
    while (board_is_button_pressed()) { sys_sleep(10); }
    shell_println("[avoid] stopped");
}

void demo_lever(void *arg)
{
    free_arg(arg);
    shell_println("[lever] waving servo 2 three times");
    for (int i = 0; i < 3; i++) {
        servo_set_angle(XRP_SERVO_2, 0.0f);
        sys_sleep(700);
        servo_set_angle(XRP_SERVO_2, 120.0f);
        sys_sleep(700);
    }
    servo_set_angle(XRP_SERVO_2, 0.0f);
    sys_sleep(700);
    servo_free(XRP_SERVO_2);
    shell_println("[lever] done");
}
