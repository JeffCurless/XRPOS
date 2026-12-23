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
 * servo.c — 50 Hz servo PWM.  Each servo's PWM slice runs with a 1 us tick
 * and a 20 ms period.  On the Beta both pins share one slice.
 */

#include "xrp/servo.h"
#include "xrp/xrp_board.h"

#include "hardware/clocks.h"
#include "hardware/gpio.h"
#include "hardware/pwm.h"

static const uint32_t s_pins[XRP_SERVO_COUNT] = { XRP_PIN_SERVO_1, XRP_PIN_SERVO_2 };
static float s_angle[XRP_SERVO_COUNT] = { -1.0f, -1.0f };

void servo_init(void)
{
    /* 1 MHz PWM counter: divider = clk_sys / 1 MHz (125 at 125 MHz). */
    float div = (float)clock_get_hz(clk_sys) / 1000000.0f;

    for (uint32_t i = 0; i < XRP_SERVO_COUNT; i++) {
        uint32_t pin = s_pins[i];
        uint slice = pwm_gpio_to_slice_num(pin);
        pwm_config cfg = pwm_get_default_config();
        pwm_config_set_clkdiv(&cfg, div);
        pwm_config_set_wrap(&cfg, 20000u - 1u);      /* 20 ms = 50 Hz */
        pwm_init(slice, &cfg, false);
        pwm_set_gpio_level(pin, 0);                  /* no pulses = limp */
        gpio_set_function(pin, GPIO_FUNC_PWM);
        pwm_set_enabled(slice, true);
    }
}

void servo_set_pulse_us(xrp_servo_id_t id, uint32_t us)
{
    xrp_init();
    if ((uint32_t)id >= XRP_SERVO_COUNT) { return; }
    if (us < XRP_SERVO_MIN_US) { us = XRP_SERVO_MIN_US; }
    if (us > XRP_SERVO_MAX_US) { us = XRP_SERVO_MAX_US; }
    pwm_set_gpio_level(s_pins[id], (uint16_t)us);
    s_angle[id] = (float)(us - XRP_SERVO_MIN_US) / 10.0f;
}

void servo_set_angle(xrp_servo_id_t id, float degrees)
{
    if (degrees < 0.0f)             { degrees = 0.0f; }
    if (degrees > XRP_SERVO_MAX_DEG) { degrees = XRP_SERVO_MAX_DEG; }
    servo_set_pulse_us(id, XRP_SERVO_MIN_US + (uint32_t)(degrees * 10.0f + 0.5f));
}

float servo_get_angle(xrp_servo_id_t id)
{
    if ((uint32_t)id >= XRP_SERVO_COUNT) { return -1.0f; }
    return s_angle[id];
}

void servo_free(xrp_servo_id_t id)
{
    xrp_init();
    if ((uint32_t)id >= XRP_SERVO_COUNT) { return; }
    pwm_set_gpio_level(s_pins[id], 0);
    s_angle[id] = -1.0f;
}
