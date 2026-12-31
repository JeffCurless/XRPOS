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

#include "apps/app_table.h"   /* app_entry_t — resolved via picoOS/src */
#include "xrptest.h"
#include "demos.h"
#include "prog.h"
#include "drive.h"
#include "xrp/gamepad.h"
#include "xrp/net.h"
#include "xrp/xrp_shell.h"
#include "shell/shell.h"

/* Stack sizes are first guesses; refine from the `threads` high-water marks. */
const app_entry_t app_table[] = {
    /* name          entry            prio  stack */
    { "xrptest",     xrptest_entry,   4u,   3072u },
    { "square",      demo_square,     4u,   2048u },
    { "linefollow",  demo_linefollow, 4u,   2048u },
    { "avoid",       demo_avoid,      4u,   2048u },
    { "lever",       demo_lever,      4u,   2048u },
};

const int app_table_size = (int)(sizeof(app_table) / sizeof(app_table[0]));

/* Called by picoOS at boot, before the shell waits for a USB host. */
void picoos_project_init(void)
{
    xrp_shell_register();
    gamepad_register();
    net_init();
    prog_init();
    drive_init();
}
