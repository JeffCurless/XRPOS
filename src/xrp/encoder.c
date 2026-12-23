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
 * encoder.c — PIO quadrature encoders.
 *
 * quadrature.pio must load at offset 0 (it dispatches with `mov pc, isr`).
 * On the Pico W the CYW43 WiFi driver has already claimed a state machine
 * and loaded its SPI program into one PIO block by the time xrp_init()
 * runs, so the first encoder picks whichever block can still take the
 * program at offset 0 and has four free state machines; the rest share it.
 */

#include "xrp/encoder.h"
#include "xrp/xrp_board.h"

#include "hardware/gpio.h"
#include "hardware/pio.h"
#include "quadrature.pio.h"

static PIO  s_pio     = NULL;
static bool s_tried   = false;

#define ENCODERS_PER_BLOCK 4u

static bool block_has_free_sms(PIO pio, uint32_t n)
{
    uint32_t free_sms = 0u;
    for (uint sm = 0; sm < 4u; sm++) {
        if (!pio_sm_is_claimed(pio, sm)) { free_sms++; }
    }
    return free_sms >= n;
}

static bool load_program(void)
{
    if (s_tried) { return s_pio != NULL; }
    s_tried = true;

    for (uint i = 0; i < NUM_PIOS; i++) {
        PIO block = pio_get_instance(i);
#if PICO_PIO_USE_GPIO_BASE
        /* A block sees GPIO 0-31 or 16-47; the encoders need the first. */
        if (pio_get_gpio_base(block) != 0u) { continue; }
#endif
        if (pio_can_add_program(block, &quadrature_program) &&
            block_has_free_sms(block, ENCODERS_PER_BLOCK)) {
            pio_add_program(block, &quadrature_program);
            s_pio = block;
            return true;
        }
    }
    return false;
}

bool encoder_init(xrp_encoder_t *e, uint32_t pin_a, bool flip)
{
    e->ok       = false;
    e->flip     = flip;
    e->zero     = 0;
    e->last_raw = 0;
    e->pio      = NULL;

    if (!load_program()) { return false; }

    int sm = pio_claim_unused_sm(s_pio, false);
    if (sm < 0) { return false; }

    for (uint32_t p = pin_a; p <= pin_a + 1u; p++) {
        gpio_init(p);
        gpio_set_dir(p, GPIO_IN);
        gpio_pull_up(p);
    }

    pio_sm_config c = quadrature_program_get_default_config(0);
    sm_config_set_in_pins(&c, pin_a);
    sm_config_set_in_shift(&c, false, false, 32);   /* left, no autopush */
    sm_config_set_out_shift(&c, true, false, 32);   /* right, no autopull */
    sm_config_set_clkdiv(&c, 1.0f);

    pio_sm_init(s_pio, (uint)sm, quadrature_offset_update, &c);

    /* Seed OSR with the current pins (no spurious first count), X = 0. */
    pio_sm_exec(s_pio, (uint)sm, pio_encode_in(pio_pins, 2));
    pio_sm_exec(s_pio, (uint)sm, pio_encode_mov(pio_osr, pio_isr));
    pio_sm_exec(s_pio, (uint)sm, pio_encode_set(pio_x, 0));
    pio_sm_exec(s_pio, (uint)sm, pio_encode_jmp(quadrature_offset_update));
    pio_sm_set_enabled(s_pio, (uint)sm, true);

    e->pio = s_pio;
    e->sm  = (uint32_t)sm;
    e->ok  = true;
    return true;
}

/* read_raw — newest count from the state machine.
 *
 * The SM pushes (non-blocking) on every pass, every few clock cycles, so
 * the 4-deep RX FIFO is always full of values from when it last filled.
 * Never "drain until empty": the PIO refills faster than the CPU reads,
 * so that loop never ends.  Instead read 5 entries, like XRPLib: the 4
 * stale ones, then one the SM pushed after we started reading. */
static int32_t read_raw(xrp_encoder_t *e)
{
    if (!e->ok) { return e->last_raw; }
    PIO pio = (PIO)e->pio;

    uint32_t v = 0u;
    for (int i = 0; i < 5; i++) {
        uint32_t start = xrp_time_us();
        while (pio_sm_is_rx_fifo_empty(pio, e->sm)) {
            if (xrp_time_us() - start > 100u) { return e->last_raw; }
        }
        v = pio_sm_get(pio, e->sm);
    }
    int32_t raw = (int32_t)v;
    if (e->flip) { raw = -raw; }
    e->last_raw = raw;
    return raw;
}

int32_t encoder_get_raw(xrp_encoder_t *e)
{
    return read_raw(e);
}

int32_t encoder_get_counts(xrp_encoder_t *e)
{
    return read_raw(e) - e->zero;
}

float encoder_get_revs(xrp_encoder_t *e)
{
    return (float)encoder_get_counts(e) / XRP_ENC_COUNTS_PER_WHEEL_REV;
}

void encoder_reset(xrp_encoder_t *e)
{
    e->zero = read_raw(e);
}
