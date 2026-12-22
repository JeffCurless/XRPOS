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
 * xrp_shell.c — `xrp <sub> ...` and `stop` shell commands for poking the
 *               hardware by hand.  For the structured test bed use
 *               `run xrptest <test>` (apps/xrptest.c).
 *
 * These run in the shell thread, so every timed action is bounded.
 */

#include "xrp/xrp.h"
#include "xrp/xrp_shell.h"
#include "kernel/gamepad.h"
#include "kernel/syscall.h"
#include "shell/shell.h"

#include <stdlib.h>
#include <string.h>

#define D(x) ((double)(x))   /* -Wdouble-promotion: promote explicitly */

static float argf(int argc, char **argv, int i, float def)
{
    return (i < argc) ? strtof(argv[i], NULL) : def;
}

static uint32_t argu(int argc, char **argv, int i, uint32_t def)
{
    return (i < argc) ? (uint32_t)strtoul(argv[i], NULL, 0) : def;
}

static xrp_encoded_motor_t *motor_by_name(const char *s)
{
    if (strcmp(s, "l") == 0 || strcmp(s, "left") == 0)  { return &xrp_left_motor; }
    if (strcmp(s, "r") == 0 || strcmp(s, "right") == 0) { return &xrp_right_motor; }
    if (strcmp(s, "3") == 0) { return &xrp_motor3; }
    if (strcmp(s, "4") == 0) { return &xrp_motor4; }
    return NULL;
}

static void print_enc(void)
{
    shell_print("enc  L %7ld (%6.2f cm)  R %7ld (%6.2f cm)  M3 %7ld  M4 %7ld\r\n",
                (long)encoded_motor_get_position_counts(&xrp_left_motor),
                D(drivetrain_get_left_position_cm()),
                (long)encoded_motor_get_position_counts(&xrp_right_motor),
                D(drivetrain_get_right_position_cm()),
                (long)encoded_motor_get_position_counts(&xrp_motor3),
                (long)encoded_motor_get_position_counts(&xrp_motor4));
}

static void print_status(void)
{
    float a[3] = { 0 }, g[3] = { 0 };
    bool imu = imu_get_accel(a) && imu_get_gyro(g);

    shell_print("XRPOS %s  init=%d  ctl loops=%u  max period=%u us  wd trips=%u\r\n",
                XRPOS_VERSION, (int)xrp_is_initialised(),
                (unsigned)control_loop_count(), (unsigned)control_max_period_us(),
                (unsigned)control_watchdog_trips());
    shell_print("batt %.2f V (motors %s)  button %s\r\n",
                D(board_get_battery_voltage()),
                board_are_motors_powered() ? "powered" : "OFF",
                board_is_button_pressed() ? "DOWN" : "up");
    print_enc();
    shell_print("rpm  L %.1f  R %.1f   effort L %.2f  R %.2f\r\n",
                D(encoded_motor_get_speed(&xrp_left_motor)),
                D(encoded_motor_get_speed(&xrp_right_motor)),
                D(encoded_motor_get_effort(&xrp_left_motor)),
                D(encoded_motor_get_effort(&xrp_right_motor)));
    shell_print("line L %.3f  R %.3f   range %.1f cm\r\n",
                D(reflectance_get_left()), D(reflectance_get_right()),
                D(rangefinder_distance_cm()));
    if (imu) {
        shell_print("imu  acc %.2f %.2f %.2f g  gyro %.1f %.1f %.1f dps  yaw %.1f\r\n",
                    D(a[0]), D(a[1]), D(a[2]), D(g[0]), D(g[1]), D(g[2]),
                    D(imu_get_yaw()));
    } else {
        shell_print("imu  NOT RESPONDING (WHO_AM_I=0x%02X)\r\n", (unsigned)imu_who_am_i());
    }
    shell_print("servo1 %.0f  servo2 %.0f deg (-1 = free)\r\n",
                D(servo_get_angle(XRP_SERVO_1)), D(servo_get_angle(XRP_SERVO_2)));
}

