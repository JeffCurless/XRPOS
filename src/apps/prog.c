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
 * prog.c — student programs: the `prog` shell command and the robot functions
 * the interpreter (vm/xvm.c) calls.
 *
 *   prog put <name> <size>       start sending a program
 *   prog data <offset> <hex>     up to 48 bytes of it, in order
 *   prog end <crc32>             check it and save it as <name>.xpc
 *   prog run <name> [now]        run it; waits for the XRP button unless `now`
 *   prog stop | status | list | rm <name>
 *   prog info                    versions, board and battery, for XRP Studio's
 *                                Robot info
 *
 * A program stored as `main` also runs by itself, once, each time the robot is
 * switched on or rebooted.
 *
 * XRP Studio reads the output, so every line it needs is easy to find:
 *   @prog ok ...  /  @prog err <why>      one of these ends every command
 *   @prog file <name> <bytes>             one per program, from `list`
 *   @prog ok info <xrpos>|<picoos>|<board>|<chip>|<volts>|<on|off>   from `info`;
 *                                         on/off: is there power for the motors?
 *   @prog button | countdown | start | done | stopped | error <line> <why>
 *                                         what a running program is doing
 *   | <text>                              a line the program printed
 *   |+<text>                              part of one; more follows
 * Lines from a running program begin with a carriage return, so they start
 * afresh even when the shell prompt is showing.
 */

#include "prog.h"
#include "vm/xvm.h"
#include "xrp/xrp.h"
#include "kernel/fs.h"
#include "kernel/mem.h"
#include "kernel/syscall.h"
#include "kernel/task.h"
#include "kernel/vfs.h"
#include "shell/shell.h"

#include <stdlib.h>
#include <string.h>

#define NAME_MAX_LEN    11u          /* + ".xpc" = 15, the picoOS limit */
#define CHUNK_MAX       48u
#define PROG_PRIORITY    4u
#define PROG_STACK    3072u
#define START_WAIT_MS 120000u
#define LONG_PRESS_MS  1000u
#define POLL_MS          10u
#define PRESS_MS         30u         /* shorter is contact bounce */
#define COUNTDOWN_MS   3000u
#define START_UP_NAME  "main"

/* ---- the running program ------------------------------------------------ */

static char           s_name[NAME_MAX_LEN + 1u];
static prog_when_t    s_when;
static xvm_t         *s_vm;          /* kept until the next load, in case the */
static uint8_t       *s_data;        /* process is killed */
static uint32_t       s_pid, s_serial;
static volatile bool  s_stop;        /* asked to stop */
static uint32_t       s_stop_count;  /* xrp_stop_count() at the start */
static uint32_t       s_start_ms;
static uint32_t       s_down_ms;     /* how long the button has been held */
static uint32_t       s_down_at;
static bool           s_was_down;
static bool           s_started;     /* past the wait for the button */
static char           s_last[128] = "nothing has run yet";

bool prog_is_running(void)
{
    if (s_pid == 0u || task_process_serial(s_pid) != s_serial) { return false; }
    const pcb_t *p = task_find_process(s_pid);
    return p != NULL && p->alive;
}

void prog_stop(void)
{
    s_stop = true;
}

#define LAST_RUNNING "running"         /* s_last until the program ends */

static void note_last(const char *what)
{
    strncpy(s_last, what, sizeof(s_last) - 1u);
    s_last[sizeof(s_last) - 1u] = '\0';
}

/* should_stop — polled every few ms by whatever the program is doing, including
 * from inside drivetrain_straight() and drivetrain_turn(). */
static bool should_stop(void)
{
    if (s_stop || xrp_stop_count() != s_stop_count) {
        s_stop = true;
        return true;
    }
    bool down = board_is_button_pressed();
    uint32_t now = xrp_time_ms();
    if (down && !s_was_down) { s_down_at = now; }
    s_was_down = down;
    s_down_ms  = down ? now - s_down_at : 0u;

    /* A program that reads the button itself is stopped by a long press. */
    uint32_t limit = (s_vm->flags & XVM_FLAG_USES_BUTTON) ? LONG_PRESS_MS : PRESS_MS;
    if (s_started && down && s_down_ms >= limit) { s_stop = true; }
    return s_stop;
}

/* move_cancelled — what straight() and turn() poll.  It stays registered if the
 * program is killed, and must not cancel anyone else's moves then. */
static bool move_cancelled(void)
{
    return prog_is_running() && should_stop();
}

/* Let time pass.  The wheels keep doing what they were told, so feed the motor
 * watchdog; if this thread dies, the watchdog stops them. */
