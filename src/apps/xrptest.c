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
 * xrptest.c — XRP hardware test bed.
 *
 *   run xrptest            list the tests
 *   run xrptest <name>     run one test
 *   run xrptest bench      every test that runs with the wheels off the ground
 *   run xrptest all        everything, bench tests first, floor tests last
 *
 * Each test prints what it measured and ends with PASS, FAIL <why> or SKIP.
 * Tests that need a person (place an object, push the robot, look at the
 * servo) print a prompt and wait for the XRP user button; no answer within
 * PROMPT_TIMEOUT_MS skips the test.  The shell stays live while a test
 * runs, so `stop` or `kill <pid>` always works.
 */

#include "xrptest.h"
#include "vmtest_prog.h"
#include "vm/xvm.h"
#include "xrp/net.h"
#include "drive.h"
#include "kernel/gamepad.h"
#include "xrp/xrp.h"
#include "kernel/syscall.h"
#include "kernel/mem.h"
#include "shell/shell.h"

#include <string.h>

#define D(x) ((double)(x))
#define PROMPT_TIMEOUT_MS 30000u

typedef enum { T_PASS = 0, T_FAIL, T_SKIP } tres_t;

typedef struct {
    const char *name;
    tres_t    (*fn)(void);
    const char *what;
    bool        floor;     /* needs the robot on the floor */
} test_t;

/* ---- helpers ----------------------------------------------------------- */

static char s_reason[96];

static tres_t fail(const char *why)
{
    strncpy(s_reason, why, sizeof(s_reason) - 1u);
    s_reason[sizeof(s_reason) - 1u] = '\0';
    return T_FAIL;
}

static float fabsf_(float v) { return v < 0.0f ? -v : v; }

/* prompt — print an instruction, wait for the user button. */
static bool prompt_for(const char *msg, uint32_t timeout_ms)
{
    shell_print("  >> %s\r\n  >> press the XRP button to continue (%u s)\r\n",
                msg, (unsigned)(timeout_ms / 1000u));
    if (!board_wait_for_button(timeout_ms)) {
        shell_println("  (no button press — skipped)");
        return false;
    }
    return true;
}

static bool prompt(const char *msg) { return prompt_for(msg, PROMPT_TIMEOUT_MS); }

static bool in_range(float v, float lo, float hi) { return v >= lo && v <= hi; }

/* median of up to 9 rangefinder readings, ignoring timeouts. */
static float range_median(int n)
{
    float v[9];
    int k = 0;
    if (n > 9) { n = 9; }
    for (int i = 0; i < n; i++) {
        float d = rangefinder_distance_cm();
        if (d >= 0.0f) { v[k++] = d; }
        sys_sleep(70);
    }
    if (k == 0) { return XRP_RANGE_NONE; }
    for (int i = 1; i < k; i++) {             /* insertion sort */
        float x = v[i];
        int j = i - 1;
        while (j >= 0 && v[j] > x) { v[j + 1] = v[j]; j--; }
        v[j + 1] = x;
    }
    return v[k / 2];
}

static void avg_line(float *l, float *r, uint16_t *lraw, uint16_t *rraw)
{
    uint32_t sl = 0u, sr = 0u;
    for (int i = 0; i < 16; i++) {
        sl += reflectance_get_left_raw();
        sr += reflectance_get_right_raw();
        sys_sleep(5);
    }
    *lraw = (uint16_t)(sl / 16u);
    *rraw = (uint16_t)(sr / 16u);
    *l = (float)*lraw / 4095.0f;
    *r = (float)*rraw / 4095.0f;
}

/* run_effort — drive one motor at effort for ms; return encoder delta. */
static int32_t run_effort(xrp_encoded_motor_t *m, float effort, uint32_t ms, float *rpm_out)
{
    int32_t c0 = encoded_motor_get_position_counts(m);
    encoded_motor_set_effort(m, effort);
    uint32_t start = xrp_time_ms();
    while (xrp_time_ms() - start < ms) {
        xrp_feed();
        sys_sleep(20);
    }
    if (rpm_out != NULL) { *rpm_out = encoded_motor_get_speed(m); }
    encoded_motor_set_effort(m, 0.0f);
    sys_sleep(300);                            /* let it spin down */
    return encoded_motor_get_position_counts(m) - c0;
}

/* ---- tests ------------------------------------------------------------- */

