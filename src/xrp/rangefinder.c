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
 * rangefinder.c — HC-SR04 driver.
 *
 * Echo edges are timestamped by a raw GPIO interrupt handler (shared
 * IO_IRQ_BANK0 handler chain, so it never displaces anyone else's GPIO
 * callback).  The handler and IRQ enables are installed with interrupts
 * off, so the picoOS scheduler cannot migrate the thread between the
 * per-core enable calls.
 */

#include "xrp/rangefinder.h"
#include "xrp/xrp_board.h"
#include "kernel/syscall.h"
#include "kernel/sync.h"

#include "hardware/gpio.h"
#include "hardware/irq.h"
#include "hardware/sync.h"
#include "pico/time.h"

static volatile uint32_t s_rise_us;
static volatile uint32_t s_pulse_us;
static volatile bool     s_have_rise;
static volatile bool     s_done;
static volatile uint32_t s_n_rise, s_n_fall;

static kmutex_t s_lock;
static float    s_last_cm   = XRP_RANGE_NONE;
static uint32_t s_last_ms   = 0u;
static bool     s_have_last = false;

static void echo_irq(void)
{
    uint32_t ev = gpio_get_irq_event_mask(XRP_PIN_RANGE_ECHO);
    if (ev == 0u) { return; }
    gpio_acknowledge_irq(XRP_PIN_RANGE_ECHO, ev);
    uint32_t t = time_us_32();

    if (ev & GPIO_IRQ_EDGE_RISE) { s_n_rise++; }
    if (ev & GPIO_IRQ_EDGE_FALL) { s_n_fall++; }
    if (ev & GPIO_IRQ_EDGE_RISE) {
        s_rise_us   = t;
        s_have_rise = true;
    }
    if ((ev & GPIO_IRQ_EDGE_FALL) && s_have_rise && !s_done) {
        s_pulse_us = t - s_rise_us;
        s_done     = true;
    }
}

void rangefinder_init(void)
{
    kmutex_init(&s_lock);

    gpio_init(XRP_PIN_RANGE_TRIGGER);
    gpio_set_dir(XRP_PIN_RANGE_TRIGGER, GPIO_OUT);
    gpio_put(XRP_PIN_RANGE_TRIGGER, 0);

    gpio_init(XRP_PIN_RANGE_ECHO);
    gpio_set_dir(XRP_PIN_RANGE_ECHO, GPIO_IN);
    gpio_pull_down(XRP_PIN_RANGE_ECHO);

    uint32_t irq = save_and_disable_interrupts();
    gpio_add_raw_irq_handler(XRP_PIN_RANGE_ECHO, echo_irq);
    gpio_set_irq_enabled(XRP_PIN_RANGE_ECHO,
                         GPIO_IRQ_EDGE_RISE | GPIO_IRQ_EDGE_FALL, true);
    irq_set_enabled(IO_IRQ_BANK0, true);
    restore_interrupts(irq);
}

float rangefinder_distance_cm(void)
{
    xrp_init();
    kmutex_lock(&s_lock);

    uint32_t now_ms = xrp_time_ms();
    if (s_have_last && now_ms - s_last_ms < XRP_RANGE_MIN_INTERVAL_MS) {
        float cached = s_last_cm;
        kmutex_unlock(&s_lock);
        return cached;
    }

    s_have_rise = false;
    s_done      = false;

    gpio_put(XRP_PIN_RANGE_TRIGGER, 0);
    busy_wait_us_32(5);
    gpio_put(XRP_PIN_RANGE_TRIGGER, 1);
    busy_wait_us_32(10);
    gpio_put(XRP_PIN_RANGE_TRIGGER, 0);

    /* The echo starts ~0.5 ms after the trigger and lasts up to the
     * timeout; sleep in 1 ms steps so other threads run meanwhile. */
    uint32_t start = xrp_time_us();
    while (!s_done && xrp_time_us() - start < XRP_RANGE_TIMEOUT_US + 2000u) {
        sys_sleep(1);
    }

    float cm = XRP_RANGE_NONE;
    if (s_done && s_pulse_us > 0u && s_pulse_us < XRP_RANGE_TIMEOUT_US) {
        cm = ((float)s_pulse_us / 2.0f) / 29.1f;
    }

    s_last_cm   = cm;
    s_last_ms   = xrp_time_ms();
    s_have_last = true;
    kmutex_unlock(&s_lock);
    return cm;
}

int32_t rangefinder_poll_us(void)
{
    xrp_init();
    kmutex_lock(&s_lock);
    gpio_put(XRP_PIN_RANGE_TRIGGER, 0);
    busy_wait_us_32(5);
    gpio_put(XRP_PIN_RANGE_TRIGGER, 1);
    busy_wait_us_32(10);
    gpio_put(XRP_PIN_RANGE_TRIGGER, 0);

    int32_t result = 0;
    uint32_t t0 = time_us_32();
    while (!gpio_get(XRP_PIN_RANGE_ECHO)) {
        if (time_us_32() - t0 > XRP_RANGE_TIMEOUT_US) { goto out; }
    }
    uint32_t rise = time_us_32();
    result = -1;
    while (gpio_get(XRP_PIN_RANGE_ECHO)) {
        if (time_us_32() - rise > XRP_RANGE_TIMEOUT_US) { goto out; }
    }
    result = (int32_t)(time_us_32() - rise);
out:
    kmutex_unlock(&s_lock);
    return result;
}

uint32_t rangefinder_irq_count(bool rise)
{
    return rise ? s_n_rise : s_n_fall;
}

bool rangefinder_echo_level(void)
{
    xrp_init();
    return gpio_get(XRP_PIN_RANGE_ECHO);
}