static bool vm_tick(void *ctx, uint32_t ms)
{
    (void)ctx;
    uint32_t start = xrp_time_ms();
    uint32_t gone  = 0u;
    do {
        if (should_stop()) { return false; }
        xrp_feed();
        uint32_t left = ms - gone;
        sys_sleep(left < POLL_MS ? left : POLL_MS);
        gone = xrp_time_ms() - start;
    } while (gone < ms);
    return true;
}

/* wait_press — wait for a press and release.  Holding the button for
 * LONG_PRESS_MS stops the program instead. */
static bool wait_press(void)
{
    bool flag = s_started;
    s_started = false;                 /* a short press is for us */
    bool ok = true;
    uint32_t held = 0u;
    while (ok && !(held >= 20u && !board_is_button_pressed())) {
        xrp_feed();
        sys_sleep(POLL_MS);
        ok = !should_stop();
        if (board_is_button_pressed()) { held = s_down_ms; }
        else if (held < 20u)           { held = 0u; }
        if (held >= LONG_PRESS_MS) { s_stop = true; ok = false; }
    }
    s_started = flag;
    return ok;
}

static bool vm_call(void *ctx, uint8_t id, const float *a, float *result)
{
    (void)ctx;
    float v = 0.0f;
    switch (id) {
    case XVM_DRIVE:
        v = drivetrain_straight(a[0], a[1], xvm_drive_timeout_ms(a[0])) ? 1.0f : 0.0f;
        break;
    case XVM_TURN:
        v = drivetrain_turn(a[0], a[1], xvm_turn_timeout_ms(a[0]), true) ? 1.0f : 0.0f;
        break;
    case XVM_SET_SPEED:   drivetrain_set_speed(a[0], a[1]);  break;
    case XVM_SET_EFFORT:  drivetrain_set_effort(a[0], a[1]); break;
    case XVM_STOP:        drivetrain_stop();                 break;
    case XVM_DISTANCE:
        v = rangefinder_distance_cm();
        if (v < 0.0f) { v = XVM_DISTANCE_NONE; }
        break;
    case XVM_LINE_LEFT:   v = reflectance_get_left();        break;
    case XVM_LINE_RIGHT:  v = reflectance_get_right();       break;
    case XVM_YAW:         v = imu_get_yaw();                 break;
    case XVM_HEADING:     v = imu_get_heading();             break;
    case XVM_RESET_YAW:   imu_reset_yaw();                   break;
    case XVM_SERVO:
        servo_set_angle(a[0] < 1.5f ? XRP_SERVO_1 : XRP_SERVO_2, a[1]);
        break;
    case XVM_LED:         board_led_set(a[0] != 0.0f);       break;
    case XVM_BUTTON:      v = board_is_button_pressed() ? 1.0f : 0.0f; break;
    case XVM_WAIT_BUTTON:
        if (!wait_press()) { return false; }
        break;
    case XVM_WAIT:
        if (!vm_tick(NULL, (uint32_t)(a[0] * 1000.0f + 0.5f))) { return false; }
        break;
    case XVM_TIME:        v = (float)(xrp_time_ms() - s_start_ms) / 1000.0f; break;
    case XVM_BATTERY:     v = board_get_battery_voltage();   break;
    default:              break;
    }
    *result = v;
    return !should_stop();
}

static void vm_print(void *ctx, const char *text, uint32_t len, bool eol)
{
    (void)ctx;
    shell_print("\r|%c%.*s\r\n", eol ? ' ' : '+', (int)len, text);
}

/* Sleep ms, unless asked to stop or the button is pressed. */
static bool pause_before_start(uint32_t ms)
{
    for (uint32_t t = 0u; t < ms; t += POLL_MS) {
        if (should_stop() || s_down_ms >= PRESS_MS) { return false; }
        sys_sleep(POLL_MS);
    }
    return true;
}

/* Blink, to warn anyone nearby that the robot is about to move. */
static bool countdown(void)
{
    bool go = true;
    for (uint32_t t = 0u; go && t < COUNTDOWN_MS; t += 250u) {
        board_led_set((t / 250u) % 2u == 0u);
        go = pause_before_start(250u);
    }
    board_led_set(false);
    return go;
}

/* Calibrate the gyro, which also makes yaw() start at 0.  If the robot was
 * being put down meanwhile, yaw drifts afterwards: do it again. */
static bool settle_gyro(void)
{
    for (int i = 0; i < 10; i++) {
        (void)imu_calibrate(600u);
        if (!pause_before_start(200u)) { return false; }
        float drift = imu_get_yaw();
        if (drift > -0.3f && drift < 0.3f) { break; }
    }
    imu_reset_yaw();
    return true;
}