static tres_t t_board(void)
{
    float v = board_get_battery_voltage();
    shell_print("  battery %.2f V\r\n", D(v));
    shell_println("  blinking the Pico W LED 3 times");
    board_led_blink(3u, 400u);
    shell_print("  control loop: %u loops, worst period %u us (target %u)\r\n",
                (unsigned)control_loop_count(), (unsigned)control_max_period_us(),
                (unsigned)(XRP_CONTROL_PERIOD_MS * 1000u));

    if (!prompt("button check")) { return T_SKIP; }
    shell_println("  button seen");

    if (!in_range(v, 4.3f, 12.0f)) {
        return fail("battery out of 4.3-12 V (motor power switch off?)");
    }
    if (control_max_period_us() > 3u * XRP_CONTROL_PERIOD_MS * 1000u) {
        return fail("control loop period > 3x target");
    }
    return T_PASS;
}

static tres_t t_imu(void)
{
    uint8_t id = imu_who_am_i();
    shell_print("  WHO_AM_I 0x%02X (expect 0x%02X)\r\n", (unsigned)id,
                (unsigned)XRP_IMU_WHO_AM_I_VALUE);
    if (id != XRP_IMU_WHO_AM_I_VALUE) { return fail("IMU not found on I2C1 @0x6B"); }
    if (!imu_is_ok()) { return fail("IMU init failed"); }

    shell_println("  keep the robot still...");
    float a[3];
    if (!imu_get_accel(a)) { return fail("accel read failed"); }
    float mag2 = a[0] * a[0] + a[1] * a[1] + a[2] * a[2];
    shell_print("  accel %.3f %.3f %.3f g, |a|^2 %.3f\r\n", D(a[0]), D(a[1]), D(a[2]), D(mag2));

    if (!imu_calibrate(1000u)) { return fail("calibration failed"); }
    float b[3];
    imu_get_gyro_bias(b);
    shell_print("  gyro bias %.2f %.2f %.2f dps\r\n", D(b[0]), D(b[1]), D(b[2]));

    float y0 = imu_get_yaw();
    sys_sleep(3000);
    float drift = imu_get_yaw() - y0;
    shell_print("  yaw drift over 3 s: %.2f deg\r\n", D(drift));

    if (!in_range(mag2, 0.81f, 1.21f)) { return fail("|accel| not ~1 g"); }
    for (int i = 0; i < 3; i++) {
        if (fabsf_(b[i]) > 5.0f) { return fail("gyro bias > 5 dps (moving?)"); }
    }
    if (fabsf_(drift) > 1.0f) { return fail("yaw drift > 1 deg in 3 s"); }

    if (prompt("rotate the robot ~90 deg COUNTER-clockwise by hand, then press")) {
        float turned = imu_get_yaw() - y0 - drift;
        shell_print("  yaw changed %.1f deg\r\n", D(turned));
        if (!in_range(turned, 60.0f, 120.0f)) { return fail("yaw did not see ~+90 deg"); }
    }
    return T_PASS;
}

static tres_t t_encoders(void)
{
    drivetrain_reset_encoder_position();
    if (!xrp_left_motor.enc.ok || !xrp_right_motor.enc.ok) {
        return fail("PIO encoder init failed (no free PIO block?)");
    }
    if (!prompt("push the robot FORWARD about 20 cm by hand (motors off)")) { return T_SKIP; }
    float l = drivetrain_get_left_position_cm();
    float r = drivetrain_get_right_position_cm();
    shell_print("  left %ld counts (%.1f cm)  right %ld counts (%.1f cm)\r\n",
                (long)encoded_motor_get_position_counts(&xrp_left_motor), D(l),
                (long)encoded_motor_get_position_counts(&xrp_right_motor), D(r));
    if (l < 5.0f && r < 5.0f && l > -5.0f && r > -5.0f) { return fail("encoders did not move"); }
    if (l < 5.0f)  { return fail("left encoder sign/counting wrong"); }
    if (r < 5.0f)  { return fail("right encoder sign/counting wrong"); }
    return T_PASS;
}

