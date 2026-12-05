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
 * net.c — the robot's own WiFi network.  See net.h.
 *
 *   net on | off            now, and at every power-on from now on
 *   net status
 *   net newpass             a new password; every computer has to join again
 *   net channel <1-11>
 *
 * XRP Studio reads the replies, as it does those of `prog`:
 *   @net ok <command> <on|off> <name> <password or -> <channel> <joined>
 *   @net err <why>
 *
 * net.txt holds one line: <on|off> <password> <channel>
 */

#include "xrp/net.h"

#include "kernel/netcon.h"
#include "kernel/sync.h"
#include "kernel/syscall.h"
#include "kernel/task.h"
#include "kernel/vfs.h"
#include "kernel/wifi.h"
#include "shell/shell.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "pico/rand.h"

#define SETTINGS_FILE  "net.txt"
#define PASSWORD_LEN   10u
#define REPLY_MS       300u     /* time for a reply to leave before WiFi stops */

static kmutex_t s_lock;         /* guards the settings and turning on and off */
static bool     s_on;           /* wanted at power-on */
static char     s_password[PASSWORD_LEN + 1u];
static uint8_t  s_channel;      /* 0 = not chosen yet */

/* ---- settings ----------------------------------------------------------- */

static bool password_ok(const char *p)
{
    if (strlen(p) != PASSWORD_LEN) { return false; }
    for (; *p != '\0'; p++) {
        if (*p <= ' ' || *p > '~') { return false; }
    }
    return true;
}

static void new_password(void)
{
    /* Nothing that looks like something else: no 0 O o, 1 l I i. */
    static const char letters[] = "abcdefghjkmnpqrstuvwxyz23456789";
    for (uint32_t i = 0u; i < PASSWORD_LEN; i++) {
        s_password[i] = letters[get_rand_32() % (sizeof(letters) - 1u)];
    }
    s_password[PASSWORD_LEN] = '\0';
}

static void load(void)
{
    char text[48];
    int fd = vfs_open(SETTINGS_FILE, VFS_O_RDONLY);
    if (fd < 0) { return; }
    int n = vfs_read(fd, (uint8_t *)text, sizeof(text) - 1u);
    (void)vfs_close(fd);
    if (n <= 0) { return; }
    text[n] = '\0';

    char *save = NULL;
    const char *on       = strtok_r(text, " \r\n", &save);
    const char *password = strtok_r(NULL, " \r\n", &save);
    const char *channel  = strtok_r(NULL, " \r\n", &save);
    if (on == NULL || password == NULL || channel == NULL || !password_ok(password)) {
        return;                 /* damaged: as if never turned on */
    }
    long c = strtol(channel, NULL, 10);
    s_on = strcmp(on, "on") == 0;
    strcpy(s_password, password);
    s_channel = (c >= 1 && c <= 11) ? (uint8_t)c : 0u;
}

static bool save(void)
{
    char text[48];
    int n  = snprintf(text, sizeof(text), "%s %s %u\n", s_on ? "on" : "off",
                      s_password, (unsigned)s_channel);
    int fd = vfs_open(SETTINGS_FILE, VFS_O_WRONLY | VFS_O_CREAT | VFS_O_TRUNC);
    if (fd < 0) { return false; }
    int wrote  = vfs_write(fd, (const uint8_t *)text, (uint32_t)n);
    int closed = vfs_close(fd);         /* this writes the flash */
    return wrote == n && closed >= 0;
}

/* ---- on and off (s_lock held) ------------------------------------------- */

static void get_name(char name[12])
{
    uint8_t mac[6] = { 0 };
    (void)wifi_get_mac(mac);
    snprintf(name, 12u, "XRP-%02X%02X", (unsigned)mac[4], (unsigned)mac[5]);
}

/* Choose whatever has not been chosen yet. */
static void fill_in(void)
{
    if (s_password[0] == '\0') { new_password(); }
    if (s_channel == 0u) {
        /* The three that do not overlap, to spread a classroom out. */
        static const uint8_t channels[3] = { 1u, 6u, 11u };
        uint8_t mac[6] = { 0 };
        (void)wifi_get_mac(mac);
        s_channel = channels[mac[5] % 3u];
    }
}

static void stop(void)
{
    netcon_stop();
    wifi_ap_stop();
}

