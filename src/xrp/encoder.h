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
 * encoder.h — quadrature encoder decoded by a PIO state machine.
 *
 * The PIO program (quadrature.pio) counts every edge on A and B (x4
 * decoding) in hardware, so no counts are lost while interrupts are off
 * (for example during a flash write).  All encoders share one copy of the
 * program in whichever PIO block the CYW43 WiFi driver left free.
 */

#ifndef XRP_ENCODER_H
#define XRP_ENCODER_H

#include <stdbool.h>
#include <stdint.h>

typedef struct {
    void    *pio;           /* PIO instance (opaque to apps) */
    uint32_t sm;
    bool     flip;
    bool     ok;
    int32_t  zero;          /* raw count at last reset */
    int32_t  last_raw;
} xrp_encoder_t;

/* pin_a is the A channel; B must be pin_a + 1. */
bool    encoder_init(xrp_encoder_t *e, uint32_t pin_a, bool flip);
int32_t encoder_get_counts(xrp_encoder_t *e);
int32_t encoder_get_raw(xrp_encoder_t *e);      /* never reset; for speed */
float   encoder_get_revs(xrp_encoder_t *e);     /* wheel revolutions */
void    encoder_reset(xrp_encoder_t *e);

#endif /* XRP_ENCODER_H */