static tres_t t_motors(void)
{
    if (!board_are_motors_powered()) { return fail("motor power is off"); }
    if (!prompt("put the robot ON BLOCKS (wheels free)")) { return T_SKIP; }

    xrp_encoded_motor_t *ms[2] = { &xrp_left_motor, &xrp_right_motor };
    int32_t fwd[2];
    for (int i = 0; i < 2; i++) {
        float rpm_f, rpm_b;
        fwd[i]      = run_effort(ms[i],  0.3f, 1000u, &rpm_f);
        int32_t bwd = run_effort(ms[i], -0.3f, 1000u, &rpm_b);
        shell_print("  %-5s +0.3: %5ld counts %6.1f rpm   -0.3: %5ld counts %6.1f rpm\r\n",
                    ms[i]->name, (long)fwd[i], D(rpm_f), (long)bwd, D(rpm_b));
        if (fwd[i] < 50) { return fail(i == 0 ? "left forward: no/negative motion"
                                              : "right forward: no/negative motion"); }
        if (bwd > -50)   { return fail(i == 0 ? "left reverse: no/positive motion"
                                              : "right reverse: no/positive motion"); }
    }
    float ratio = (float)fwd[0] / (float)fwd[1];
    shell_print("  left/right ratio %.2f\r\n", D(ratio));
    if (!in_range(ratio, 0.8f, 1.25f)) { return fail("left and right differ by > 20%"); }
    return T_PASS;
}

static tres_t t_watchdog(void)
{
    if (!prompt("robot ON BLOCKS: the left wheel will spin briefly")) { return T_SKIP; }
    uint32_t trips = control_watchdog_trips();
    encoded_motor_set_effort(&xrp_left_motor, 0.25f);   /* fed once, then starved */
    sys_sleep(XRP_WATCHDOG_MS + 300u);
    float e = encoded_motor_get_effort(&xrp_left_motor);
    shell_print("  effort after %u ms unfed: %.2f, trips %u -> %u\r\n",
                (unsigned)(XRP_WATCHDOG_MS + 300u), D(e),
                (unsigned)trips, (unsigned)control_watchdog_trips());
    xrp_stop_all();
    if (e != 0.0f) { return fail("watchdog did not stop the motor"); }
    return T_PASS;
}

static tres_t t_speed(void)
{
    if (!board_are_motors_powered()) { return fail("motor power is off"); }
    if (!prompt("robot ON BLOCKS: characterise motors + closed-loop speed")) { return T_SKIP; }

    /* Open-loop characterisation: rpm at two efforts -> kS, kV. */
    float r1, r2;
    (void)run_effort(&xrp_left_motor, 0.4f, 1500u, &r1);
    (void)run_effort(&xrp_left_motor, 0.8f, 1500u, &r2);
    shell_print("  left: 0.4 -> %.1f rpm, 0.8 -> %.1f rpm\r\n", D(r1), D(r2));
    if (r2 > r1 + 1.0f) {
        float kV = (0.8f - 0.4f) / (r2 - r1);
        float kS = 0.4f - kV * r1;
        shell_print("  suggested kV %.4f  kS %.3f  (defaults %.4f / %.3f)\r\n",
                    D(kV), D(kS), D(xrp_left_motor.kV), D(xrp_left_motor.kS));
        shell_print("  free speed at 1.0 effort ~%.0f rpm = %.0f cm/s\r\n",
                    D((1.0f - kS) / kV), D(drivetrain_rpm_to_cm_s((1.0f - kS) / kV)));
    }

    /* Closed loop: 20 cm/s on both wheels. */
    const float target = 20.0f;
    drivetrain_set_speed(target, target);
    float sl = 0.0f, sr = 0.0f;
    int n = 0;
    uint32_t start = xrp_time_ms();
    while (xrp_time_ms() - start < 2500u) {
        xrp_feed();
        sys_sleep(50);
        if (xrp_time_ms() - start > 1500u) {      /* average the last second */
            sl += drivetrain_rpm_to_cm_s(encoded_motor_get_speed(&xrp_left_motor));
            sr += drivetrain_rpm_to_cm_s(encoded_motor_get_speed(&xrp_right_motor));
            n++;
        }
    }
    drivetrain_stop();
    sl /= (float)n;
    sr /= (float)n;
    shell_print("  set_speed %.0f cm/s: left %.1f  right %.1f cm/s\r\n", D(target), D(sl), D(sr));
    if (fabsf_(sl - target) > 0.1f * target || fabsf_(sr - target) > 0.1f * target) {
        return fail("speed error > 10%");
    }
    return T_PASS;
}