static const char *start(void)
{
    if (wifi_ap_is_up()) { return NULL; }
    char name[12];
    fill_in();
    get_name(name);
    if (wifi_ap_start(name, s_password, s_channel) != 0) {
        return "the WiFi network did not start";
    }
    if (netcon_start() != 0) {
        stop();
        return "the WiFi console did not start";
    }
    return NULL;
}

/* ---- API ---------------------------------------------------------------- */

const char *net_start(void)
{
    kmutex_lock(&s_lock);
    const char *err = start();
    kmutex_unlock(&s_lock);
    return err;
}

void net_stop(void)
{
    kmutex_lock(&s_lock);
    stop();
    kmutex_unlock(&s_lock);
}

void net_get_info(net_info_t *info)
{
    kmutex_lock(&s_lock);
    info->up      = wifi_ap_is_up();
    info->channel = s_channel;
    info->joined  = wifi_ap_clients();
    strcpy(info->password, s_password);
    get_name(info->name);
    kmutex_unlock(&s_lock);
}

/* ---- shell command ------------------------------------------------------ */

static void reply(const char *cmd)
{
    net_info_t i;
    net_get_info(&i);
    shell_print("@net ok %s %s %s %s %u %d\r\n", cmd, i.up ? "on" : "off", i.name,
                i.password[0] != '\0' ? i.password : "-", (unsigned)i.channel, i.joined);
}

/* Save new settings and use them.  The reply goes first: over WiFi, the change
 * ends the connection. */
static const char *change(const char *cmd)
{
    kmutex_lock(&s_lock);
    bool was_up = wifi_ap_is_up();
    bool saved  = save();
    kmutex_unlock(&s_lock);
    if (!saved) { return "the settings could not be saved"; }
    reply(cmd);
    if (was_up) {
        sys_sleep(REPLY_MS);
        net_stop();
        const char *err = net_start();
        if (err != NULL) { shell_print("@net err %s\r\n", err); }
    }
    return NULL;
}

static int cmd_net(int argc, char **argv)
{
    const char *sub = argc >= 2 ? argv[1] : "status";
    const char *err = NULL;

    if (strcmp(sub, "status") == 0) {
        reply(sub);
    } else if (strcmp(sub, "on") == 0) {
        err = net_start();
        if (err == NULL) {
            kmutex_lock(&s_lock);
            s_on = true;
            if (!save()) { err = "it is on, but that could not be saved"; }
            kmutex_unlock(&s_lock);
        }
        if (err == NULL) { reply(sub); }
    } else if (strcmp(sub, "off") == 0) {
        kmutex_lock(&s_lock);
        s_on = false;
        bool saved = s_password[0] == '\0' || save();
        kmutex_unlock(&s_lock);
        if (netcon_connected()) {
            shell_println("Turning WiFi off.  Turn it on again over USB.");
            sys_sleep(REPLY_MS);
        }
        net_stop();
        if (saved) { reply(sub); } else { err = "it is off, but that could not be saved"; }
    } else if (strcmp(sub, "newpass") == 0) {
        kmutex_lock(&s_lock);
        fill_in();
        new_password();
        kmutex_unlock(&s_lock);
        err = change(sub);
    } else if (strcmp(sub, "channel") == 0 && argc == 3) {
        long c = strtol(argv[2], NULL, 10);
        if (c < 1 || c > 11) {
            err = "the channel must be 1 to 11";
        } else {
            kmutex_lock(&s_lock);
            fill_in();
            s_channel = (uint8_t)c;
            kmutex_unlock(&s_lock);
            err = change(sub);
        }
    } else {
        shell_println("net on | off            now, and at every power-on");
        shell_println("net status | newpass | channel <1-11>");
        err = "unknown net command";
    }

    if (err != NULL) { shell_print("@net err %s\r\n", err); }
    return 0;
}

static const shell_cmd_t s_net_cmd = { "net", "The robot's own WiFi (net help)", cmd_net };

static void start_thread(void *arg)
{
    (void)arg;
    (void)net_start();          /* `net status` shows if it did not */
}

void net_init(void)
{
    kmutex_init(&s_lock);
    load();
    (void)shell_register_cmd(&s_net_cmd);
    if (s_on) {
        /* Its own thread, so the shell and main.xpc do not wait for the radio. */
        (void)task_create_thread(task_get_kernel_proc(), "net-start", start_thread,
                                 NULL, 4u, 1536u);
    }
}
