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
 * rangefinder.h — HC-SR04 ultrasonic distance sensor (forward facing).
 *
 * The echo pulse is timed by a GPIO edge interrupt, so the calling thread
 * sleeps while it waits.  Readings are spaced at least
 * XRP_RANGE_MIN_INTERVAL_MS apart (the HC-SR04 needs time for echoes to
 * die away); calling faster returns the cached reading.
 */

#ifndef XRP_RANGEFINDER_H
#define XRP_RANGEFINDER_H

#include <stdbool.h>
#include <stdint.h>

#define XRP_RANGE_TIMEOUT_US        30000u   /* ~5 m round trip */
#define XRP_RANGE_MIN_INTERVAL_MS      60u
#define XRP_RANGE_NONE              (-1.0f)

void  rangefinder_init(void);
/* rangefinder_distance_cm — cm to the nearest object, or XRP_RANGE_NONE
 *                           (negative) when nothing echoed back in time. */
float rangefinder_distance_cm(void);

/* rangefinder_poll_us — diagnostic: trigger and time the echo by polling
 *                       the pin (no interrupt).  Returns the pulse width in
 *                       us, 0 if the echo never rose, or -1 if it rose but
 *                       never fell within the timeout.  Busy-waits ~30 ms. */
int32_t rangefinder_poll_us(void);
/* rangefinder_irq_count — echo edges seen by the interrupt (diagnostic). */
uint32_t rangefinder_irq_count(bool rise);
bool     rangefinder_echo_level(void);   /* current echo pin level */

#endif /* XRP_RANGEFINDER_H */