static void prog_thread(void *arg)
{
    (void)arg;
    static const xvm_host_t host = { vm_call, vm_tick, vm_print, NULL };

    xrp_init();
    xvm_result_t r = XVM_STOPPED;
    bool go = true;
    if (s_when == PROG_POWER_ON) {
        shell_print("\r@prog countdown %s\r\n", s_name);
        go = countdown();
    } else if (s_when == PROG_ON_BUTTON) {
        shell_print("\r@prog button %s\r\n", s_name);
        uint32_t t0 = xrp_time_ms();
        while (go && !board_is_button_pressed()) {
            sys_sleep(POLL_MS);
            go = !should_stop() && xrp_time_ms() - t0 < START_WAIT_MS;
        }
        while (go && board_is_button_pressed()) { sys_sleep(POLL_MS); }
        if (go) { sys_sleep(400); }    /* let go before the gyro calibrates */
    }
    if (go && !should_stop() && settle_gyro()) {
        s_start_ms = xrp_time_ms();
        s_was_down = false;
        s_started  = true;
        shell_print("\r@prog start %s\r\n", s_name);
        drivetrain_set_cancel(move_cancelled);
        r = xvm_run(s_vm, &host);
        drivetrain_set_cancel(NULL);
        xrp_stop_all();
        board_led_set(false);
    }
    switch (r) {
    case XVM_DONE:
        note_last("done");
        break;
    case XVM_STOPPED:
        note_last(s_started ? "stopped" : "stopped before it started");
        break;
    case XVM_ERROR: {
        char num[8];
        itoa((int)s_vm->error_line, num, 10);
        note_last("error ");
        strncat(s_last, num, sizeof(s_last) - strlen(s_last) - 1u);
        strncat(s_last, " ", sizeof(s_last) - strlen(s_last) - 1u);
        strncat(s_last, s_vm->error, sizeof(s_last) - strlen(s_last) - 1u);
        break;
    }
    }
    s_pid = 0u;                        /* a new program may start now */
    shell_print("\r@prog %s\r\n", s_last);
}

/* ---- files -------------------------------------------------------------- */

static bool name_ok(const char *n)
{
    size_t len = strlen(n);
    if (len < 1u || len > NAME_MAX_LEN) { return false; }
    for (; *n != '\0'; n++) {
        bool ok = (*n >= 'a' && *n <= 'z') || (*n >= 'A' && *n <= 'Z') ||
                  (*n >= '0' && *n <= '9') || *n == '_' || *n == '-';
        if (!ok) { return false; }
    }
    return true;
}

static void file_name(char out[FS_NAME_MAX], const char *name)
{
    strcpy(out, name);                 /* name_ok() checked the length */
    strcat(out, ".xpc");
}

static void free_program(void)
{
    if (s_vm != NULL)   { kfree(s_vm);   s_vm   = NULL; }
    if (s_data != NULL) { kfree(s_data); s_data = NULL; }
}

static const char *load(const char *name)
{
    if (!name_ok(name)) { return "bad program name"; }
    char file[FS_NAME_MAX];
    file_name(file, name);
    int fd = vfs_open(file, VFS_O_RDONLY);
    if (fd < 0) { return "there is no program with that name"; }

    /* The header gives the file's size: take only the memory it needs. */
    free_program();
    uint8_t     head[XVM_HEADER_SIZE];
    uint32_t    size = 0u;
    const char *err  = "cannot read the program";
    if (vfs_read(fd, head, XVM_HEADER_SIZE) == (int)XVM_HEADER_SIZE) {
        size = (uint32_t)head[6] | ((uint32_t)head[7] << 8);
        err  = (size >= XVM_HEADER_SIZE && size <= XVM_MAX_FILE)
               ? NULL : "the program file is damaged";
    }
    if (err == NULL) {
        s_vm   = (xvm_t *)kmalloc(sizeof(xvm_t));
        s_data = (uint8_t *)kmalloc(size);
        err    = "the robot is out of memory";
    }
    if (s_vm != NULL && s_data != NULL) {
        memcpy(s_data, head, XVM_HEADER_SIZE);
        uint32_t rest  = size - XVM_HEADER_SIZE;
        uint8_t  extra;                /* the file must end where it says */
        bool     whole = (rest == 0u ||
                          vfs_read(fd, s_data + XVM_HEADER_SIZE, rest) == (int)rest) &&
                         vfs_read(fd, &extra, 1u) == 0;
        err = whole ? xvm_load(s_vm, s_data, size) : "the program file is damaged";
    }
    (void)vfs_close(fd);
    if (err != NULL) { free_program(); }
    return err;
}

