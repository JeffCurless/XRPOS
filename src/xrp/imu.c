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
 * imu.c — LSM6DSO accelerometer + gyro over I2C1.
 */

#include "xrp/imu.h"
#include "xrp/xrp_board.h"
#include "kernel/syscall.h"
#include "kernel/sync.h"

#include "hardware/gpio.h"
#include "hardware/i2c.h"

#define XRP_I2C        i2c1
#define I2C_TIMEOUT_US 2000u

/* LSM6DSO registers */
#define REG_WHO_AM_I   0x0Fu
#define REG_CTRL1_XL   0x10u
#define REG_CTRL2_G    0x11u
#define REG_CTRL3_C    0x12u
#define REG_OUTX_L_G   0x22u
#define REG_OUTX_L_A   0x28u

#define CTRL1_XL_208HZ_16G   0x54u   /* ODR 208 Hz, FS +/-16 g        */
#define CTRL2_G_208HZ_2000   0x5Cu   /* ODR 208 Hz, FS 2000 dps       */
#define CTRL3_C_BDU_INC      0x44u   /* block data update, auto-inc   */
#define CTRL3_C_SW_RESET     0x01u

#define ACCEL_G_PER_LSB      0.000488f   /* 0.488 mg/LSB at 16 g */
#define GYRO_DPS_PER_LSB     0.070f      /* 70 mdps/LSB at 2000 dps */

static kmutex_t      s_i2c_lock;
static bool          s_ok;
static float         s_bias[3];
static volatile float s_yaw;

bool xrp_i2c_write_reg(uint8_t addr, uint8_t reg, const uint8_t *data, uint32_t len)
{
    uint8_t buf[17];
    if (len > 16u) { return false; }
    buf[0] = reg;
    for (uint32_t i = 0; i < len; i++) { buf[i + 1u] = data[i]; }

    kmutex_lock(&s_i2c_lock);
    int rc = i2c_write_timeout_us(XRP_I2C, addr, buf, len + 1u, false, I2C_TIMEOUT_US);
    kmutex_unlock(&s_i2c_lock);
    return rc == (int)(len + 1u);
}

bool xrp_i2c_read_reg(uint8_t addr, uint8_t reg, uint8_t *data, uint32_t len)
{
    kmutex_lock(&s_i2c_lock);
    int rc = i2c_write_timeout_us(XRP_I2C, addr, &reg, 1u, true, I2C_TIMEOUT_US);
    if (rc == 1) {
        rc = i2c_read_timeout_us(XRP_I2C, addr, data, len, false, I2C_TIMEOUT_US);
    }
    kmutex_unlock(&s_i2c_lock);
    return rc == (int)len;
}

/* The address that answered: imu_who_am_i() finds it. */
static uint8_t s_addr = XRP_IMU_ADDR;

static bool write1(uint8_t reg, uint8_t val)
{
    return xrp_i2c_write_reg(s_addr, reg, &val, 1u);
}

static bool read_vec(uint8_t reg, float scale, float out[3])
{
    uint8_t b[6];
    if (!xrp_i2c_read_reg(s_addr, reg, b, 6u)) { return false; }
    for (int i = 0; i < 3; i++) {
        int16_t v = (int16_t)((uint16_t)b[2 * i] | ((uint16_t)b[2 * i + 1] << 8));
        out[i] = (float)v * scale;
    }
    return true;
}

uint8_t imu_who_am_i(void)
{
    uint8_t id = 0u;
    if (xrp_i2c_read_reg(s_addr, REG_WHO_AM_I, &id, 1u)) { return id; }
    uint8_t other = (s_addr == XRP_IMU_ADDR) ? XRP_IMU_ADDR_ALT : XRP_IMU_ADDR;
    if (!xrp_i2c_read_reg(other, REG_WHO_AM_I, &id, 1u)) { return 0u; }
    s_addr = other;
    return id;
}

bool imu_init(void)
{
    kmutex_init(&s_i2c_lock);
    s_ok = false;
    s_yaw = 0.0f;
    s_bias[0] = s_bias[1] = s_bias[2] = 0.0f;

    i2c_init(XRP_I2C, XRP_I2C_HZ);
    gpio_set_function(XRP_PIN_I2C_SDA, GPIO_FUNC_I2C);
    gpio_set_function(XRP_PIN_I2C_SCL, GPIO_FUNC_I2C);
    gpio_pull_up(XRP_PIN_I2C_SDA);
    gpio_pull_up(XRP_PIN_I2C_SCL);

    if (imu_who_am_i() != XRP_IMU_WHO_AM_I_VALUE) { return false; }

    if (!write1(REG_CTRL3_C, CTRL3_C_SW_RESET)) { return false; }
    sys_sleep(10);
    if (!write1(REG_CTRL3_C, CTRL3_C_BDU_INC))    { return false; }
    if (!write1(REG_CTRL1_XL, CTRL1_XL_208HZ_16G)) { return false; }
    if (!write1(REG_CTRL2_G, CTRL2_G_208HZ_2000))  { return false; }
    sys_sleep(50);   /* gyro turn-on time */

    s_ok = true;
    return true;
}

bool imu_is_ok(void)
{
    return s_ok;
}

bool imu_get_accel(float g[3])
{
    if (!s_ok) { return false; }
    return read_vec(REG_OUTX_L_A, ACCEL_G_PER_LSB, g);
}

bool imu_get_gyro_raw(float dps[3])
{
    if (!s_ok) { return false; }
    return read_vec(REG_OUTX_L_G, GYRO_DPS_PER_LSB, dps);
}

bool imu_get_gyro(float dps[3])
{
    if (!imu_get_gyro_raw(dps)) { return false; }
    for (int i = 0; i < 3; i++) { dps[i] -= s_bias[i]; }
    return true;
}

void imu_get_gyro_bias(float dps[3])
{
    for (int i = 0; i < 3; i++) { dps[i] = s_bias[i]; }
}

bool imu_calibrate(uint32_t ms)
{
    if (!s_ok) { return false; }
    float sum[3] = { 0.0f, 0.0f, 0.0f };
    uint32_t n = 0u;
    uint32_t start = xrp_time_ms();
    while (xrp_time_ms() - start < ms) {
        float d[3];
        if (imu_get_gyro_raw(d)) {
            for (int i = 0; i < 3; i++) { sum[i] += d[i]; }
            n++;
        }
        sys_sleep(5);
    }
    if (n == 0u) { return false; }
    for (int i = 0; i < 3; i++) { s_bias[i] = sum[i] / (float)n; }
    s_yaw = 0.0f;
    return true;
}

float imu_get_yaw(void)
{
    return s_yaw;
}

float imu_get_heading(void)
{
    float h = s_yaw;
    while (h >= 360.0f) { h -= 360.0f; }
    while (h <    0.0f) { h += 360.0f; }
    if (h >= 360.0f) { h = 0.0f; }   /* tiny negative yaw rounds up to 360 */
    return h;
}

void imu_reset_yaw(void)
{
    s_yaw = 0.0f;
}

static volatile uint32_t s_missed;

uint32_t imu_get_missed_updates(void)
{
    return s_missed;
}

void imu_update(float dt_s)
{
    float d[3];
    if (!imu_get_gyro(d)) { s_missed++; return; }
    s_yaw = s_yaw + d[2] * dt_s;
}
