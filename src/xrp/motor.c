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
 * motor.c — DRV8835 PHASE/ENABLE motor channel.
 */

#include "xrp/motor.h"
#include "xrp/xrp_board.h"
#include "kernel/panic.h"

#include "hardware/clocks.h"
#include "hardware/gpio.h"
#include "hardware/pwm.h"

void motor_init(xrp_motor_t *m, uint32_t phase_pin, uint32_t enable_pin, bool flip)
{
    m->phase_pin  = (uint8_t)phase_pin;
    m->enable_pin = (uint8_t)enable_pin;
    m->flip       = flip;
    m->effort     = 0.0f;

    gpio_init(phase_pin);
    gpio_set_dir(phase_pin, GPIO_OUT);
    gpio_put(phase_pin, 0);

    /* PWM at XRP_MOTOR_PWM_HZ with divider 1: wrap = clk_sys / f - 1. */
    uint32_t wrap = clock_get_hz(clk_sys) / XRP_MOTOR_PWM_HZ - 1u;
    if (wrap > 65535u) { wrap = 65535u; }
    m->wrap = (uint16_t)wrap;

    uint slice = pwm_gpio_to_slice_num(enable_pin);
    pwm_config cfg = pwm_get_default_config();
    pwm_config_set_clkdiv(&cfg, 1.0f);
    pwm_config_set_wrap(&cfg, m->wrap);
    pwm_init(slice, &cfg, false);
    pwm_set_gpio_level(enable_pin, 0);
    gpio_set_function(enable_pin, GPIO_FUNC_PWM);
    pwm_set_enabled(slice, true);
}

void motor_set_effort(xrp_motor_t *m, float effort)
{
    if (effort >  1.0f) { effort =  1.0f; }
    if (effort < -1.0f) { effort = -1.0f; }
    m->effort = effort;

    bool reverse = (effort < 0.0f);
    if (m->flip) { reverse = !reverse; }
    float mag = (effort < 0.0f) ? -effort : effort;

    gpio_put(m->phase_pin, reverse ? 1 : 0);
    pwm_set_gpio_level(m->enable_pin,
                       (uint16_t)(mag * (float)(m->wrap + 1u) + 0.5f));
}

float motor_get_effort(const xrp_motor_t *m)
{
    return m->effort;
}

void motor_brake(xrp_motor_t *m)
{
    motor_set_effort(m, 0.0f);
}

void motor_coast(xrp_motor_t *m)
{
    /* PHASE/ENABLE mode has no coast state (see motor.h). */
    motor_set_effort(m, 0.0f);
}

/* panic_hook — called by picoOS when the whole system stops after a crash,
 * before it prints the reason (kernel/panic.h).  The PWM would keep the motors
 * running, and the watchdog in control.c runs no more.
 *
 * Take the ENABLE pins away from the PWM and hold them low, which brakes.  This
 * uses no xrp_motor_t, as memory may be damaged, and works before motor_init().
 * Servos keep their position, as in xrp_stop_all(). */
void panic_hook(void)
{
    static const uint8_t enable_pins[] = {
        XRP_PIN_MOTOR_L_ENABLE, XRP_PIN_MOTOR_R_ENABLE,
        XRP_PIN_MOTOR_3_ENABLE, XRP_PIN_MOTOR_4_ENABLE,
    };
    for (uint32_t i = 0u; i < sizeof(enable_pins); i++) {
        gpio_put(enable_pins[i], 0);
        gpio_set_dir(enable_pins[i], GPIO_OUT);
        gpio_set_function(enable_pins[i], GPIO_FUNC_SIO);
    }
}
