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
 * xrp.h — the XRP robot library: one include for apps.
 *
 * The C counterpart of `from XRPLib.defaults import *`.  The default
 * instances below are ready once xrp_init() has run (every entry point
 * calls it, so an app may simply start using them).
 */

#ifndef XRP_H
#define XRP_H

#include "xrp/xrp_board.h"
#include "xrp/motor.h"
#include "xrp/encoder.h"
#include "xrp/encoded_motor.h"
#include "xrp/pid.h"
#include "xrp/drivetrain.h"
#include "xrp/rangefinder.h"
#include "xrp/reflectance.h"
#include "xrp/servo.h"
#include "xrp/imu.h"
#include "xrp/control.h"

extern xrp_encoded_motor_t xrp_left_motor;
extern xrp_encoded_motor_t xrp_right_motor;
extern xrp_encoded_motor_t xrp_motor3;
extern xrp_encoded_motor_t xrp_motor4;

#endif /* XRP_H */
