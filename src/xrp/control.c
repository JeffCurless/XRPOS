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
 * control.c — the xrp-ctl thread.  Runs in the picoOS kernel process at
 * XRP_CONTROL_PRIORITY (1, just below the kernel's own priority-0 work).
 */

#include "xrp/xrp.h"
#include "kernel/syscall.h"
#include "kernel/task.h"

static volatile uint32_t s_last_feed_ms;
static volatile uint32_t s_loops;
static volatile uint32_t s_trips;
static volatile uint32_t s_max_period_us;
static bool              s_started;

void xrp_feed(void)
{
    s_last_feed_ms = xrp_time_ms();
}

uint32_t control_loop_count(void)     { return s_loops; }
uint32_t control_watchdog_trips(void) { return s_trips; }
uint32_t control_max_period_us(void)  { return s_max_period_us; }

void control_reset_stats(void)
{
    s_max_period_us = 0u;
    s_trips         = 0u;
}

static xrp_encoded_motor_t *const s_motors[] = {
    &xrp_left_motor, &xrp_right_motor, &xrp_motor3, &xrp_motor4,
};
#define N_MOTORS (sizeof(s_motors) / sizeof(s_motors[0]))

static bool any_motor_active(void)
{
    for (uint32_t i = 0; i < N_MOTORS; i++) {
        if (s_motors[i]->speed_ctl ||
            encoded_motor_get_effort(s_motors[i]) != 0.0f) {
            return true;
        }
    }
    return false;
}

static void control_thread(void *arg)
{
    (void)arg;
    uint32_t prev = xrp_time_us();

    for (;;) {
        sys_sleep(XRP_CONTROL_PERIOD_MS);

        uint32_t now = xrp_time_us();
        uint32_t period = now - prev;
        prev = now;
        if (s_loops > 2u && period > s_max_period_us) { s_max_period_us = period; }
        float dt = (float)period * 1.0e-6f;

        for (uint32_t i = 0; i < N_MOTORS; i++) {
            encoded_motor_update(s_motors[i], dt);
        }
        imu_update(dt);

        if (any_motor_active() &&
            xrp_time_ms() - s_last_feed_ms > XRP_WATCHDOG_MS) {
            xrp_stop_all();
            s_trips++;
        }
        s_loops++;
    }
}

bool control_start(void)
{
    if (s_started) { return true; }
    xrp_feed();
    tcb_t *t = task_create_thread(task_get_kernel_proc(), "xrp-ctl",
                                  control_thread, NULL,
                                  XRP_CONTROL_PRIORITY, XRP_CONTROL_STACK);
    s_started = (t != NULL);
    return s_started;
}