const char *prog_start(const char *name, prog_when_t when)
{
    if (prog_is_running()) { return "a program is already running"; }
    const char *err = load(name);
    if (err != NULL) { return err; }

    strcpy(s_name, name);
    s_when       = when;
    s_stop       = false;
    s_started    = false;
    s_was_down   = false;
    s_stop_count = xrp_stop_count();
    note_last(LAST_RUNNING);

    uint32_t pid = task_alloc_pid(PID_RANGE_RUN);
    pcb_t *proc = task_create_process("prog", pid);
    if (proc == NULL) {
        note_last("did not start");
        return "too many apps are running";
    }
    s_serial = task_process_serial(pid);
    s_pid    = pid;                    /* before the thread can clear it */
    if (task_create_thread(proc, "prog", prog_thread, NULL,
                           PROG_PRIORITY, PROG_STACK) == NULL) {
        s_pid = 0u;
        task_free_process(proc);
        note_last("did not start");
        return "the robot is out of memory";
    }
    return NULL;
}

/* ---- receiving a program ------------------------------------------------ */

#define E_FULL "the robot's storage is full: remove a program with prog rm"

static uint8_t *s_rx;                  /* NULL = not receiving */
static uint32_t s_rx_size, s_rx_len;
static char     s_rx_name[NAME_MAX_LEN + 1u];

static void rx_end(void)
{
    if (s_rx != NULL) { kfree(s_rx); s_rx = NULL; }
}

static const char *rx_begin(const char *name, uint32_t size)
{
    rx_end();
    if (!name_ok(name)) { return "bad program name"; }
    if (size < XVM_HEADER_SIZE || size > XVM_MAX_FILE) { return "bad program size"; }
    /* Only one program in memory at a time: a big one needs much of the heap.
     * A running program needs its own, and could not be replaced anyway. */
    if (prog_is_running()) { return "a program is running: stop it first"; }
    free_program();
    s_rx = (uint8_t *)kmalloc(size);
    if (s_rx == NULL) { return "the robot is out of memory"; }
    strcpy(s_rx_name, name);
    s_rx_size = size;
    s_rx_len  = 0u;
    return NULL;
}

static int hex_digit(char c)
{
    if (c >= '0' && c <= '9') { return c - '0'; }
    if (c >= 'a' && c <= 'f') { return c - 'a' + 10; }
    if (c >= 'A' && c <= 'F') { return c - 'A' + 10; }
    return -1;
}

static const char *rx_data(uint32_t offset, const char *hex)
{
    if (s_rx == NULL) { return "no program is being sent"; }
    /* A repeat of the last line is fine: its reply may have been lost. */
    if (offset > s_rx_len) { return "part of the program is missing"; }
    size_t n = strlen(hex);
    if (n % 2u != 0u || n / 2u > CHUNK_MAX || offset + n / 2u > s_rx_size) {
        return "bad data";
    }
    for (size_t i = 0; i < n; i += 2u) {
        int hi = hex_digit(hex[i]), lo = hex_digit(hex[i + 1u]);
        if (hi < 0 || lo < 0) { return "bad data"; }
        s_rx[offset + i / 2u] = (uint8_t)(hi * 16 + lo);
    }
    s_rx_len = offset + (uint32_t)(n / 2u);
    return NULL;
}

static const char *rx_finish(uint32_t crc)
{
    if (s_rx == NULL) { return "no program is being sent"; }
    if (s_rx_len != s_rx_size) { return "part of the program is missing"; }
    if (xvm_crc32(s_rx, s_rx_size) != crc) { return "the program was damaged on the way"; }
    if (prog_is_running()) { return "a program is running: stop it first"; }

    /* Never store something that could not run. */
    xvm_t *vm = (xvm_t *)kmalloc(sizeof(xvm_t));
    if (vm == NULL) { return "the robot is out of memory"; }
    const char *err = xvm_load(vm, s_rx, s_rx_size);
    kfree(vm);
    if (err != NULL) { return err; }

    /* The new file is written beside the old one, which stays until the new
     * one is whole: there must be room for all of it, even when replacing. */
    if (fs_free_bytes() < s_rx_size) { return E_FULL; }

    char file[FS_NAME_MAX];
    file_name(file, s_rx_name);
    int fd = vfs_open(file, VFS_O_WRONLY | VFS_O_CREAT | VFS_O_TRUNC);
    if (fd < 0) { return "cannot save: the robot's 64 files may be full"; }
    int wrote = vfs_write(fd, s_rx, s_rx_size);
    if (wrote != (int)s_rx_size) {
        /* fs_close() would keep the part written: drop the file instead. */
        (void)fs_delete(file);
        (void)vfs_close(fd);
        return (wrote >= 0) ? E_FULL : "saving to flash failed";
    }
    return (vfs_close(fd) == 0) ? NULL : "saving to flash failed";   /* writes the flash */
}