static tres_t t_range(void)
{
    static const float targets[2] = { 10.0f, 30.0f };
    tres_t res = T_PASS;
    for (int i = 0; i < 2; i++) {
        shell_print("  >> hold a flat object %.0f cm in front of the ultrasonic sensor\r\n",
                    D(targets[i]));
        if (!prompt("then keep it there")) { return T_SKIP; }
        float d = range_median(7);
        shell_print("  measured %.1f cm (median of 7)\r\n", D(d));
        if (d < 0.0f) {
            res = fail("no echo (check TRIG GPIO20 / ECHO GPIO21)");
        } else if (fabsf_(d - targets[i]) > 3.0f) {
            res = fail("distance off by more than 3 cm");
        }
    }
    return res;
}

static tres_t t_line(void)
{
    float lw, rw, lb, rb;
    uint16_t lwr, rwr, lbr, rbr;
    if (!prompt("place both line sensors over WHITE (plain floor/paper)")) { return T_SKIP; }
    avg_line(&lw, &rw, &lwr, &rwr);
    shell_print("  white: L %.3f  R %.3f\r\n", D(lw), D(rw));
    if (!prompt("place both line sensors over BLACK (tape)")) { return T_SKIP; }
    avg_line(&lb, &rb, &lbr, &rbr);
    shell_print("  black: L %.3f  R %.3f\r\n", D(lb), D(rb));

    if (lb - lw < 0.3f) { return fail("left: black-white contrast < 0.3"); }
    if (rb - rw < 0.3f) { return fail("right: black-white contrast < 0.3"); }
    reflectance_set_calibration(lwr, lbr, rwr, rbr);
    shell_println("  calibration applied for this boot");
    return T_PASS;
}

static tres_t servo_sweep(xrp_servo_id_t id)
{
    static const float seq[] = { 0.0f, 90.0f, 180.0f, 90.0f };
    shell_print("  sweeping servo %d: 0 -> 90 -> 180 -> 90\r\n", (int)id + 1);
    for (uint32_t i = 0; i < sizeof(seq) / sizeof(seq[0]); i++) {
        servo_set_angle(id, seq[i]);
        shell_print("    %.0f deg\r\n", D(seq[i]));
        sys_sleep(800);
    }
    if (!prompt("did the servo/lever move? press = YES (timeout = NO)")) {
        servo_free(id);
        return fail("not confirmed");
    }
    servo_free(id);
    return T_PASS;
}

static tres_t t_servo(void)  { return servo_sweep(XRP_SERVO_2); }
static tres_t t_servo1(void) { return servo_sweep(XRP_SERVO_1); }

static tres_t t_drive(void)
{
    if (!board_are_motors_powered()) { return fail("motor power is off"); }
    if (!prompt("robot ON THE FLOOR with 50 cm clear ahead")) { return T_SKIP; }

    float l0 = drivetrain_get_left_position_cm();
    float r0 = drivetrain_get_right_position_cm();
    bool ok = drivetrain_straight(30.0f, 0.5f, 6000u);
    float dl = drivetrain_get_left_position_cm() - l0;
    float dr = drivetrain_get_right_position_cm() - r0;
    shell_print("  straight 30 cm: %s  left %.2f  right %.2f cm\r\n",
                ok ? "done" : "TIMEOUT", D(dl), D(dr));
    if (!ok) { return fail("straight timed out"); }
    if (fabsf_(0.5f * (dl + dr) - 30.0f) > 1.0f) { return fail("straight off by > 1 cm"); }

    sys_sleep(500);
    float y0 = imu_get_yaw();
    ok = drivetrain_turn(90.0f, 0.5f, 5000u, true);
    float turned = imu_get_yaw() - y0;
    shell_print("  turn 90 (imu): %s  imu %.1f deg\r\n", ok ? "done" : "TIMEOUT", D(turned));
    if (!ok) { return fail("imu turn timed out"); }
    if (fabsf_(turned - 90.0f) > 5.0f) { return fail("imu turn off by > 5 deg"); }

    sys_sleep(500);
    y0 = imu_get_yaw();
    ok = drivetrain_turn(-90.0f, 0.5f, 5000u, false);
    turned = imu_get_yaw() - y0;
    shell_print("  turn -90 (encoders): %s  imu saw %.1f deg (info only)\r\n",
                ok ? "done" : "TIMEOUT", D(turned));
    if (!ok) { return fail("encoder turn timed out"); }
    return T_PASS;
}

