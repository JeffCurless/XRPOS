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
 * xrp_board.h — pin maps of the two XRP controllers, robot constants, and
 *               board-level services (init, button, LED, battery).
 *
 * Every pin number and physical constant lives here, in one place.
 * Sources (see docs/hardware.md):
 *   - MicroPython ports/rp2/boards/SPARKFUN_XRP_CONTROLLER_BETA/pins.csv
 *     and SPARKFUN_XRP_CONTROLLER/pins.csv
 *   - SparkFun XRP Controller hardware overviews (Beta and RP2350)
 *   - Open-STEM/XRP_MicroPython XRPLib (defaults.py, encoded_motor.py, ...)
 */

#ifndef XRP_BOARD_H
#define XRP_BOARD_H

#include <stdbool.h>
#include <stdint.h>

/* CMakeLists.txt sets XRP_BOARD_RP2350 to 1 for the SparkFun XRP Controller
 * (RP2350) and 0 for the XRP Beta (Pico W). */
#ifndef XRP_BOARD_RP2350
#error "XRP_BOARD_RP2350 is not set: build with CMakeLists.txt"
#endif

/* XRP_BOARD_NAME: the controller this build is for.  `prog info` reports it to
 * XRP Studio.
 *
 * Motors: IN1 and IN2 are the driver's two inputs for one motor.
 *   Beta    DRV8835 in PHASE/ENABLE mode: IN1 = PHASE (direction, plain GPIO),
 *           IN2 = ENABLE (PWM speed; low = brake).
 *   RP2350  DRV8411A: PWM on both.  Both high = brake, both low = coast.
 * Encoders: B = A + 1 (the PIO program reads 2 adjacent pins), and all of them
 * below GPIO 32, so one PIO block can serve them. */
#if XRP_BOARD_RP2350

#define XRP_BOARD_NAME  "SparkFun XRP Controller (RP2350)"

#define XRP_MOTOR_DUAL_PWM        1
#define XRP_PIN_MOTOR_L_IN1      34u
#define XRP_PIN_MOTOR_L_IN2      35u
#define XRP_PIN_MOTOR_R_IN1      32u
#define XRP_PIN_MOTOR_R_IN2      33u
#define XRP_PIN_MOTOR_3_IN1      20u
#define XRP_PIN_MOTOR_3_IN2      21u
#define XRP_PIN_MOTOR_4_IN1      10u
#define XRP_PIN_MOTOR_4_IN2      11u

#define XRP_PIN_ENC_L_A          30u
#define XRP_PIN_ENC_R_A          24u
#define XRP_PIN_ENC_3_A          22u
#define XRP_PIN_ENC_4_A           2u

#define XRP_PIN_SERVO_1           6u
#define XRP_PIN_SERVO_2           9u   /* kit servo (the lever) is on Servo 2 */

#define XRP_PIN_I2C_SDA          38u   /* I2C1: IMU and the Qwiic 1 connector */
#define XRP_PIN_I2C_SCL          39u

#define XRP_PIN_RANGE_TRIGGER     0u
#define XRP_PIN_RANGE_ECHO        1u

#define XRP_PIN_LINE_L           44u   /* the RP2350B's ADC0 is GPIO 40 */
#define XRP_PIN_LINE_R           45u
#define XRP_ADC_LINE_L            4u
#define XRP_ADC_LINE_R            5u

#define XRP_PIN_BUTTON           36u   /* active low, internal pull-up */
#define XRP_PIN_VIN_MEASURE      46u
#define XRP_ADC_VIN               6u

#else /* XRP Beta */

#define XRP_BOARD_NAME  "XRP Beta controller (Pico W)"

#define XRP_MOTOR_DUAL_PWM        0
#define XRP_PIN_MOTOR_L_IN1       6u
#define XRP_PIN_MOTOR_L_IN2       7u
#define XRP_PIN_MOTOR_R_IN1      14u
#define XRP_PIN_MOTOR_R_IN2      15u
#define XRP_PIN_MOTOR_3_IN1       2u
#define XRP_PIN_MOTOR_3_IN2       3u
#define XRP_PIN_MOTOR_4_IN1      10u
#define XRP_PIN_MOTOR_4_IN2      11u

#define XRP_PIN_ENC_L_A           4u
#define XRP_PIN_ENC_R_A          12u
#define XRP_PIN_ENC_3_A           0u
#define XRP_PIN_ENC_4_A           8u

#define XRP_PIN_SERVO_1          16u
#define XRP_PIN_SERVO_2          17u   /* kit servo (the lever) is on Servo 2 */

#define XRP_PIN_I2C_SDA          18u   /* I2C1: IMU and the Qwiic connector */
#define XRP_PIN_I2C_SCL          19u

