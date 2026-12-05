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
 * servo.h — hobby servos on the two servo headers (50 Hz PWM).
 *
 * Angle 0..200 degrees maps to a 500..2500 us pulse (XRPLib's mapping).
 * The kit servo that drives the lever is on Servo 2.
 */

#ifndef XRP_SERVO_H
#define XRP_SERVO_H

#include <stdint.h>

typedef enum {
    XRP_SERVO_1 = 0,
    XRP_SERVO_2 = 1,
    XRP_SERVO_COUNT
} xrp_servo_id_t;

#define XRP_SERVO_MAX_DEG     200.0f
#define XRP_SERVO_MIN_US      500u
#define XRP_SERVO_MAX_US     2500u

void  servo_init(void);
void  servo_set_angle(xrp_servo_id_t id, float degrees);
void  servo_set_pulse_us(xrp_servo_id_t id, uint32_t us);
float servo_get_angle(xrp_servo_id_t id);       /* last commanded; <0 if free */
void  servo_free(xrp_servo_id_t id);            /* stop pulses: servo goes limp */

#endif /* XRP_SERVO_H */
