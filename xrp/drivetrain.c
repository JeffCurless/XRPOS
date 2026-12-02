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
 * drivetrain.c — differential drive (XRPLib DifferentialDrive in C).
 */

#include "xrp/xrp.h"
#include "kernel/syscall.h"

#include <stddef.h>

/* straight(): distance PID (effort per cm) + heading hold from the
 * left/right encoder difference (effort per cm of difference).
 * Values follow XRPLib's DifferentialDrive defaults. */
#define STRAIGHT_KP        0.10f
#define STRAIGHT_KI        0.04f
#define STRAIGHT_KD        0.04f
#define STRAIGHT_MAX_I    10.0f
#define STRAIGHT_TOL_CM    0.25f
#define STRAIGHT_MIN_OUT   0.12f
#define HEADING_KP         0.075f

/* turn(): angle PID (effort per degree). */
#define TURN_KP            0.015f
#define TURN_KI            0.0f
#define TURN_KD            0.0015f
#define TURN_TOL_DEG       1.5f
#define TURN_MIN_OUT       0.20f

#define LOOP_MS            XRP_CONTROL_PERIOD_MS

static float clamp1(float v, float lim)
{
    if (v >  lim) { return  lim; }
    if (v < -lim) { return -lim; }
    return v;
}

float drivetrain_cm_s_to_rpm(float cm_s)
{
    return cm_s / XRP_WHEEL_CIRC_CM * 60.0f;
}

float drivetrain_rpm_to_cm_s(float rpm)
{
    return rpm * XRP_WHEEL_CIRC_CM / 60.0f;
}

void drivetrain_set_effort(float left, float right)
{
    encoded_motor_set_effort(&xrp_left_motor,  left);
    encoded_motor_set_effort(&xrp_right_motor, right);
}

void drivetrain_set_speed(float left_cm_s, float right_cm_s)
{
    encoded_motor_set_speed(&xrp_left_motor,  drivetrain_cm_s_to_rpm(left_cm_s));
    encoded_motor_set_speed(&xrp_right_motor, drivetrain_cm_s_to_rpm(right_cm_s));
}

void drivetrain_arcade(float straight, float turn)
{
    float l = straight - turn;
    float r = straight + turn;
    float big = (l < 0.0f ? -l : l);
    float rr  = (r < 0.0f ? -r : r);
    if (rr > big) { big = rr; }
    if (big > 1.0f) { l /= big; r /= big; }
    drivetrain_set_effort(l, r);
}

void drivetrain_stop(void)
{
    drivetrain_set_effort(0.0f, 0.0f);
}

float drivetrain_get_left_position_cm(void)
{
    return encoded_motor_get_position(&xrp_left_motor) * XRP_WHEEL_CIRC_CM;
}

float drivetrain_get_right_position_cm(void)
{
    return encoded_motor_get_position(&xrp_right_motor) * XRP_WHEEL_CIRC_CM;
}

void drivetrain_reset_encoder_position(void)
{
    encoded_motor_reset_encoder_position(&xrp_left_motor);
    encoded_motor_reset_encoder_position(&xrp_right_motor);
}

static bool (*volatile s_cancel)(void);

void drivetrain_set_cancel(bool (*fn)(void))
{
    s_cancel = fn;
}

/* Has `stop` been typed since the move began, or the cancel hook fired? */
static bool cancelled(uint32_t stop_count)
{
    bool (*fn)(void) = s_cancel;
    return xrp_stop_count() != stop_count || (fn != NULL && fn());
}

bool drivetrain_straight(float distance_cm, float max_effort, uint32_t timeout_ms)
{
    xrp_init();
    if (max_effort < 0.0f) { max_effort = -max_effort; }
    if (max_effort > 1.0f) { max_effort = 1.0f; }

    float l0 = drivetrain_get_left_position_cm();
    float r0 = drivetrain_get_right_position_cm();

    xrp_pid_t dist;
    pid_init(&dist, STRAIGHT_KP, STRAIGHT_KI, STRAIGHT_KD);
    dist.max_output      = max_effort;
    dist.max_integral    = STRAIGHT_MAX_I;
    dist.min_output      = STRAIGHT_MIN_OUT;
    dist.tolerance       = STRAIGHT_TOL_CM;
    dist.tolerance_count = 3;

    uint32_t stops = xrp_stop_count();
    uint32_t start = xrp_time_ms();
    uint32_t prev  = xrp_time_us();
    bool done = false;

    while (!done) {
        if (timeout_ms != 0u && xrp_time_ms() - start > timeout_ms) { break; }
        sys_sleep(LOOP_MS);
        if (cancelled(stops)) { break; }

        uint32_t now = xrp_time_us();
        float dt = (float)(now - prev) * 1.0e-6f;
        prev = now;

        float dl = drivetrain_get_left_position_cm()  - l0;
        float dr = drivetrain_get_right_position_cm() - r0;
        float travelled = 0.5f * (dl + dr);

        float effort = pid_update(&dist, distance_cm - travelled, dt);
        /* Left ahead of right means the robot is veering right: slow left. */
        float corr = HEADING_KP * (dl - dr);
        drivetrain_set_effort(clamp1(effort - corr, 1.0f),
                              clamp1(effort + corr, 1.0f));
        done = pid_is_done(&dist);
    }
    drivetrain_stop();
    return done;
}

static float encoder_angle_deg(float l0, float r0)
{
    float dl = drivetrain_get_left_position_cm()  - l0;
    float dr = drivetrain_get_right_position_cm() - r0;
    /* Counter-clockwise: right wheel forward, left back. */
    return (dr - dl) / XRP_TRACK_WIDTH_CM * (180.0f / XRP_PI);
}

bool drivetrain_turn(float degrees, float max_effort, uint32_t timeout_ms, bool use_imu)
{
    xrp_init();
    if (max_effort < 0.0f) { max_effort = -max_effort; }
    if (max_effort > 1.0f) { max_effort = 1.0f; }
    if (use_imu && !imu_is_ok()) { use_imu = false; }

    float yaw0 = imu_get_yaw();
    float l0   = drivetrain_get_left_position_cm();
    float r0   = drivetrain_get_right_position_cm();

    xrp_pid_t ang;
    pid_init(&ang, TURN_KP, TURN_KI, TURN_KD);
    ang.max_output      = max_effort;
    ang.min_output      = TURN_MIN_OUT;
    ang.tolerance       = TURN_TOL_DEG;
    ang.tolerance_count = 3;

    uint32_t stops = xrp_stop_count();
    uint32_t start = xrp_time_ms();
    uint32_t prev  = xrp_time_us();
    bool done = false;

    while (!done) {
        if (timeout_ms != 0u && xrp_time_ms() - start > timeout_ms) { break; }
        sys_sleep(LOOP_MS);
        if (cancelled(stops)) { break; }

        uint32_t now = xrp_time_us();
        float dt = (float)(now - prev) * 1.0e-6f;
        prev = now;

        float turned = use_imu ? (imu_get_yaw() - yaw0) : encoder_angle_deg(l0, r0);
        float out = pid_update(&ang, degrees - turned, dt);
        drivetrain_set_effort(-out, out);
        done = pid_is_done(&ang);
    }
    drivetrain_stop();
    return done;
}