static void usage(void)
{
    shell_println("xrp status                 all sensors at a glance");
    shell_println("xrp motor <l|r|3|4> <effort -1..1> [ms=1000]");
    shell_println("xrp speed <cm/s> [ms=2000] both wheels, closed loop");
    shell_println("xrp enc [reset]            encoder counts");
    shell_println("xrp range [n=1]            ultrasonic distance");
    shell_println("xrp echo                   rangefinder diagnostic (polled)");
    shell_println("xrp line [n=1]             line sensor L/R");
    shell_println("xrp servo <1|2> <deg|free>");
    shell_println("xrp imu [cal]              accel/gyro/yaw, or recalibrate");
    shell_println("xrp batt | button | led <0|1>");
    shell_println("xrp drive <cm> [effort=0.5]");
    shell_println("xrp turn <deg> [effort=0.5] [enc]");
    shell_println("xrp gamepad [n=1]          game controller sticks and buttons");
    shell_println("stop                       stop all motors");
}

/* hold — keep feeding the watchdog for ms while showing speed. */
static void hold(uint32_t ms)
{
    uint32_t start = xrp_time_ms();
    while (xrp_time_ms() - start < ms) {
        xrp_feed();
        sys_sleep(20);
    }
}

static int cmd_xrp(int argc, char **argv)
{
    if (argc < 2) { usage(); return 0; }
    const char *sub = argv[1];
    xrp_init();

    if (strcmp(sub, "status") == 0) {
        print_status();
    } else if (strcmp(sub, "motor") == 0 && argc >= 4) {
        xrp_encoded_motor_t *m = motor_by_name(argv[2]);
        if (m == NULL) { shell_println("motor: l, r, 3 or 4"); return 0; }
        float effort = argf(argc, argv, 3, 0.0f);
        uint32_t ms  = argu(argc, argv, 4, 1000u);
        int32_t c0 = encoded_motor_get_position_counts(m);
        encoded_motor_set_effort(m, effort);
        hold(ms);
        float rpm = encoded_motor_get_speed(m);
        encoded_motor_set_effort(m, 0.0f);
        shell_print("%s effort %.2f for %u ms: %ld counts, %.1f rpm\r\n",
                    m->name, D(effort), (unsigned)ms,
                    (long)(encoded_motor_get_position_counts(m) - c0), D(rpm));
    } else if (strcmp(sub, "speed") == 0 && argc >= 3) {
        float cms   = argf(argc, argv, 2, 0.0f);
        uint32_t ms = argu(argc, argv, 3, 2000u);
        drivetrain_set_speed(cms, cms);
        hold(ms);
        shell_print("target %.1f cm/s: L %.1f  R %.1f cm/s\r\n", D(cms),
                    D(drivetrain_rpm_to_cm_s(encoded_motor_get_speed(&xrp_left_motor))),
                    D(drivetrain_rpm_to_cm_s(encoded_motor_get_speed(&xrp_right_motor))));
        drivetrain_stop();
    } else if (strcmp(sub, "enc") == 0) {
        if (argc >= 3 && strcmp(argv[2], "reset") == 0) {
            drivetrain_reset_encoder_position();
            encoded_motor_reset_encoder_position(&xrp_motor3);
            encoded_motor_reset_encoder_position(&xrp_motor4);
        }
        print_enc();
    } else if (strcmp(sub, "range") == 0) {
        uint32_t n = argu(argc, argv, 2, 1u);
        for (uint32_t i = 0; i < n; i++) {
            shell_print("range %.1f cm\r\n", D(rangefinder_distance_cm()));
            if (i + 1u < n) { sys_sleep(100); }
        }
    } else if (strcmp(sub, "echo") == 0) {
        shell_print("echo pin GPIO%u idle level: %d\r\n", (unsigned)XRP_PIN_RANGE_ECHO,
                    (int)rangefinder_echo_level());
        int32_t us = rangefinder_poll_us();
        shell_print("echo (polled): %ld us%s  irq count rise/fall %u/%u\r\n", (long)us,
                    us == 0 ? " (never rose)" : us < 0 ? " (never fell)" : "",
                    (unsigned)rangefinder_irq_count(true), (unsigned)rangefinder_irq_count(false));
    } else if (strcmp(sub, "line") == 0) {
        uint32_t n = argu(argc, argv, 2, 1u);
        for (uint32_t i = 0; i < n; i++) {
            shell_print("line L %.3f (%4u)  R %.3f (%4u)\r\n",
                        D(reflectance_get_left()),  (unsigned)reflectance_get_left_raw(),
                        D(reflectance_get_right()), (unsigned)reflectance_get_right_raw());
            if (i + 1u < n) { sys_sleep(100); }
        }
    } else if (strcmp(sub, "servo") == 0 && argc >= 4) {
        xrp_servo_id_t id = (argv[2][0] == '1') ? XRP_SERVO_1 : XRP_SERVO_2;
        if (strcmp(argv[3], "free") == 0) {
            servo_free(id);
        } else {
            servo_set_angle(id, argf(argc, argv, 3, 90.0f));
        }
        shell_print("servo%d -> %.0f\r\n", (int)id + 1, D(servo_get_angle(id)));
    } else if (strcmp(sub, "imu") == 0) {
        if (argc >= 3 && strcmp(argv[2], "cal") == 0) {
            shell_println("calibrating gyro — keep the robot still...");
            bool ok = imu_calibrate(1000u);
            float b[3];
            imu_get_gyro_bias(b);
            shell_print("%s bias %.2f %.2f %.2f dps\r\n", ok ? "ok" : "FAILED",
                        D(b[0]), D(b[1]), D(b[2]));
        } else {
            float a[3], g[3];
            if (imu_get_accel(a) && imu_get_gyro(g)) {
                shell_print("acc %.3f %.3f %.3f g  gyro %.2f %.2f %.2f dps  yaw %.1f  heading %.1f\r\n",
                            D(a[0]), D(a[1]), D(a[2]), D(g[0]), D(g[1]), D(g[2]),
                            D(imu_get_yaw()), D(imu_get_heading()));
            } else {
                shell_print("imu not responding (WHO_AM_I=0x%02X)\r\n",
                            (unsigned)imu_who_am_i());
            }
        }
    } else if (strcmp(sub, "batt") == 0) {
        shell_print("battery %.2f V\r\n", D(board_get_battery_voltage()));
    } else if (strcmp(sub, "button") == 0) {
        shell_print("button %s\r\n", board_is_button_pressed() ? "pressed" : "released");
    } else if (strcmp(sub, "led") == 0 && argc >= 3) {
        board_led_set(argv[2][0] == '1');
    } else if (strcmp(sub, "drive") == 0 && argc >= 3) {
        float cm = argf(argc, argv, 2, 0.0f);
        float l0 = drivetrain_get_left_position_cm();
        float r0 = drivetrain_get_right_position_cm();
        bool ok = drivetrain_straight(cm, argf(argc, argv, 3, 0.5f), 10000u);
        shell_print("drive %.1f cm: %s  L %.2f  R %.2f cm\r\n", D(cm),
                    ok ? "done" : "TIMEOUT",
                    D(drivetrain_get_left_position_cm() - l0),
                    D(drivetrain_get_right_position_cm() - r0));
    } else if (strcmp(sub, "turn") == 0 && argc >= 3) {
        float deg = argf(argc, argv, 2, 0.0f);
        bool use_imu = !(argc >= 5 && strcmp(argv[4], "enc") == 0);
        float y0 = imu_get_yaw();
        bool ok = drivetrain_turn(deg, argf(argc, argv, 3, 0.5f), 10000u, use_imu);
        shell_print("turn %.1f deg (%s): %s  imu turned %.1f\r\n", D(deg),
                    use_imu ? "imu" : "enc", ok ? "done" : "TIMEOUT",
                    D(imu_get_yaw() - y0));
    } else if (strcmp(sub, "gamepad") == 0) {
        uint32_t n = argu(argc, argv, 2, 1u);
        for (uint32_t i = 0; i < n; i++) {
            gamepad_state_t g;
            if (gamepad_get(&g)) {
                shell_print("gamepad L %+.2f %+.2f  R %+.2f %+.2f  T %.2f %.2f  buttons 0x%05X  age %u ms\r\n",
                            D(g.lx), D(g.ly), D(g.rx), D(g.ry), D(g.lt), D(g.rt),
                            (unsigned)g.buttons, (unsigned)g.age_ms);
            } else {
                gamepad_info_t gi;
                gamepad_info(&gi);
                shell_print("gamepad %s\r\n", gamepad_link_str(gi.link));
            }
            if (i + 1u < n) { sys_sleep(200); }
        }
    } else if (strcmp(sub, "stop") == 0) {
        xrp_stop_all();
    } else {
        usage();
    }
    return 0;
}

static int cmd_stop(int argc, char **argv)
{
    (void)argc;
    (void)argv;
    xrp_request_stop();
    shell_println("motors stopped");
    return 0;
}

static const shell_cmd_t s_xrp_cmd  = { "xrp",  "XRP robot hardware (xrp help)", cmd_xrp };
static const shell_cmd_t s_stop_cmd = { "stop", "Stop all XRP motors",           cmd_stop };

void xrp_shell_register(void)
{
    (void)shell_register_cmd(&s_xrp_cmd);
    (void)shell_register_cmd(&s_stop_cmd);
}
