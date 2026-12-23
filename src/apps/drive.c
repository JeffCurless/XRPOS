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
 * drive.c — drive the XRP with a Bluetooth game controller.
 *
 * The controller itself is picoOS's (kernel/gamepad.h): it pairs, reconnects
 * and decodes.  This file turns sticks into wheel efforts, with no laptop:
 *
 *   Pair      hold the XRP button for 3 s (the LED blinks), and put the
 *             controller in pairing mode.  A short press cancels.  The robot
 *             remembers one controller; pairing a new one forgets the old.
 *   Drive     left stick up/down = forward/back; right stick left/right
 *             turns (the left stick's left/right does too, when the right
 *             stick is centred).  Shoulder buttons: RB faster, LB slower, in
 *             steps of 10% from 20% to 100%; it starts at 60%.
 *   Stop      the right face button (B on Xbox, A on Switch) stops and holds
 *             the robot until both sticks are let go.  So does `stop`.
 *
 * The drive thread runs from boot.  It leaves the wheels alone while a student
 * program runs (prog.c), and while the sticks are centred, so the shell's own
 * motor commands and xrptest still work with a controller connected.
 *
 * Fail-safe: the wheels stop when the controller disconnects (picoOS drops a
 * silent link after 0.5 s on LE, 1 s on Classic), when a controller that
 * streams its reports stops sending them for STALE_MS, and, as a last resort,
 * through the 500 ms motor watchdog if this thread stops feeding it.
 *
 *   drive [status]      the controller and the drive settings
 *   drive pair [s]      pair a new controller (default 30 s)
 *   drive cancel        stop looking
 *   drive forget        forget the controller
 *   drive on | off      let the controller drive, or not (on at boot)
 */

#include "drive.h"
#include "prog.h"
#include "xrp/xrp.h"
#include "kernel/gamepad.h"
#include "kernel/syscall.h"
#include "kernel/task.h"
#include "shell/shell.h"

#include <stdlib.h>
#include <string.h>

#define D(x) ((double)(x))   /* -Wdouble-promotion: promote explicitly */

#define DRIVE_PRIORITY   4u
#define DRIVE_STACK   1536u
#define PERIOD_MS       20u
#define DEADZONE      0.12f
#define TURN_SCALE    0.7f      /* turning at full stick is gentler than driving */
#define STALE_MS       250u
#define PAIR_HOLD_MS  3000u
#define PAIR_MS      30000u
#define BLINK_MS       250u
#define LIMIT_START   0.6f
#define LIMIT_STEP    0.1f
#define LIMIT_MIN     0.2f
#define LIMIT_MAX     1.0f

static volatile bool s_enabled = true;
static volatile bool s_active;          /* we are setting the wheels         */
static volatile float s_limit = LIMIT_START;
static bool           s_latched;        /* stopped until the sticks centre   */
static uint32_t       s_stop_count;
static uint32_t       s_buttons;        /* last report's buttons, for edges  */

/* Button and LED. */
static bool           s_was_down;
static bool           s_hold_fired;
static uint32_t       s_down_at;
static bool           s_led_mine;       /* the LED shows our state           */
static bool           s_led_on;
static bool           s_led_stale;      /* a program may have changed the LED */
static uint32_t       s_blink_at;

bool drive_set_enabled(bool on)
{
    bool was = s_enabled;
    s_enabled = on;
    return was;
}

/* Dead zone, rescaled so the output still starts from 0, then squared for
 * finer control at low speed. */
static float shape(float v)
{
    float a = v < 0.0f ? -v : v;
    if (a < DEADZONE) { return 0.0f; }
    a = (a - DEADZONE) / (1.0f - DEADZONE);
    if (a > 1.0f) { a = 1.0f; }
    a = a * a;
    return v < 0.0f ? -a : a;
}

static void halt(void)
{
    if (s_active) {
        drivetrain_stop();
        s_active = false;
    }
}

static void led(bool on)
{
    if (on != s_led_on || s_led_stale) {
        board_led_set(on);
        s_led_on = on;
        s_led_stale = false;
    }
}

/* LED: blinking while looking for a controller, on while one is connected.
 * Only touched while it is ours, so a student program's LED is left alone. */
static void show_link(gamepad_link_t link, bool pairing)
{
    uint32_t now = xrp_time_ms();
    if (pairing) {
        s_led_mine = true;
        if (now - s_blink_at >= BLINK_MS) {
            s_blink_at = now;
            led(!s_led_on);
        }
    } else if (link == GP_LINK_CONNECTED) {
        s_led_mine = true;
        led(true);
    } else if (s_led_mine) {
        led(false);
        s_led_mine = false;
    }
}

/* The XRP button: a 3 s hold starts pairing; a short press while pairing
 * stops it. */
static void watch_button(bool pairing)
{
    bool     down = board_button_peek();
    uint32_t now  = xrp_time_ms();
    if (down) {
        if (!s_was_down) { s_down_at = now; }
        if (!s_hold_fired && now - s_down_at >= PAIR_HOLD_MS) {
            s_hold_fired = true;
            (void)gamepad_pair(PAIR_MS);
        }
    } else {
        if (s_was_down && !s_hold_fired && pairing && now - s_down_at >= 30u) {
            gamepad_pair_cancel();
        }
        s_hold_fired = false;
    }
    s_was_down = down;
}