/* ---- turncal: untethered encoder turns against the gyro ----------------
 *
 * The encoders say how far the wheels rolled; the gyro says how far the
 * robot rotated.  Their ratio is the effective track width:
 *     (right - left) / gyro angle in radians
 * A repeatable value is a calibration.  A scattered one means wheel slip.
 * Results stay in RAM so USB can be unplugged for the run; `turnlog`
 * prints them again after it is plugged back in.
 */
#define TURNCAL_PROMPT_MS   120000u
#define TURNCAL_PER_SPEED   6        /* alternating +90 / -90 */
#define TURNCAL_SPEEDS      2
#define TURNCAL_N           (TURNCAL_SPEEDS * TURNCAL_PER_SPEED)
#define TURNCAL_MAX_SPREAD  0.10f    /* (max - min) / mean track width */
#define TURNCAL_MIN_GYRO    20.0f    /* less rotation than this is not usable */

typedef struct {
    float    target, dl, dr, gyro;   /* deg, cm, cm, deg */
    uint32_t ms, missed;
    bool     ok;
} turn_rec_t;

static const float s_turn_effort[TURNCAL_SPEEDS] = { 0.5f, 0.3f };
static turn_rec_t  s_turn[TURNCAL_N];
static int         s_turn_n;         /* records filled in by the last run */

/* Effective track width in cm; 0 if the turn is unusable. */
static float turn_track_cm(const turn_rec_t *t)
{
    if (!t->ok || t->missed != 0u || t->gyro * t->target <= 0.0f ||
        fabsf_(t->gyro) < TURNCAL_MIN_GYRO) { return 0.0f; }
    return (t->dr - t->dl) / (t->gyro * (XRP_PI / 180.0f));
}

static tres_t t_turnlog(void)
{
    if (s_turn_n == 0) {
        shell_println("  no turncal results since power-up");
        return T_SKIP;
    }
    bool any_steady = false;
    for (int s = 0; s < TURNCAL_SPEEDS; s++) {
        float sum = 0.0f, lo = 0.0f, hi = 0.0f;
        int good = 0;
        shell_print("  effort %.1f:  target  left cm  right cm  enc deg  gyro deg"
                    "  track cm    ms  missed\r\n", D(s_turn_effort[s]));
        for (int i = s * TURNCAL_PER_SPEED;
             i < (s + 1) * TURNCAL_PER_SPEED && i < s_turn_n; i++) {
            const turn_rec_t *t = &s_turn[i];
            float w   = turn_track_cm(t);
            float enc = (t->dr - t->dl) / XRP_TRACK_WIDTH_CM * (180.0f / XRP_PI);
            shell_print("               %6.0f  %7.2f  %8.2f  %7.1f  %8.1f  %8.2f  %4u  %6u%s\r\n",
                        D(t->target), D(t->dl), D(t->dr), D(enc), D(t->gyro), D(w),
                        (unsigned)t->ms, (unsigned)t->missed, t->ok ? "" : " TIMEOUT");
            if (w <= 0.0f) { continue; }
            if (good == 0 || w < lo) { lo = w; }
            if (good == 0 || w > hi) { hi = w; }
            sum += w;
            good++;
        }
        if (good == 0) { continue; }
        float mean   = sum / (float)good;
        float spread = (hi - lo) / mean;
        bool steady  = good == TURNCAL_PER_SPEED && spread <= TURNCAL_MAX_SPREAD;
        shell_print("    %d/%d usable, track mean %.2f cm (%.2f..%.2f), spread %.0f%%: %s\r\n",
                    good, TURNCAL_PER_SPEED, D(mean), D(lo), D(hi),
                    D(spread * 100.0f), steady ? "repeatable" : "NOT repeatable");
        if (steady) {
            shell_print("    suggested XRP_TRACK_WIDTH_CM %.2f (now %.2f)\r\n",
                        D(mean), D(XRP_TRACK_WIDTH_CM));
            any_steady = true;
        }
    }
    if (s_turn_n < TURNCAL_N) { return fail("run was stopped early"); }
    return any_steady ? T_PASS : fail("turns not repeatable: do not calibrate from this");
}

/* Calibrate, then check yaw holds still: a nudge during calibration leaves a
 * false bias that would corrupt every angle in the run. */
static bool calibrate_gyro_checked(void)
{
    for (int i = 0; i < 4; i++) {
        if (!imu_calibrate(1000u)) { return false; }
        float y0 = imu_get_yaw();
        sys_sleep(1000);
        if (fabsf_(imu_get_yaw() - y0) < 0.3f) { return true; }
    }
    return false;
}

