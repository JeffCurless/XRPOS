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
 * encoded_motor.c — motor + encoder + closed-loop speed control.
 */

#include "xrp/encoded_motor.h"
#include "xrp/control.h"
#include "xrp/xrp_board.h"

/* Speed-loop defaults.  TUNE: `run xrptest speed` measures the robot's
 * free-running RPM and prints suggested kS / kV. */
/* Measured on an XRP Beta on blocks at 6.1 V (2026-12-01):
 * 0.15 -> 29, 0.3 -> 68, 0.6 -> 152, 1.0 -> 258 wheel RPM. */
#define DEF_KS         0.05f     /* effort */
#define DEF_KV         0.0037f   /* effort per wheel RPM (~258 RPM at 1.0) */
#define DEF_KP         0.003f    /* effort per RPM of error */
#define DEF_KI         0.01f
#define DEF_KD         0.0f
#define DEF_MAX_I     30.0f      /* RPM*s: caps the I term at 0.3 effort */
#define SPEED_ALPHA    0.3f      /* EMA weight of the newest speed sample */

void encoded_motor_init(xrp_encoded_motor_t *m, const char *name,
                        uint32_t phase_pin, uint32_t enable_pin,
                        uint32_t enc_pin_a, bool flip)
{
    m->name       = name;
    m->kS         = DEF_KS;
    m->kV         = DEF_KV;
    m->speed_ctl  = false;
    m->target_rpm = 0.0f;
    m->rpm        = 0.0f;

    pid_init(&m->speed_pid, DEF_KP, DEF_KI, DEF_KD);
    m->speed_pid.max_integral = DEF_MAX_I;
    m->speed_pid.max_output   = 1.0f;

    motor_init(&m->motor, phase_pin, enable_pin, flip);
    /* The encoder turns with the motor, so it takes the same flip. */
    (void)encoder_init(&m->enc, enc_pin_a, flip);
    m->prev_counts = encoder_get_raw(&m->enc);
}

/* Leave speed control and set the output, as one step: see
 * encoded_motor_update(). */
static void set_open_loop(xrp_encoded_motor_t *m, float effort)
{
    uint32_t irq = xrp_lock();
    m->speed_ctl = false;
    motor_set_effort(&m->motor, effort);
    xrp_unlock(irq);
}

void encoded_motor_set_effort(xrp_encoded_motor_t *m, float effort)
{
    xrp_init();
    set_open_loop(m, effort);
    if (effort != 0.0f) { xrp_feed(); }
}

float encoded_motor_get_effort(const xrp_encoded_motor_t *m)
{
    return motor_get_effort(&m->motor);
}

void encoded_motor_set_speed(xrp_encoded_motor_t *m, float rpm)
{
    xrp_init();
    if (rpm == 0.0f) {
        set_open_loop(m, 0.0f);
        m->target_rpm = 0.0f;
        return;
    }
    if (!m->speed_ctl) { pid_reset(&m->speed_pid); }
    m->target_rpm = rpm;
    m->speed_ctl  = true;
    xrp_feed();
}

float encoded_motor_get_speed(const xrp_encoded_motor_t *m)
{
    return m->rpm;
}

float encoded_motor_get_position(xrp_encoded_motor_t *m)
{
    xrp_init();
    return encoder_get_revs(&m->enc);
}

int32_t encoded_motor_get_position_counts(xrp_encoded_motor_t *m)
{
    xrp_init();
    return encoder_get_counts(&m->enc);
}

void encoded_motor_reset_encoder_position(xrp_encoded_motor_t *m)
{
    xrp_init();
    encoder_reset(&m->enc);
}

void encoded_motor_brake(xrp_encoded_motor_t *m)
{
    encoded_motor_set_effort(m, 0.0f);
}

void encoded_motor_coast(xrp_encoded_motor_t *m)
{
    encoded_motor_set_effort(m, 0.0f);
}

void encoded_motor_update(xrp_encoded_motor_t *m, float dt_s)
{
    if (!m->enc.ok || dt_s <= 0.0f) { return; }

    int32_t now   = encoder_get_raw(&m->enc);
    int32_t delta = now - m->prev_counts;
    m->prev_counts = now;

    float inst = ((float)delta / XRP_ENC_COUNTS_PER_WHEEL_REV) / dt_s * 60.0f;
    m->rpm = m->rpm + SPEED_ALPHA * (inst - m->rpm);

    if (m->speed_ctl) {
        float target = m->target_rpm;
        float ff = m->kV * target + ((target > 0.0f) ? m->kS : -m->kS);
        float fb = pid_update(&m->speed_pid, target - m->rpm, dt_s);

        /* The sums above take a while, and a thread on the other core may have
         * stopped the motor meanwhile.  Look again and write as one step, or
         * the old effort would start it again with nothing left to stop it. */
        uint32_t irq = xrp_lock();
        if (m->speed_ctl) { motor_set_effort(&m->motor, ff + fb); }
        xrp_unlock(irq);
    }
}
