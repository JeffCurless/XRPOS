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
 * reflectance.c — two-channel analog IR line sensor.
 */

#include "xrp/reflectance.h"
#include "xrp/xrp_board.h"

#include "hardware/adc.h"

typedef struct {
    uint16_t white;
    uint16_t black;
} cal_t;

static cal_t s_cal_l = { 0u, 0u };
static cal_t s_cal_r = { 0u, 0u };

void reflectance_init(void)
{
    adc_gpio_init(XRP_PIN_LINE_L);
    adc_gpio_init(XRP_PIN_LINE_R);
}

uint16_t reflectance_get_left_raw(void)
{
    xrp_init();
    return xrp_adc_read(XRP_ADC_LINE_L);
}

uint16_t reflectance_get_right_raw(void)
{
    xrp_init();
    return xrp_adc_read(XRP_ADC_LINE_R);
}

static float scale(uint16_t raw, const cal_t *c)
{
    if (c->black == c->white) {
        return (float)raw / 4095.0f;
    }
    float v = ((float)raw - (float)c->white) / ((float)c->black - (float)c->white);
    if (v < 0.0f) { v = 0.0f; }
    if (v > 1.0f) { v = 1.0f; }
    return v;
}

float reflectance_get_left(void)
{
    return scale(reflectance_get_left_raw(), &s_cal_l);
}

float reflectance_get_right(void)
{
    return scale(reflectance_get_right_raw(), &s_cal_r);
}

void reflectance_set_calibration(uint16_t l_white, uint16_t l_black,
                                 uint16_t r_white, uint16_t r_black)
{
    s_cal_l.white = l_white;
    s_cal_l.black = l_black;
    s_cal_r.white = r_white;
    s_cal_r.black = r_black;
}
