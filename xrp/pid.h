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
 * pid.h — generic PID controller (no hardware dependencies).
 *
 * Mirrors XRPLib's PID: output = kp*e + ki*integral(e) + kd*de/dt, clamped
 * to [-max_output, max_output].  A non-zero min_output lifts small outputs
 * to that magnitude (to overcome static friction) while the error is still
 * outside tolerance and the output pushes towards the target.  pid_is_done() is true once |error| <= tolerance for
 * tolerance_count consecutive updates.
 */

#ifndef XRP_PID_H
#define XRP_PID_H

#include <stdbool.h>

typedef struct {
    float kp, ki, kd;
    float min_output;       /* 0 = off */
    float max_output;       /* magnitude clamp */
    float max_integral;     /* magnitude clamp on the integral term's sum */
    float tolerance;        /* |error| that counts as "on target" */
    int   tolerance_count;  /* consecutive in-tolerance updates for done */

    /* state */
    float integral;
    float prev_error;
    int   in_tol;
    bool  first;
} xrp_pid_t;

void  pid_init(xrp_pid_t *p, float kp, float ki, float kd);
void  pid_reset(xrp_pid_t *p);
float pid_update(xrp_pid_t *p, float error, float dt_s);
bool  pid_is_done(const xrp_pid_t *p);

#endif /* XRP_PID_H */
