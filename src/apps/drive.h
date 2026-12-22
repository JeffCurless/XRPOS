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
 * drive.h — drive the XRP with a Bluetooth game controller (see drive.c).
 */

#ifndef APPS_DRIVE_H
#define APPS_DRIVE_H

#include <stdbool.h>

/* drive_init — register the `drive` command and start the drive thread. */
void drive_init(void);

/* drive_set_enabled — let the controller drive the wheels, or not (on at
 *                     boot).  Returns the previous setting. */
bool drive_set_enabled(bool on);

#endif /* APPS_DRIVE_H */
