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
 * encoded_motor.h — motor + encoder + optional closed-loop speed control.
 *
 * set_effort() is open loop.  set_speed() hands the motor to the control
 * thread (control.c), which runs feed-forward (kS + kV*rpm) plus a PID on
 * the measured speed every XRP_CONTROL_PERIOD_MS.
 */

#ifndef XRP_ENCODED_MOTOR_H
#define XRP_ENCODED_MOTOR_H

#include <stdbool.h>
#include <stdint.h>

#include "xrp/motor.h"
#include "xrp/encoder.h"
#include "xrp/pid.h"

typedef struct {
    const char     *name;
    xrp_motor_t     motor;
    xrp_encoder_t   enc;
    xrp_pid_t       speed_pid;
    float           kS;             /* effort to overcome static friction */
    float           kV;             /* effort per wheel RPM */
    volatile bool   speed_ctl;      /* true while set_speed() is in charge */
    volatile float  target_rpm;
    volatile float  rpm;            /* measured, filtered (control thread) */
    int32_t         prev_counts;
} xrp_encoded_motor_t;

void    encoded_motor_init(xrp_encoded_motor_t *m, const char *name,
                           uint32_t phase_pin, uint32_t enable_pin,
                           uint32_t enc_pin_a, bool flip);
void    encoded_motor_set_effort(xrp_encoded_motor_t *m, float effort);
float   encoded_motor_get_effort(const xrp_encoded_motor_t *m);
void    encoded_motor_set_speed(xrp_encoded_motor_t *m, float rpm);   /* 0 = stop */
float   encoded_motor_get_speed(const xrp_encoded_motor_t *m);        /* wheel RPM */
float   encoded_motor_get_position(xrp_encoded_motor_t *m);           /* wheel revs */
int32_t encoded_motor_get_position_counts(xrp_encoded_motor_t *m);
void    encoded_motor_reset_encoder_position(xrp_encoded_motor_t *m);
void    encoded_motor_brake(xrp_encoded_motor_t *m);
void    encoded_motor_coast(xrp_encoded_motor_t *m);

/* Control-thread hook: measure speed and, if enabled, run the speed loop. */
void    encoded_motor_update(xrp_encoded_motor_t *m, float dt_s);

#endif /* XRP_ENCODED_MOTOR_H */
