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
 * control.h — the xrp-ctl thread: the robot's real-time heartbeat.
 *
 * Every XRP_CONTROL_PERIOD_MS it measures wheel speed, runs the speed
 * loops of motors in set_speed() mode, and integrates the gyro into yaw.
 *
 * Motor watchdog: if no motion command (set_effort, set_speed, ...) or
 * xrp_feed() arrives for XRP_WATCHDOG_MS while a motor is driven, every
 * motor is stopped.  This catches a killed or hung app.
 */

#ifndef XRP_CONTROL_H
#define XRP_CONTROL_H

#include <stdbool.h>
#include <stdint.h>

#define XRP_CONTROL_PERIOD_MS   10u
#define XRP_CONTROL_PRIORITY     1u
#define XRP_CONTROL_STACK     1536u
#define XRP_WATCHDOG_MS        500u

bool     control_start(void);
void     xrp_feed(void);                 /* refresh the motor watchdog */
uint32_t control_loop_count(void);
uint32_t control_watchdog_trips(void);
uint32_t control_max_period_us(void);    /* worst loop period seen */
void     control_reset_stats(void);

#endif /* XRP_CONTROL_H */
