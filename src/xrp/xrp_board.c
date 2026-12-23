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
 * xrp_board.c — XRP library start-up, default instances, button, LED,
 *               battery, shared ADC and time base.
 *
 * Start-up is lazy: xrp_init() runs on the first call into the library
 * (from an app or the `xrp` shell command), after picoOS has booted and
 * the CYW43 driver has taken its PIO state machine.
 */

#include "xrp/xrp.h"
#include "kernel/syscall.h"
#include "kernel/wifi.h"
#include "shell/shell.h"

#include "hardware/adc.h"
#include "hardware/gpio.h"
#include "hardware/sync.h"
#include "pico/cyw43_arch.h"
#include "pico/time.h"

xrp_encoded_motor_t xrp_left_motor;
xrp_encoded_motor_t xrp_right_motor;
xrp_encoded_motor_t xrp_motor3;
xrp_encoded_motor_t xrp_motor4;

/* Init state: 0 = not started, 1 = in progress, 2 = ready. */
static volatile uint32_t s_state = 0u;

/* Short critical sections (init flag, ADC mux, motor output) use one of the SDK's
 * *striped* hardware spinlocks, which are shared by design, so XRPOS does
 * not consume any of the 8 scarce claim-free locks picoOS budgets for. */
static spin_lock_t *lib_lock(void)
{
    return spin_lock_instance(PICO_SPINLOCK_ID_STRIPED_FIRST);
}

uint32_t xrp_lock(void)
{
    return spin_lock_blocking(lib_lock());
}

void xrp_unlock(uint32_t irq)
{
    spin_unlock(lib_lock(), irq);
}

/* Start-up trace: prints each init step and pauses so USB flushes it. */
#ifndef XRP_TRACE_INIT
#define XRP_TRACE_INIT 0
#endif
#if XRP_TRACE_INIT
#define TRACE(msg) do { shell_print("[xrp] %s\r\n", msg); sys_sleep(30); } while (0)
#else
#define TRACE(msg) do { } while (0)
#endif

uint32_t xrp_time_us(void)
{
    return time_us_32();
}

uint32_t xrp_time_ms(void)
{
    return to_ms_since_boot(get_absolute_time());
}

uint16_t xrp_adc_read(uint32_t channel)
{
    uint32_t irq = xrp_lock();
    adc_select_input(channel);
    uint16_t v = adc_read();
    xrp_unlock(irq);
    return v;
}

bool xrp_is_initialised(void)
{
    return s_state == 2u;
}

void xrp_init(void)
{
    if (s_state == 2u) { return; }

    uint32_t irq = xrp_lock();
    bool mine = (s_state == 0u);
    if (mine) { s_state = 1u; }
    xrp_unlock(irq);

    if (!mine) {
        /* Another thread is initialising: wait for it. */
        while (s_state != 2u) { sys_sleep(5); }
        return;
    }

    TRACE("board");
    gpio_init(XRP_PIN_BUTTON);
    gpio_set_dir(XRP_PIN_BUTTON, GPIO_IN);
    gpio_pull_up(XRP_PIN_BUTTON);

    adc_init();
    adc_gpio_init(XRP_PIN_VIN_MEASURE);

    TRACE("motors");
    /* Motors + encoders (motors start braked: ENABLE low). */
    encoded_motor_init(&xrp_left_motor,  "left",
                       XRP_PIN_MOTOR_L_PHASE, XRP_PIN_MOTOR_L_ENABLE,
                       XRP_PIN_ENC_L_A, XRP_MOTOR_L_FLIP);
    TRACE("right");
    encoded_motor_init(&xrp_right_motor, "right",
                       XRP_PIN_MOTOR_R_PHASE, XRP_PIN_MOTOR_R_ENABLE,
                       XRP_PIN_ENC_R_A, XRP_MOTOR_R_FLIP);
    TRACE("m3");
    encoded_motor_init(&xrp_motor3, "m3",
                       XRP_PIN_MOTOR_3_PHASE, XRP_PIN_MOTOR_3_ENABLE,
                       XRP_PIN_ENC_3_A, XRP_MOTOR_3_FLIP);
    TRACE("m4");
    encoded_motor_init(&xrp_motor4, "m4",
                       XRP_PIN_MOTOR_4_PHASE, XRP_PIN_MOTOR_4_ENABLE,
                       XRP_PIN_ENC_4_A, XRP_MOTOR_4_FLIP);

    /* Sensors and servos */
    TRACE("line");
    reflectance_init();
    TRACE("range");
    rangefinder_init();
    TRACE("servo");
    servo_init();
    TRACE("imu");
    if (imu_init()) {
        TRACE("imu cal");
        (void)imu_calibrate(1000u);   /* robot must be still */
    }

    s_state = 2u;    /* the control thread calls back into the library */
    TRACE("control");
    (void)control_start();
    TRACE("ready");
}

static volatile uint32_t s_stop_count;

uint32_t xrp_stop_count(void)
{
    return s_stop_count;
}

void xrp_request_stop(void)
{
    /* Count first: a move that sees the old count and then sets an effort
     * sees the new one 10 ms later and stops. */
    s_stop_count = s_stop_count + 1u;
    if (xrp_is_initialised()) { xrp_stop_all(); }
}

void xrp_stop_all(void)
{
    encoded_motor_set_effort(&xrp_left_motor,  0.0f);
    encoded_motor_set_effort(&xrp_right_motor, 0.0f);
    encoded_motor_set_effort(&xrp_motor3,      0.0f);
    encoded_motor_set_effort(&xrp_motor4,      0.0f);
}

bool board_is_button_pressed(void)
{
    xrp_init();
    return !gpio_get(XRP_PIN_BUTTON);
}

bool board_button_peek(void)
{
    static volatile bool s_ready;
    if (!s_ready) {
        /* The same set-up xrp_init() does; doing it twice is harmless. */
        gpio_init(XRP_PIN_BUTTON);
        gpio_set_dir(XRP_PIN_BUTTON, GPIO_IN);
        gpio_pull_up(XRP_PIN_BUTTON);
        busy_wait_us_32(10);        /* let the pull-up charge the line */
        s_ready = true;
    }
    return !gpio_get(XRP_PIN_BUTTON);
}

bool board_wait_for_button(uint32_t timeout_ms)
{
    xrp_init();
    uint32_t start = xrp_time_ms();
    while (!board_is_button_pressed()) {
        if (timeout_ms != 0u && xrp_time_ms() - start > timeout_ms) { return false; }
        sys_sleep(10);
    }
    sys_sleep(20);   /* debounce */
    while (board_is_button_pressed()) {
        sys_sleep(10);
    }
    sys_sleep(20);
    return true;
}

void board_led_set(bool on)
{
    /* The Pico W LED hangs off the CYW43 WiFi chip.  picoOS requires CYW43
     * calls to go through wifi_lwip_begin/end (see kernel/wifi.h). */
    wifi_lwip_begin();
    cyw43_arch_gpio_put(CYW43_WL_GPIO_LED_PIN, on);
    wifi_lwip_end();
}

void board_led_blink(uint32_t times, uint32_t period_ms)
{
    for (uint32_t i = 0; i < times; i++) {
        board_led_set(true);
        sys_sleep(period_ms / 2u);
        board_led_set(false);
        sys_sleep(period_ms / 2u);
    }
}

float board_get_battery_voltage(void)
{
    xrp_init();
    return (float)xrp_adc_read(XRP_ADC_VIN) * XRP_VIN_FULL_SCALE_V / 4096.0f;
}

bool board_are_motors_powered(void)
{
    return board_get_battery_voltage() > XRP_VIN_MOTORS_MIN_V;
}
