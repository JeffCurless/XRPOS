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
 * reflectance.h — two-channel IR reflectance (line) sensor, pointing down.
 *
 * Values are 0.0 (white / bright) .. 1.0 (black / dark), as in XRPLib.
 * Optional calibration stretches each channel's observed white..black range
 * to 0..1 so the two channels read alike.
 */

#ifndef XRP_REFLECTANCE_H
#define XRP_REFLECTANCE_H

#include <stdint.h>

void     reflectance_init(void);
float    reflectance_get_left(void);
float    reflectance_get_right(void);
uint16_t reflectance_get_left_raw(void);    /* 12-bit ADC */
uint16_t reflectance_get_right_raw(void);

/* reflectance_set_calibration — raw readings over white and black per side.
 *                               Pass white == black to clear (back to raw/4095). */
void     reflectance_set_calibration(uint16_t l_white, uint16_t l_black,
                                     uint16_t r_white, uint16_t r_black);

#endif /* XRP_REFLECTANCE_H */
