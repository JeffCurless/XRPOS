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
 * xvm_run.c — run .xpc files on the PC with a pretend robot, for the tests.
 *
 *   xvm_run <max_ms> <file.xpc>...     prints one trace per file
 *
 * The trace lists every robot call and printed line, then how it ended.
 */

#include "vm/xvm.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef struct {
    uint32_t ms, max_ms, calls;
} robot_t;

static bool tick(void *ctx, uint32_t ms)
{
    robot_t *r = ctx;
    r->ms += ms;
    return r->ms <= r->max_ms;
}

static uint32_t bits(float f)
{
    uint32_t u;
    memcpy(&u, &f, sizeof(u));
    return u;
}

static bool call(void *ctx, uint8_t id, const float *args, float *result)
{
    static const uint8_t nargs[] = { 2, 2, 2, 2, 0, 0, 0, 0, 0, 0, 0, 2, 1, 0, 0, 1, 0, 0 };
    robot_t *r = ctx;
    printf("call %d", (int)id);
    for (int i = 0; i < nargs[id]; i++) { printf(" %08x", (unsigned)bits(args[i])); }
    printf("\n");
    /* Made-up sensor readings that change on every call. */
    *result = (float)((r->calls++ * 37u) % 101u) / 4.0f;
    return tick(ctx, 10u);
}

static void print(void *ctx, const char *text, uint32_t len, bool eol)
{
    (void)ctx;
    fwrite(text, 1, len, stdout);
    if (eol) { printf("\n"); }
}

int main(int argc, char **argv)
{
    if (argc < 3) { return 2; }
    for (int i = 2; i < argc; i++) {
        FILE *f = fopen(argv[i], "rb");
        if (f == NULL) { return 2; }
        static uint8_t file[XVM_MAX_FILE + 1u];
        size_t n = fread(file, 1, sizeof(file), f);
        fclose(f);

        /* Exact-size copy, so the address sanitizer sees any overrun. */
        uint8_t *data = malloc(n ? n : 1u);
        xvm_t   *vm   = malloc(sizeof(xvm_t));
        if (data == NULL || vm == NULL) { return 2; }
        memcpy(data, file, n);
        robot_t r = { 0u, (uint32_t)strtoul(argv[1], NULL, 10), 0u };
        xvm_host_t host = { call, tick, print, &r };
        const char *bad = xvm_load(vm, data, (uint32_t)n);
        if (bad != NULL) {
            printf("refused %s\n", bad);
        } else {
            switch (xvm_run(vm, &host)) {
            case XVM_DONE:    printf("done %u\n", (unsigned)r.ms); break;
            case XVM_STOPPED: printf("stopped\n"); break;
            case XVM_ERROR:   printf("error %u %s\n", (unsigned)vm->error_line, vm->error); break;
            }
        }
        printf("=====\n");
        free(vm);
        free(data);
    }
    return 0;
}