static void drive_step(const gamepad_state_t *g)
{
    uint32_t pressed = g->buttons & ~s_buttons;
    s_buttons = g->buttons;

    if (pressed & GP_BTN_RB) { s_limit = s_limit + LIMIT_STEP > LIMIT_MAX ? LIMIT_MAX : s_limit + LIMIT_STEP; }
    if (pressed & GP_BTN_LB) { s_limit = s_limit - LIMIT_STEP < LIMIT_MIN ? LIMIT_MIN : s_limit - LIMIT_STEP; }

    uint32_t stops = xrp_stop_count();
    if (stops != s_stop_count) {          /* the `stop` command */
        s_stop_count = stops;
        s_active = false;                 /* already stopped */
        s_latched = true;
    }
    if (g->buttons & GP_BTN_B) {
        halt();
        s_latched = true;
        return;
    }

    float fwd  = shape(g->ly);
    float turn = shape(g->rx);
    if (turn == 0.0f) { turn = shape(g->lx); }
    bool centred = fwd == 0.0f && turn == 0.0f;

    if (s_latched) {
        if (!centred) { return; }
        s_latched = false;
    }
    if (centred) {
        halt();
        return;
    }
    if (!s_active) {
        xrp_init();                       /* at once if already started */
        s_stop_count = xrp_stop_count();
        s_active = true;
    }
    /* drivetrain_arcade() turns left for a positive turn. */
    drivetrain_arcade(fwd * s_limit, -turn * s_limit * TURN_SCALE);
    xrp_feed();
}

static void drive_thread(void *arg)
{
    (void)arg;
    for (;;) {
        sys_sleep(PERIOD_MS);

        bool running = prog_is_running();
        gamepad_info_t info;
        gamepad_info(&info);
        bool pairing = gamepad_busy() || (info.link == GP_LINK_CONNECTING && !info.paired);

        if (running) {
            s_was_down = false;           /* the program owns the button and LED */
            s_hold_fired = false;
            s_led_stale = true;
            s_active = false;             /* the program owns the wheels */
            s_latched = true;
            continue;
        }
        watch_button(pairing);
        show_link(info.link, pairing);

        gamepad_state_t g;
        bool connected = gamepad_get(&g);
        bool fresh = !g.streaming || g.age_ms <= STALE_MS;
        if (!s_enabled || !connected || !fresh) {
            halt();
            s_latched = true;             /* resume only from centred sticks */
            s_buttons = g.buttons;
            continue;
        }
        drive_step(&g);
    }
}

/* ---- shell command ------------------------------------------------------ */

static void print_status(void)
{
    gamepad_info_t i;
    gamepad_info(&i);
    shell_print("controller %s", gamepad_link_str(i.link));
    if (i.pair_ms_left > 0u) {
        shell_print(" (%u s left)", (unsigned)((i.pair_ms_left + 999u) / 1000u));
    }
    shell_print("\r\n");
    if (i.paired || i.link == GP_LINK_CONNECTED) {
        shell_print("  %s, %s, %02X:%02X:%02X:%02X:%02X:%02X\r\n",
                    i.name[0] != '\0' ? i.name : "(no name)", gamepad_kind_str(i.kind),
                    i.addr[0], i.addr[1], i.addr[2], i.addr[3], i.addr[4], i.addr[5]);
    }
    shell_print("driving %s, speed limit %.0f%%%s\r\n", s_enabled ? "on" : "off",
                D(s_limit * 100.0f), s_active ? ", moving" : "");
    if (i.link == GP_LINK_CONNECTED) {
        gamepad_state_t g;
        if (gamepad_get(&g)) {
            shell_print("  sticks L %+.2f %+.2f  R %+.2f %+.2f  buttons 0x%05X  %u reports\r\n",
                        D(g.lx), D(g.ly), D(g.rx), D(g.ry), (unsigned)g.buttons,
                        (unsigned)g.seq);
        }
    }
}

static int cmd_drive(int argc, char **argv)
{
    const char *sub = (argc >= 2) ? argv[1] : "status";

    if (strcmp(sub, "status") == 0) {
        print_status();
    } else if (strcmp(sub, "pair") == 0) {
        uint32_t s = (argc >= 3) ? (uint32_t)strtoul(argv[2], NULL, 10) : PAIR_MS / 1000u;
        if (s == 0u || s > 300u) { s = PAIR_MS / 1000u; }
        int rc = gamepad_pair(s * 1000u);
        if (rc == GP_ERR_NOTREADY) {
            shell_println("Bluetooth is not ready yet: try again in a moment");
        } else if (rc == GP_ERR_BUSY) {
            shell_println("a Bluetooth scan is running: try again when it ends");
        } else {
            shell_print("looking for a controller for %u s: put it in pairing mode\r\n",
                        (unsigned)s);
            shell_println("  Xbox: switch it on, then hold the small pair button on top");
            shell_println("  Switch: hold the sync button until the lights run");
        }
    } else if (strcmp(sub, "cancel") == 0) {
        gamepad_pair_cancel();
    } else if (strcmp(sub, "forget") == 0) {
        gamepad_forget();
        shell_println("controller forgotten");
    } else if (strcmp(sub, "on") == 0 || strcmp(sub, "off") == 0) {
        (void)drive_set_enabled(sub[1] == 'n');
        shell_print("driving %s\r\n", s_enabled ? "on" : "off");
    } else {
        shell_println("drive [status]   the controller and the drive settings");
        shell_println("drive pair [s]   pair a new controller (or hold the XRP button 3 s)");
        shell_println("drive cancel | forget | on | off");
    }
    return 0;
}

static const shell_cmd_t s_drive_cmd = { "drive", "Game controller (drive help)", cmd_drive };

void drive_init(void)
{
    (void)shell_register_cmd(&s_drive_cmd);
    (void)task_create_thread(task_get_kernel_proc(), "drive", drive_thread, NULL,
                             DRIVE_PRIORITY, DRIVE_STACK);
}