static tres_t t_turncal(void)
{
    if (!board_are_motors_powered()) { return fail("motor power is off"); }
    if (!imu_is_ok()) { return fail("IMU not responding"); }
    if (!prompt_for("UNPLUG USB, robot ON THE FLOOR with room to turn; "
                    "hands off after the press", TURNCAL_PROMPT_MS)) { return T_SKIP; }

    s_turn_n = 0;
    board_led_blink(4u, 500u);               /* time to let go */
    if (!calibrate_gyro_checked()) { return fail("gyro still drifting: was the robot moved?"); }
    board_led_set(true);

    uint32_t stops = xrp_stop_count();
    for (int i = 0; i < TURNCAL_N; i++) {
        if (board_is_button_pressed() ||              /* hold to stop early */
            xrp_stop_count() != stops) { break; }
        turn_rec_t *t = &s_turn[i];
        t->target = (i % 2 == 0) ? 90.0f : -90.0f;

        float    l0 = drivetrain_get_left_position_cm();
        float    r0 = drivetrain_get_right_position_cm();
        float    y0 = imu_get_yaw();
        uint32_t m0 = imu_get_missed_updates();
        uint32_t ms = xrp_time_ms();
        t->ok = drivetrain_turn(t->target, s_turn_effort[i / TURNCAL_PER_SPEED],
                                5000u, false);
        t->ms = xrp_time_ms() - ms;
        sys_sleep(700);                      /* include the coast in both */
        t->dl     = drivetrain_get_left_position_cm()  - l0;
        t->dr     = drivetrain_get_right_position_cm() - r0;
        t->gyro   = imu_get_yaw() - y0;
        t->missed = imu_get_missed_updates() - m0;
        s_turn_n  = i + 1;
    }
    xrp_stop_all();
    board_led_set(false);
    board_led_blink(10u, 200u);              /* done: plug USB back in */
    return t_turnlog();
}

/* ---- vm: the student program interpreter ------------------------------- */

static char     s_vm_out[160];
static uint32_t s_vm_len;

static void vmtest_print(void *ctx, const char *text, uint32_t len, bool eol)
{
    (void)ctx;
    for (uint32_t i = 0; i < len + (eol ? 1u : 0u); i++) {
        if (s_vm_len < sizeof(s_vm_out) - 1u) {
            s_vm_out[s_vm_len++] = (i < len) ? text[i] : '/';
        }
    }
    s_vm_out[s_vm_len] = '\0';
}

static bool vmtest_tick(void *ctx, uint32_t ms)
{
    (void)ctx;
    sys_sleep(ms);
    return true;
}

static bool vmtest_call(void *ctx, uint8_t id, const float *args, float *result)
{
    (void)ctx; (void)id; (void)args;
    *result = 0.0f;
    return true;
}

static tres_t t_vm(void)
{
    static const xvm_host_t host = { vmtest_call, vmtest_tick, vmtest_print, NULL };
    xvm_t *vm = (xvm_t *)kmalloc(sizeof(xvm_t));
    if (vm == NULL) { return fail("out of memory"); }
    tres_t res = T_PASS;
    s_vm_len = 0u;
    const char *err = xvm_load(vm, vmtest_prog, sizeof(vmtest_prog));
    uint32_t t0 = xrp_time_us();
    if (err != NULL) {
        res = fail(err);
    } else if (xvm_run(vm, &host) != XVM_DONE) {
        res = fail(vm->error);
    } else {
        shell_print("  took %u us, printed %s\r\n",
                    (unsigned)(xrp_time_us() - t0), s_vm_out);
        if (strcmp(s_vm_out, VMTEST_EXPECT) != 0) { res = fail("wrong output"); }
    }
    kfree(vm);
    return res;
}

/* ---- WiFi -------------------------------------------------------------- */

static tres_t t_net(void)
{
    net_info_t i;
    net_get_info(&i);
    bool was_up = i.up;
    const char *err = net_start();      /* leaves the saved choice alone */
    if (err != NULL) { return fail(err); }
    net_get_info(&i);
    if (!was_up) {
        sys_sleep(500);
        net_stop();
    }
    shell_print("  %s on channel %u, %d joined%s\r\n", i.name, (unsigned)i.channel,
                i.joined, was_up ? "" : " (off again now)");
    return i.up ? T_PASS : fail("the network is not up");
}

