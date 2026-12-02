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
 * prog.h — student programs: store, run and stop .xpc files.
 *
 * XRP Studio talks to the `prog` shell command (see prog.c for the replies).
 * One program runs at a time, in its own process.
 */

#ifndef APPS_PROG_H
#define APPS_PROG_H

#include <stdbool.h>

/* prog_start — load <name>.xpc and run it.  With `now` false it waits for the
 *              XRP button first.  Returns NULL, or why it could not start. */
const char *prog_start(const char *name, bool now);
bool        prog_is_running(void);
void        prog_stop(void);

#endif /* APPS_PROG_H */
