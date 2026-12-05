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
 * imu.h — LSM6DSO 6-axis IMU on I2C1.
 *
 * Accelerometer +/-16 g, gyro +/-2000 dps, both 208 Hz.  The control thread
 * integrates gyro Z into yaw (degrees, counter-clockwise positive), after
 * subtracting the bias measured by imu_calibrate() while the robot is still.
 * xrp_init() calibrates once at start-up for 1 s, so keep the robot still
 * when the XRP library first starts.
 */

#ifndef XRP_IMU_H
#define XRP_IMU_H

#include <stdbool.h>
#include <stdint.h>

#define XRP_IMU_WHO_AM_I_VALUE 0x6Cu

bool    imu_init(void);
bool    imu_is_ok(void);
uint8_t imu_who_am_i(void);                  /* 0 on I2C failure */
bool    imu_get_accel(float g[3]);           /* x, y, z in g */
bool    imu_get_gyro(float dps[3]);          /* x, y, z in deg/s, bias removed */
bool    imu_get_gyro_raw(float dps[3]);      /* bias not removed */
bool    imu_calibrate(uint32_t ms);          /* robot must be still */
void    imu_get_gyro_bias(float dps[3]);

float   imu_get_yaw(void);                   /* unbounded, degrees */
float   imu_get_heading(void);               /* 0..360 */
void    imu_reset_yaw(void);
/* Control-loop gyro reads that failed since boot.  Each one drops a time
 * step from yaw, so a rising count while turning means yaw reads short. */
uint32_t imu_get_missed_updates(void);

/* Control-thread hook: integrate gyro Z over dt_s seconds. */
void    imu_update(float dt_s);

/* Raw register access for tests / Qwiic add-ons on the same bus. */
bool    xrp_i2c_write_reg(uint8_t addr, uint8_t reg, const uint8_t *data, uint32_t len);
bool    xrp_i2c_read_reg(uint8_t addr, uint8_t reg, uint8_t *data, uint32_t len);

#endif /* XRP_IMU_H */