/* ---- game controller --------------------------------------------------- */

/* Wait up to ms for every bit of `want` to be pressed. */
static bool wait_buttons(uint32_t want, uint32_t ms)
{
    uint32_t t0 = xrp_time_ms();
    while (xrp_time_ms() - t0 < ms) {
        gamepad_state_t g;
        if (gamepad_get(&g) && (g.buttons & want) == want) { return true; }
        sys_sleep(20);
    }
    return false;
}

/* Paired controller: connection, report rate, full stick travel, two buttons,
 * and how soon a switched-off controller is noticed.  The motors stay off:
 * driving is turned off for the test. */
static tres_t t_gamepad_body(void)
{
    gamepad_info_t i;
    gamepad_info(&i);
    if (!i.paired) {
        shell_println("  no controller paired: `drive pair`, or hold the XRP button 3 s");
        return T_SKIP;
    }
    shell_print("  paired: %s, %s, %s\r\n", i.name[0] ? i.name : "(no name)",
                i.le ? "LE" : "Classic", gamepad_kind_str(i.kind));

    gamepad_state_t g;
    if (!gamepad_get(&g)) {
        shell_println("  >> switch the controller on (30 s)");
        uint32_t t0 = xrp_time_ms();
        while (!gamepad_get(&g) && xrp_time_ms() - t0 < 30000u) { sys_sleep(50); }
        if (!g.connected) { return fail("the controller did not connect"); }
    }
    shell_println("  connected");

    shell_println("  >> roll BOTH sticks around their edges for 5 s");
    float lo[4] = { 0 }, hi[4] = { 0 };
    uint32_t seq0 = g.seq, t0 = xrp_time_ms(), worst_gap = 0u;
    while (xrp_time_ms() - t0 < 5000u) {
        if (!gamepad_get(&g)) { return fail("the controller disconnected"); }
        float v[4] = { g.lx, g.ly, g.rx, g.ry };
        for (int k = 0; k < 4; k++) {
            if (v[k] < lo[k]) { lo[k] = v[k]; }
            if (v[k] > hi[k]) { hi[k] = v[k]; }
        }
        if (g.streaming && g.age_ms > worst_gap) { worst_gap = g.age_ms; }
        sys_sleep(10);
    }
    uint32_t n = g.seq - seq0;
    shell_print("  %u reports in 5 s (%u/s)%s", (unsigned)n, (unsigned)(n / 5u),
                g.streaming ? ", streaming" : ", sent on change");
    if (g.streaming) { shell_print(", worst gap %u ms", (unsigned)worst_gap); }
    shell_print("\r\n  LX %+.2f..%+.2f  LY %+.2f..%+.2f  RX %+.2f..%+.2f  RY %+.2f..%+.2f\r\n",
                D(lo[0]), D(hi[0]), D(lo[1]), D(hi[1]), D(lo[2]), D(hi[2]), D(lo[3]), D(hi[3]));
    for (int k = 0; k < 4; k++) {
        if (lo[k] > -0.8f || hi[k] < 0.8f) { return fail("a stick did not reach +-0.8"); }
    }
    if (n < 25u) { return fail("too few reports"); }

    shell_println("  >> press A (the BOTTOM face button; B on a Switch controller)");
    if (!wait_buttons(GP_BTN_A, 15000u)) { return fail("no bottom button"); }
    shell_println("  >> press B (the RIGHT face button; A on a Switch controller)");
    if (!wait_buttons(GP_BTN_B, 15000u)) { return fail("no right button"); }

    shell_println("  >> switch the controller OFF (hold its Home/Xbox button) (30 s)");
    t0 = xrp_time_ms();
    uint32_t last = 0u;
    while (xrp_time_ms() - t0 < 30000u) {
        if (!gamepad_get(&g)) {
            shell_print("  noticed %u ms after its last report\r\n", (unsigned)last);
            return last <= 1500u ? T_PASS : fail("noticed too late (> 1.5 s)");
        }
        last = g.age_ms;
        sys_sleep(10);
    }
    shell_println("  (still connected: switch-off not checked)");
    return T_PASS;
}

static tres_t t_gamepad(void)
{
    bool was = drive_set_enabled(false);
    tres_t r = t_gamepad_body();
    (void)drive_set_enabled(was);
    return r;
}

/* ---- table ------------------------------------------------------------- */

