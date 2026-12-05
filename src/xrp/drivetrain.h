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
 * drivetrain.h — differential drive built on xrp_left_motor / xrp_right_motor.
 *
 * Mirrors XRPLib's DifferentialDrive.  Distances are in cm, angles in
 * degrees, efforts in -1..1.  Positive turn = counter-clockwise (left), the
 * same sign convention as XRPLib and the IMU yaw.
 *
 * The blocking moves (straight, turn) run in the caller's thread and return
 * true if the target was reached, false on timeout.  Every motion call
 * feeds the motor watchdog (control.h); an app that drives with
 * set_effort/set_speed must call again at least every XRP_WATCHDOG_MS.
 */

#ifndef XRP_DRIVETRAIN_H
#define XRP_DRIVETRAIN_H

#include <stdbool.h>
#include <stdint.h>

void  drivetrain_set_effort(float left, float right);
void  drivetrain_set_speed(float left_cm_s, float right_cm_s);
void  drivetrain_arcade(float straight, float turn);
void  drivetrain_stop(void);

float drivetrain_get_left_position_cm(void);
float drivetrain_get_right_position_cm(void);
void  drivetrain_reset_encoder_position(void);

bool  drivetrain_straight(float distance_cm, float max_effort, uint32_t timeout_ms);
bool  drivetrain_turn(float degrees, float max_effort, uint32_t timeout_ms, bool use_imu);

/* drivetrain_set_cancel — a function that straight() and turn() call every
 * 10 ms; when it returns true they stop and return false.  NULL = none. */
void  drivetrain_set_cancel(bool (*fn)(void));

/* Conversions */
float drivetrain_cm_s_to_rpm(float cm_s);
float drivetrain_rpm_to_cm_s(float rpm);

#endif /* XRP_DRIVETRAIN_H */
