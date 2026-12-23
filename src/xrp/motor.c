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
 * motor.c — one motor: DRV8835 PHASE/ENABLE (Beta) or DRV8411A (RP2350).
 */

#include "xrp/motor.h"
#include "xrp/xrp_board.h"
#include "kernel/panic.h"

#include "hardware/clocks.h"
#include "hardware/gpio.h"
#include "hardware/pwm.h"

/* The two inputs of a motor are an even pin and the next one, so they are
 * channels A and B of one PWM slice. */
void motor_init(xrp_motor_t *m, uint32_t in1_pin, uint32_t in2_pin, bool flip)
{
    m->in1_pin = (uint8_t)in1_pin;
    m->in2_pin = (uint8_t)in2_pin;
    m->flip    = flip;
    m->effort  = 0.0f;

    /* PWM at XRP_MOTOR_PWM_HZ with divider 1: wrap = clk_sys / f - 1. */
    uint32_t wrap = clock_get_hz(clk_sys) / XRP_MOTOR_PWM_HZ - 1u;
    if (wrap > 65535u) { wrap = 65535u; }
    m->wrap = (uint16_t)wrap;

    uint slice = pwm_gpio_to_slice_num(in2_pin);
    pwm_config cfg = pwm_get_default_config();
    pwm_config_set_clkdiv(&cfg, 1.0f);
    pwm_config_set_wrap(&cfg, m->wrap);
    pwm_init(slice, &cfg, false);
#if XRP_MOTOR_DUAL_PWM
    pwm_set_both_levels(slice, (uint16_t)(m->wrap + 1u), (uint16_t)(m->wrap + 1u));
    gpio_set_function(in1_pin, GPIO_FUNC_PWM);
#else
    gpio_init(in1_pin);
    gpio_set_dir(in1_pin, GPIO_OUT);
    gpio_put(in1_pin, 0);
    pwm_set_gpio_level(in2_pin, 0);
#endif
    gpio_set_function(in2_pin, GPIO_FUNC_PWM);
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
    uint16_t top   = (uint16_t)(m->wrap + 1u);              /* 100% */
    uint16_t level = (uint16_t)(mag * (float)top + 0.5f);

#if XRP_MOTOR_DUAL_PWM
    /* Hold the driving input high and pull the other low for `mag` of each
     * period.  The motor brakes for the rest, as in the Beta's PHASE/ENABLE
     * mode, so one set of speed constants can fit both; effort 0 is a full
     * brake.  Forward drives IN2, as XRPLib does. */
    uint16_t low = (uint16_t)(top - level);
    pwm_set_both_levels(pwm_gpio_to_slice_num(m->in2_pin),
                        reverse ? top : low, reverse ? low : top);
#else
    gpio_put(m->in1_pin, reverse ? 1 : 0);
    pwm_set_gpio_level(m->in2_pin, level);
#endif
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
#if XRP_MOTOR_DUAL_PWM
    m->effort = 0.0f;
    pwm_set_both_levels(pwm_gpio_to_slice_num(m->in2_pin), 0u, 0u);
#else
    /* PHASE/ENABLE mode has no coast state (see motor.h). */
    motor_set_effort(m, 0.0f);
#endif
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
    /* Both boards brake: ENABLE low on the Beta, both inputs high on the RP2350. */
    static const uint8_t pins[] = {
        XRP_PIN_MOTOR_L_IN2, XRP_PIN_MOTOR_R_IN2,
        XRP_PIN_MOTOR_3_IN2, XRP_PIN_MOTOR_4_IN2,
#if XRP_MOTOR_DUAL_PWM
        XRP_PIN_MOTOR_L_IN1, XRP_PIN_MOTOR_R_IN1,
        XRP_PIN_MOTOR_3_IN1, XRP_PIN_MOTOR_4_IN1,
#endif
    };
    for (uint32_t i = 0u; i < sizeof(pins); i++) {
        gpio_put(pins[i], XRP_MOTOR_DUAL_PWM);
        gpio_set_dir(pins[i], GPIO_OUT);
        gpio_set_function(pins[i], GPIO_FUNC_SIO);
    }
}