static const test_t s_tests[] = {
    /* name        fn           what                                        floor */
    { "board",    t_board,    "battery, LED, button, control loop timing", false },
    { "imu",      t_imu,      "WHO_AM_I, 1 g, gyro bias, yaw drift",       false },
    { "line",     t_line,     "line sensor white/black contrast",          false },
    { "range",    t_range,    "ultrasonic at 10 cm and 30 cm",             false },
    { "vm",       t_vm,       "student program interpreter",               false },
    { "net",      t_net,      "the robot's own WiFi network starts",        false },
    { "gamepad",  t_gamepad,  "game controller: sticks, buttons, switch-off", false },
    { "servo",    t_servo,    "servo 2 (lever) sweep",                     false },
    { "servo1",   t_servo1,   "servo 1 sweep (optional)",                  false },
    { "encoders", t_encoders, "push by hand: counts and direction",        false },
    { "motors",   t_motors,   "on blocks: +/-30% each side, L/R match",    false },
    { "watchdog", t_watchdog, "on blocks: unfed motor stops in 500 ms",    false },
    { "speed",    t_speed,    "on blocks: kS/kV fit, set_speed 20 cm/s",   false },
    { "drive",    t_drive,    "on floor: straight 30 cm, turn +/-90",      true  },
    { "turncal",  t_turncal,  "on floor, USB unplugged: encoder turns vs gyro", true },
    { "turnlog",  t_turnlog,  "print the last turncal results again",      false },
};
#define N_TESTS ((int)(sizeof(s_tests) / sizeof(s_tests[0])))

/* Tests that only run when named, never from `bench` or `all`. */
static bool only_by_name(const char *name)
{
    return strcmp(name, "servo1") == 0 || strcmp(name, "turncal") == 0 ||
           strcmp(name, "gamepad") == 0 ||
           strcmp(name, "turnlog") == 0;
}

static tres_t run_one(const test_t *t)
{
    shell_print("\r\n=== %s: %s ===\r\n", t->name, t->what);
    s_reason[0] = '\0';
    tres_t r = t->fn();
    xrp_stop_all();
    if (r == T_PASS)      { shell_print("=== %s: PASS\r\n", t->name); }
    else if (r == T_SKIP) { shell_print("=== %s: SKIP\r\n", t->name); }
    else                  { shell_print("=== %s: FAIL %s\r\n", t->name, s_reason); }
    return r;
}

static void list_tests(void)
{
    shell_println("usage: run xrptest <test|bench|all>");
    for (int i = 0; i < N_TESTS; i++) {
        shell_print("  %-9s %s\r\n", s_tests[i].name, s_tests[i].what);
    }
}

static void run_many(bool include_floor)
{
    static const char *const names[3] = { "PASS", "FAIL", "SKIP" };
    tres_t res[N_TESTS];
    int counts[3] = { 0, 0, 0 };
    static char reasons[N_TESTS][sizeof(s_reason)];   /* off the stack */

    for (int i = 0; i < N_TESTS; i++) {
        reasons[i][0] = '\0';
        if (only_by_name(s_tests[i].name) ||
            (s_tests[i].floor && !include_floor)) {
            res[i] = T_SKIP;
            continue;
        }
        res[i] = run_one(&s_tests[i]);
        memcpy(reasons[i], s_reason, sizeof(s_reason));
    }

    shell_println("\r\n=========== xrptest summary ===========");
    for (int i = 0; i < N_TESTS; i++) {
        counts[res[i]]++;
        shell_print("  %-9s %s %s\r\n", s_tests[i].name, names[res[i]], reasons[i]);
    }
    shell_print("  %d passed, %d failed, %d skipped\r\n", counts[0], counts[1], counts[2]);
}

void xrptest_entry(void *arg)
{
    char *name = (char *)arg;

    shell_println("[xrptest] starting XRP library (keep the robot still)...");
    xrp_init();

    if (name == NULL || name[0] == '\0') {
        list_tests();
    } else if (strcmp(name, "all") == 0) {
        run_many(true);
    } else if (strcmp(name, "bench") == 0) {
        run_many(false);
    } else {
        int found = 0;
        for (int i = 0; i < N_TESTS; i++) {
            if (strcmp(name, s_tests[i].name) == 0) {
                (void)run_one(&s_tests[i]);
                found = 1;
            }
        }
        if (!found) { list_tests(); }
    }

    xrp_stop_all();
    if (name != NULL) { kfree(name); }   /* the shell kmalloc'd the arg */
}
