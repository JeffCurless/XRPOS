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
 * motor.h — one H-bridge channel: a DRV8835 in PHASE/ENABLE mode on the Beta,
 *           a DRV8411A with PWM on both inputs on the RP2350 controller.
 *           xrp_board.h says what IN1 and IN2 are on each.
 *
 * Effort is -1.0 .. +1.0, positive = robot forward after the flip is applied.
 * Effort 0 brakes.  The Beta's driver has no coast state in this mode, so
 * there motor_coast() brakes too.
 */

#ifndef XRP_MOTOR_H
#define XRP_MOTOR_H

#include <stdbool.h>
#include <stdint.h>

typedef struct {
    uint8_t  in1_pin;
    uint8_t  in2_pin;
    bool     flip;
    uint16_t wrap;
    volatile float effort;
} xrp_motor_t;

void  motor_init(xrp_motor_t *m, uint32_t in1_pin, uint32_t in2_pin, bool flip);
void  motor_set_effort(xrp_motor_t *m, float effort);
float motor_get_effort(const xrp_motor_t *m);
void  motor_brake(xrp_motor_t *m);
void  motor_coast(xrp_motor_t *m);

#endif /* XRP_MOTOR_H */
