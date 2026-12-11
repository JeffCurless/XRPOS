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
 * xvm.h — interpreter for student programs (.xpc files).
 *
 * Portable C: no Pico SDK or picoOS calls, so it also builds on a PC for
 * testing.  studio/xrpstudio/pcode.py describes the file format, and vm.py in
 * the same folder is the same interpreter in Python.  The two must behave
 * identically: change both together, then run the tests in studio/.
 *
 * Every index, jump and stack access is checked, so a damaged program ends
 * with an error and never touches memory it does not own.
 */

#ifndef XVM_H
#define XVM_H

#include <stdbool.h>
#include <stdint.h>

/* The largest program.  The file's 16-bit size and addresses would allow 65535
 * bytes; the robot holds the whole program in RAM, so keep plenty of the heap
 * free.  The same number as MAX_FILE in studio/xrpstudio/pcode.py. */
#define XVM_MAX_FILE     32768u
#define XVM_HEADER_SIZE     20u
#define XVM_STACK_MAX      128
#define XVM_CALL_MAX        16
#define XVM_GLOBALS_MAX     64
#define XVM_INSTR_PER_MS   200u
#define XVM_FLAG_USES_BUTTON 0x01u

/* Function ids: the same numbers as studio/xrpstudio/lang.py. */
enum {
    XVM_DRIVE = 0, XVM_TURN, XVM_SET_SPEED, XVM_SET_EFFORT, XVM_STOP,
    XVM_DISTANCE, XVM_LINE_LEFT, XVM_LINE_RIGHT, XVM_YAW, XVM_HEADING,
    XVM_RESET_YAW, XVM_SERVO, XVM_LED, XVM_BUTTON, XVM_WAIT_BUTTON,
    XVM_WAIT, XVM_TIME, XVM_BATTERY,
    XVM_ABS = 32, XVM_MIN, XVM_MAX, XVM_INT, XVM_ROUND
};
#define XVM_DISTANCE_NONE 999.0f

/* What the interpreter needs from the robot.  A function that returns false
 * ends the program (XVM_STOPPED). */
typedef struct {
    /* Do robot function `id` and set *result. */
    bool (*call)(void *ctx, uint8_t id, const float *args, float *result);
    /* Let `ms` milliseconds pass. */
    bool (*tick)(void *ctx, uint32_t ms);
    /* Output: `len` bytes.  `eol` is true for the last piece of a line. */
    void (*print)(void *ctx, const char *text, uint32_t len, bool eol);
    void *ctx;
} xvm_host_t;

typedef enum { XVM_DONE = 0, XVM_STOPPED, XVM_ERROR } xvm_result_t;

typedef struct {
    uint16_t ret;       /* where the caller continues */
    uint16_t bp;        /* the caller's first local on the stack */
    uint8_t  func;      /* the caller */
} xvm_frame_t;

typedef struct {
    /* The program; pointers into the caller's buffer. */
    const uint8_t *consts, *funcs, *strings, *code, *lines;
    uint32_t       code_len;
    uint16_t       nlines;
    uint8_t        nglobals, nfuncs, nconsts, nstrings, flags;

    /* Running state. */
    float          stack[XVM_STACK_MAX + 1];
    float          globals[XVM_GLOBALS_MAX];
    xvm_frame_t    frames[XVM_CALL_MAX];
    char           out[96];
    uint32_t       out_len;

    /* After XVM_ERROR. */
    uint16_t       error_line;
    char           error[96];
} xvm_t;

/* xvm_load — check a program and get ready to run it.  `data` must stay valid
 *            while the program is used.  Returns NULL, or why it was refused. */
const char *xvm_load(xvm_t *vm, const uint8_t *data, uint32_t size);

/* xvm_run — run a loaded program to its end, from the start each time. */
xvm_result_t xvm_run(xvm_t *vm, const xvm_host_t *host);

/* CRC-32 as used by zip and Python's zlib.crc32. */
uint32_t xvm_crc32(const uint8_t *data, uint32_t len);

/* Time limits for the blocking moves, shared with the simulator. */
static inline uint32_t xvm_drive_timeout_ms(float cm)
{
    return 3000u + (uint32_t)((cm < 0.0f ? -cm : cm) * 200.0f);
}
static inline uint32_t xvm_turn_timeout_ms(float deg)
{
    return 3000u + (uint32_t)((deg < 0.0f ? -deg : deg) * 30.0f);
}

#endif /* XVM_H */