#define XRP_PIN_RANGE_TRIGGER    20u
#define XRP_PIN_RANGE_ECHO       21u

#define XRP_PIN_LINE_L           26u
#define XRP_PIN_LINE_R           27u
#define XRP_ADC_LINE_L            0u
#define XRP_ADC_LINE_R            1u

#define XRP_PIN_BUTTON           22u   /* active low, internal pull-up */
#define XRP_PIN_VIN_MEASURE      28u
#define XRP_ADC_VIN               2u

#endif

/* Everything below is the same on both controllers. */

/* ---- Motors ------------------------------------------------------------- */
/* Left and motor 3 are mounted mirrored, so their direction is flipped
 * (XRPLib get_default_encoded_motor: flip_dir=True for index 1 and 3). */
#define XRP_MOTOR_L_FLIP        true
#define XRP_MOTOR_R_FLIP        false
#define XRP_MOTOR_3_FLIP        true
#define XRP_MOTOR_4_FLIP        false

/* Motor PWM frequency.  XRPLib uses 50 Hz; both drivers accept 20 kHz, which
 * is above hearing.  Change here if testing shows
 * poor low-speed torque. */
#define XRP_MOTOR_PWM_HZ      20000u

/* ---- Encoders: quadrature A/B, decoded by PIO -------------------------- */
/* 12 counts per motor-shaft revolution x 48.75:1 gearbox
 * ((30/14)*(28/16)*(36/9)*(26/8)) = 585 counts per wheel revolution. */
#define XRP_ENC_COUNTS_PER_MOTOR_REV  12.0f
#define XRP_GEAR_RATIO                48.75f
#define XRP_ENC_COUNTS_PER_WHEEL_REV  (XRP_ENC_COUNTS_PER_MOTOR_REV * XRP_GEAR_RATIO)

/* ---- Drivetrain geometry ------------------------------------------------ */
#define XRP_WHEEL_DIAMETER_CM     6.0f
#define XRP_TRACK_WIDTH_CM       15.5f
#define XRP_PI                    3.14159265f
#define XRP_WHEEL_CIRC_CM        (XRP_PI * XRP_WHEEL_DIAMETER_CM)

/* ---- I2C1: LSM6DSO IMU ------------------------------------------------- */
#define XRP_I2C_HZ           400000u
#define XRP_IMU_ADDR           0x6Bu
#define XRP_IMU_ADDR_ALT       0x6Au   /* with the address jumper cut */

/* ---- Battery ------------------------------------------------------------ */
#define XRP_VIN_FULL_SCALE_V     14.0f /* XRPLib: read_u16() / (65536/14) */
#define XRP_VIN_MOTORS_MIN_V      4.272f

/* -------------------------------------------------------------------------
 * Board services
 * ------------------------------------------------------------------------- */

/*
 * xrp_init — bring up every XRP peripheral and start the control thread.
 *            Idempotent and thread-safe: every XRP entry point calls it, so
 *            apps normally never need to.  Must run in thread context
 *            (after picoOS has booted), never from an interrupt.
 */
void  xrp_init(void);
bool  xrp_is_initialised(void);

/* xrp_stop_all — zero every motor, disable speed control.  Servos keep
 *                their position. */
void  xrp_stop_all(void);

/* xrp_request_stop — what the `stop` command does: stop the motors and end
 *                    whatever is driving them.  drivetrain_straight() and
 *                    drivetrain_turn() return false at once; a loop that sets
 *                    efforts itself must watch for xrp_stop_count() changing. */
void     xrp_request_stop(void);
uint32_t xrp_stop_count(void);

bool  board_is_button_pressed(void);
/* board_button_peek — the button, without starting the XRP library: no gyro
 *                     calibration, no control thread.  For code that only
 *                     watches the button (the game controller's pair button). */
bool  board_button_peek(void);
/* board_wait_for_button — wait for press then release.  timeout_ms 0 = forever.
 *                         Returns false on timeout. */
bool  board_wait_for_button(uint32_t timeout_ms);
void  board_led_set(bool on);
void  board_led_blink(uint32_t times, uint32_t period_ms);
float board_get_battery_voltage(void);
bool  board_are_motors_powered(void);

/* The library's short lock, held with interrupts off across both cores.  Only
 * for a few instructions: no sleeping, printing or library calls inside, and
 * it does not nest.  xrp_unlock() takes what xrp_lock() returned. */
uint32_t xrp_lock(void);
void     xrp_unlock(uint32_t irq);

/* Shared ADC read (12-bit), serialised across threads and cores. */
uint16_t xrp_adc_read(uint32_t channel);

/* Microsecond time base for the XRP library. */
uint32_t xrp_time_us(void);
uint32_t xrp_time_ms(void);

#endif /* XRP_BOARD_H */
