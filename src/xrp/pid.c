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
 * pid.c — generic PID controller.  Pure C: no SDK or picoOS calls, so it
 * can be unit-tested on the host later.
 */

#include "xrp/pid.h"

static float clampf(float v, float lim)
{
    if (v >  lim) { return  lim; }
    if (v < -lim) { return -lim; }
    return v;
}

void pid_init(xrp_pid_t *p, float kp, float ki, float kd)
{
    p->kp              = kp;
    p->ki              = ki;
    p->kd              = kd;
    p->min_output      = 0.0f;
    p->max_output      = 1.0f;
    p->max_integral    = 1.0e9f;
    p->tolerance       = 0.0f;
    p->tolerance_count = 1;
    pid_reset(p);
}

void pid_reset(xrp_pid_t *p)
{
    p->integral   = 0.0f;
    p->prev_error = 0.0f;
    p->in_tol     = 0;
    p->first      = true;
}

float pid_update(xrp_pid_t *p, float error, float dt_s)
{
    if (dt_s <= 0.0f) { dt_s = 0.001f; }

    p->integral = clampf(p->integral + error * dt_s, p->max_integral);

    float deriv = p->first ? 0.0f : (error - p->prev_error) / dt_s;
    p->first      = false;
    p->prev_error = error;

    float out = p->kp * error + p->ki * p->integral + p->kd * deriv;
    out = clampf(out, p->max_output);

    float aerr = (error < 0.0f) ? -error : error;
    if (aerr <= p->tolerance) {
        if (p->in_tol < 1000000) { p->in_tol++; }
    } else {
        p->in_tol = 0;
        /* Lift tiny outputs over static friction while still off target.
         * Only towards the target: lifting the derivative's gentle braking
         * too would make the output jump between +min and -min. */
        if (p->min_output > 0.0f) {
            if (error > 0.0f && out > 0.0f && out <  p->min_output) { out =  p->min_output; }
            if (error < 0.0f && out < 0.0f && out > -p->min_output) { out = -p->min_output; }
        }
    }
    return out;
}

bool pid_is_done(const xrp_pid_t *p)
{
    return p->in_tol >= p->tolerance_count;
}