/* ---- shell command ------------------------------------------------------ */

static uint32_t s_listed;

static int list_one(const fs_entry_t *e)
{
    size_t n = strlen(e->name);
    if (n > 4u && strcmp(e->name + n - 4u, ".xpc") == 0) {
        shell_print("@prog file %.*s %u\r\n", (int)(n - 4u), e->name, (unsigned)e->size);
        s_listed++;
    }
    return 0;
}

static int cmd_prog(int argc, char **argv)
{
    const char *sub = (argc >= 2) ? argv[1] : "";
    const char *err = NULL;

    if (strcmp(sub, "put") == 0 && argc == 4) {
        err = rx_begin(argv[2], (uint32_t)strtoul(argv[3], NULL, 10));
    } else if (strcmp(sub, "data") == 0 && argc == 4) {
        err = rx_data((uint32_t)strtoul(argv[2], NULL, 10), argv[3]);
    } else if (strcmp(sub, "end") == 0 && argc == 3) {
        err = rx_finish((uint32_t)strtoul(argv[2], NULL, 16));
        rx_end();
    } else if (strcmp(sub, "run") == 0 && (argc == 3 || argc == 4)) {
        err = prog_start(argv[2], argc == 4 && strcmp(argv[3], "now") == 0
                                  ? PROG_NOW : PROG_ON_BUTTON);
    } else if (strcmp(sub, "stop") == 0) {
        prog_stop();
    } else if (strcmp(sub, "status") == 0) {
        bool run = prog_is_running();
        /* A program that ends by itself says how; a killed one cannot. */
        if (!run && strcmp(s_last, LAST_RUNNING) == 0) { note_last("killed"); }
        shell_print("@prog ok status %s %s: %s\r\n", run ? "running" : "idle",
                    s_name[0] != '\0' ? s_name : "-", s_last);
        return 0;
    } else if (strcmp(sub, "info") == 0) {
        float volts = board_get_battery_voltage();
        shell_print("@prog ok info %s|%u.%u.%u|%s|%s|%.2f|%s\r\n", XRPOS_VERSION,
                    (unsigned)PICOOS_VERSION_MAJOR, (unsigned)PICOOS_VERSION_MINOR,
                    (unsigned)PICOOS_VERSION_EDIT, XRP_BOARD_NAME, PICOOS_PLATFORM_STR,
                    (double)volts, volts > XRP_VIN_MOTORS_MIN_V ? "on" : "off");
        return 0;
    } else if (strcmp(sub, "list") == 0) {
        s_listed = 0u;
        fs_list(list_one);
        shell_print("@prog ok list %u\r\n", (unsigned)s_listed);
        return 0;
    } else if (strcmp(sub, "rm") == 0 && argc == 3) {
        char file[FS_NAME_MAX];
        if (!name_ok(argv[2])) {
            err = "bad program name";
        } else if (prog_is_running()) {
            err = "a program is running: stop it first";
        } else {
            file_name(file, argv[2]);
            if (fs_delete(file) < 0) { err = "there is no program with that name"; }
        }
    } else {
        shell_println("prog run <name> [now]   run a program; 'now' skips the button");
        shell_println("prog stop | status | list | info | rm <name>");
        shell_println("prog put <name> <size> | data <offset> <hex> | end <crc32>   (XRP Studio)");
        err = "unknown prog command";
    }

    if (err != NULL) { shell_print("@prog err %s\r\n", err); }
    else             { shell_print("@prog ok %s\r\n", sub); }
    return 0;
}

static const shell_cmd_t s_prog_cmd = { "prog", "Student programs (prog help)", cmd_prog };

void prog_init(void)
{
    (void)shell_register_cmd(&s_prog_cmd);

    int fd = vfs_open(START_UP_NAME ".xpc", VFS_O_RDONLY);
    if (fd < 0) { return; }
    (void)vfs_close(fd);
    const char *err = prog_start(START_UP_NAME, PROG_POWER_ON);
    if (err != NULL) {
        /* Nobody may be watching: keep the reason for `prog status`. */
        strcpy(s_name, START_UP_NAME);
        note_last("did not start: ");
        strncat(s_last, err, sizeof(s_last) - strlen(s_last) - 1u);
    }
}
