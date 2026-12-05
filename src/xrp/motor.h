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
 * motor.h — one DRV8835 H-bridge channel in PHASE/ENABLE mode.
 *
 * PHASE (plain GPIO) selects direction; ENABLE carries the PWM duty.
 * Effort is -1.0 .. +1.0, positive = robot forward after the flip is applied.
 *
 * Note: in PHASE/ENABLE mode the DRV8835 brakes (both low-side FETs on) when
 * ENABLE is low; there is no coast state, so motor_coast() == motor_brake().
 */

#ifndef XRP_MOTOR_H
#define XRP_MOTOR_H

#include <stdbool.h>
#include <stdint.h>

typedef struct {
    uint8_t  phase_pin;
    uint8_t  enable_pin;
    bool     flip;
    uint16_t wrap;
    volatile float effort;
} xrp_motor_t;

void  motor_init(xrp_motor_t *m, uint32_t phase_pin, uint32_t enable_pin, bool flip);
void  motor_set_effort(xrp_motor_t *m, float effort);
float motor_get_effort(const xrp_motor_t *m);
void  motor_brake(xrp_motor_t *m);
void  motor_coast(xrp_motor_t *m);

#endif /* XRP_MOTOR_H */
