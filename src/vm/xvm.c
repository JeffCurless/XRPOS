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
 * xvm.c — interpreter for student programs.  See xvm.h.
 */

#include "vm/xvm.h"

#include <float.h>
#include <math.h>
#include <string.h>

/* Same order as OPS in studio/xrpstudio/pcode.py. */
enum {
    OP_HALT = 0, OP_CONST, OP_INT, OP_LDG, OP_STG, OP_LDL, OP_STL, OP_POP,
    OP_ADD, OP_SUB, OP_MUL, OP_DIV, OP_FDIV, OP_MOD, OP_POW, OP_NEG, OP_NOT,
    OP_EQ, OP_NE, OP_LT, OP_LE, OP_GT, OP_GE,
    OP_JMP, OP_JZ, OP_JZK, OP_JNZK, OP_CALL, OP_RET, OP_SYS,
    OP_FORPREP, OP_FORNEXT, OP_PSTR, OP_PNUM, OP_PFIX, OP_PNL,
    OP_COUNT
};

/* Operand bytes after each opcode. */
static const uint8_t s_operands[OP_COUNT] = {
    [OP_CONST] = 1, [OP_INT] = 1, [OP_LDG] = 1, [OP_STG] = 1, [OP_LDL] = 1,
    [OP_STL] = 1, [OP_JMP] = 2, [OP_JZ] = 2, [OP_JZK] = 2, [OP_JNZK] = 2,
    [OP_CALL] = 1, [OP_SYS] = 1, [OP_FORPREP] = 1, [OP_FORNEXT] = 3,
    [OP_PSTR] = 1, [OP_PFIX] = 1,
};

#define BIG       FLT_MAX          /* no limit */
#define WHOLE_MAX 16777216.0f      /* past this a float cannot count in ones */

typedef struct {
    const char *name;
    float       lo, hi;
    bool        whole;
} arg_t;

typedef struct {
    const char *name;              /* NULL = no such function */
    uint8_t     nargs;
    arg_t       args[2];
} func_t;

/* The same names and limits as studio/xrpstudio/lang.py. */
static const func_t s_funcs[] = {
    [XVM_DRIVE]       = { "drive", 2, { { "cm", -1000.0f, 1000.0f, false },
                                        { "effort", 0.1f, 1.0f, false } } },
    [XVM_TURN]        = { "turn", 2, { { "degrees", -3600.0f, 3600.0f, false },
                                       { "effort", 0.1f, 1.0f, false } } },
    [XVM_SET_SPEED]   = { "set_speed", 2, { { "left", -100.0f, 100.0f, false },
                                            { "right", -100.0f, 100.0f, false } } },
    [XVM_SET_EFFORT]  = { "set_effort", 2, { { "left", -1.0f, 1.0f, false },
                                             { "right", -1.0f, 1.0f, false } } },
    [XVM_STOP]        = { "stop", 0, { { 0 } } },
    [XVM_DISTANCE]    = { "distance", 0, { { 0 } } },
    [XVM_LINE_LEFT]   = { "line_left", 0, { { 0 } } },
    [XVM_LINE_RIGHT]  = { "line_right", 0, { { 0 } } },
    [XVM_YAW]         = { "yaw", 0, { { 0 } } },
    [XVM_HEADING]     = { "heading", 0, { { 0 } } },
    [XVM_RESET_YAW]   = { "reset_yaw", 0, { { 0 } } },
    [XVM_SERVO]       = { "servo", 2, { { "number", 1.0f, 2.0f, true },
                                        { "degrees", 0.0f, 200.0f, false } } },
    [XVM_LED]         = { "led", 1, { { "on", -BIG, BIG, false } } },
    [XVM_BUTTON]      = { "button", 0, { { 0 } } },
    [XVM_WAIT_BUTTON] = { "wait_button", 0, { { 0 } } },
    [XVM_WAIT]        = { "wait", 1, { { "seconds", 0.0f, 3600.0f, false } } },
    [XVM_TIME]        = { "time", 0, { { 0 } } },
    [XVM_BATTERY]     = { "battery", 0, { { 0 } } },
    [XVM_ABS]         = { "abs", 1, { { "x", -BIG, BIG, false } } },
    [XVM_MIN]         = { "min", 2, { { "a", -BIG, BIG, false },
                                      { "b", -BIG, BIG, false } } },
    [XVM_MAX]         = { "max", 2, { { "a", -BIG, BIG, false },
                                      { "b", -BIG, BIG, false } } },
    [XVM_INT]         = { "int", 1, { { "x", -BIG, BIG, false } } },
    [XVM_ROUND]       = { "round", 1, { { "x", -BIG, BIG, false } } },
};
#define N_FUNCS (sizeof(s_funcs) / sizeof(s_funcs[0]))

static const char E_DAMAGED[] = "the program file is damaged";
static const char E_ZERO[]    = "cannot divide by zero";
static const char E_BIG[]     = "the answer is too big";
static const char E_MEMORY[]  = "the program needs too much memory here";

/* ---- small helpers ------------------------------------------------------ */

static uint16_t get16(const uint8_t *p)
{
    return (uint16_t)(p[0] | (p[1] << 8));
}

static uint32_t get32(const uint8_t *p)
{
    return (uint32_t)get16(p) | ((uint32_t)get16(p + 2) << 16);
}

static float getf(const uint8_t *p)
{
    uint32_t u = get32(p);
    float f;
    memcpy(&f, &u, sizeof(f));
    return f;
}

uint32_t xvm_crc32(const uint8_t *data, uint32_t len)
{
    uint32_t crc = 0xFFFFFFFFu;
    for (uint32_t i = 0; i < len; i++) {
        crc ^= data[i];
        for (int b = 0; b < 8; b++) {
            crc = (crc >> 1) ^ ((crc & 1u) ? 0xEDB88320u : 0u);
        }
    }
    return ~crc;
}

/* NaN marks a variable that has no value yet; no calculation can make one. */
static bool unset(float v) { return v != v; }

/* ---- text ---------------------------------------------------------------
 *
 * Numbers are formatted here, not with printf: the Pico's own printf and a
 * PC's do not agree on %g, and the simulator must print what the robot does.
 */

typedef struct {
    char    *buf;
    uint32_t len, cap;             /* cap leaves room for the NUL */
} text_t;

static void put(text_t *t, char c)
{
    if (t->len < t->cap) { t->buf[t->len++] = c; }
}

static void puts_(text_t *t, const char *s)
{
    while (*s != '\0') { put(t, *s++); }
}

static void put_uint(text_t *t, uint64_t v, int min_digits)
{
    char d[20];
    int  n = 0;
    while (v != 0u || n < min_digits) {
        d[n++] = (char)('0' + (int)(v % 10u));
        v /= 10u;
    }
    while (n > 0) { put(t, d[--n]); }
}

/* Nearest whole number, halves to even, like Python's formatting. */
static uint64_t round_even(double v)
{
    uint64_t n = (uint64_t)v;
    double   d = v - (double)n;
    if (d > 0.5 || (d == 0.5 && (n & 1u) != 0u)) { n++; }
    return n;
}

static double pow10_(int n)
{
    double r = 1.0;
    while (n-- > 0) { r *= 10.0; }
    return r;
}

static double scale10(double v, int n)
{
    return (n >= 0) ? v * pow10_(n) : v / pow10_(-n);
}

/* put_num — Python's "%.6g". */
static void put_num(text_t *t, float f)
{
    if (f == 0.0f) { put(t, '0'); return; }
    double v = (double)f;
    if (v < 0.0) { put(t, '-'); v = -v; }

    int    e = 0;                  /* v = d.ddddd x 10^e */
    double w = v;
    while (w >= 10.0) { w /= 10.0; e++; }
    while (w < 1.0)   { w *= 10.0; e--; }
    uint64_t m = round_even(scale10(v, 5 - e));
    if (m < 100000u)   { e--; m = round_even(scale10(v, 5 - e)); }
    if (m >= 1000000u) { e++; m = round_even(scale10(v, 5 - e)); }

    int digits = 6;
    while (digits > 1 && m % 10u == 0u) { m /= 10u; digits--; }

    if (e < -4 || e >= 6) {        /* 1.23457e+06 */
        char d[8];
        for (int i = digits - 1; i >= 0; i--) { d[i] = (char)('0' + (int)(m % 10u)); m /= 10u; }
        put(t, d[0]);
        if (digits > 1) { put(t, '.'); }
        for (int i = 1; i < digits; i++) { put(t, d[i]); }
        put(t, 'e');
        put(t, e < 0 ? '-' : '+');
        put_uint(t, (uint64_t)(e < 0 ? -e : e), 2);
        return;
    }
    int places = digits - 1 - e;   /* digits after the point */
    if (places <= 0) {
        put_uint(t, m, 1);
        for (int i = places; i < 0; i++) { put(t, '0'); }
        return;
    }
    uint64_t p = 1u;
    for (int i = 0; i < places; i++) { p *= 10u; }
    put_uint(t, m / p, 1);
    put(t, '.');
    put_uint(t, m % p, places);
}

/* put_fix — Python's "%.<places>f"; huge numbers as put_num. */
static void put_fix(text_t *t, float f, int places)
{
    if (f >= 1.0e12f || f <= -1.0e12f) { put_num(t, f); return; }
    double v = (double)f;
    if (v < 0.0) { put(t, '-'); v = -v; }
    uint64_t p = 1u;
    for (int i = 0; i < places; i++) { p *= 10u; }
    uint64_t n = round_even(v * (double)p);
    put_uint(t, n / p, 1);
    if (places > 0) {
        put(t, '.');
        put_uint(t, n % p, places);
    }
}

/* ---- loading ------------------------------------------------------------ */

const char *xvm_load(xvm_t *vm, const uint8_t *data, uint32_t size)
{
    memset(vm, 0, sizeof(*vm));
    if (size < XVM_HEADER_SIZE || memcmp(data, "XVM1", 4) != 0) {
        return "not an XRP program";
    }
    if (data[4] != 1u) { return "made by a different version of XRP Studio"; }
    if (size > XVM_MAX_FILE || get16(data + 6) != size ||
        get32(data + 8) != xvm_crc32(data + 12, size - 12u)) {
        return E_DAMAGED;
    }
    vm->flags    = data[5];
    vm->nglobals = data[12];
    vm->nfuncs   = data[13];
    vm->nconsts  = data[14];
    vm->nstrings = data[15];
    vm->code_len = get16(data + 16);
    vm->nlines   = get16(data + 18);

    uint32_t o = XVM_HEADER_SIZE;
    vm->consts = data + o;
    o += 4u * vm->nconsts;
    vm->funcs = data + o;
    o += 4u * vm->nfuncs;
    vm->strings = data + o;
    for (uint32_t i = 0; i < vm->nstrings; i++) {
        if (o >= size) { return E_DAMAGED; }
        o += 1u + data[o];
    }
    vm->code = data + o;
    o += vm->code_len;
    vm->lines = data + o;
    o += 4u * vm->nlines;
    if (o != size || vm->nfuncs == 0u || vm->nglobals > XVM_GLOBALS_MAX) {
        return E_DAMAGED;
    }

    for (uint32_t i = 0; i < vm->nconsts; i++) {
        if (!isfinite(getf(vm->consts + 4u * i))) { return E_DAMAGED; }
    }
    for (uint32_t i = 0; i < vm->nfuncs; i++) {
        const uint8_t *f = vm->funcs + 4u * i;
        if (get16(f) >= vm->code_len || f[2] > f[3] || f[3] > XVM_STACK_MAX) {
            return E_DAMAGED;
        }
    }
    if (vm->funcs[2] != 0u) { return E_DAMAGED; }    /* main takes nothing */
    return NULL;
}

/* ---- arithmetic: each returns NULL or an error -------------------------- */

static const char *finish(float v, float *out)
{
    if (!isfinite(v)) { return E_BIG; }
    /* The RP2040 has no denormals; drop them on the PC too. */
    *out = (v > -FLT_MIN && v < FLT_MIN) ? 0.0f : v;
    return NULL;
}

static const char *do_div(float a, float b, float *out)
{
    return (b == 0.0f) ? E_ZERO : finish(a / b, out);
}

static const char *do_mod(float a, float b, float *out)
{
    if (b == 0.0f) { return E_ZERO; }
    float m = fmodf(a, b);
    if (m != 0.0f && (m < 0.0f) != (b < 0.0f)) { m += b; }
    return finish(m, out);
}

static const char *do_fdiv(float a, float b, float *out)
{
    float m, q;
    const char *e = do_mod(a, b, &m);
    if (e == NULL) { e = finish(a - m, &q); }
    if (e == NULL) { e = finish(q / b, &q); }
    if (e == NULL) { e = finish(q + 0.5f, &q); }
    if (e == NULL) { *out = floorf(q); }
    return e;
}

static const char *do_pow(float a, float b, float *out)
{
    if (b != floorf(b) || b > 32.0f || b < -32.0f) {
        return "** only works with whole powers from -32 to 32";
    }
    int   n = (int)(b < 0.0f ? -b : b);
    float r = 1.0f;
    for (int i = 0; i < n; i++) {
        const char *e = finish(r * a, &r);
        if (e != NULL) { return e; }
    }
    if (b < 0.0f) { return do_div(1.0f, r, out); }
    *out = r;
    return NULL;
}

static const char *binary(uint8_t op, float a, float b, float *out)
{
    switch (op) {
    case OP_ADD:  return finish(a + b, out);
    case OP_SUB:  return finish(a - b, out);
    case OP_MUL:  return finish(a * b, out);
    case OP_DIV:  return do_div(a, b, out);
    case OP_FDIV: return do_fdiv(a, b, out);
    case OP_MOD:  return do_mod(a, b, out);
    case OP_POW:  return do_pow(a, b, out);
    case OP_EQ:   *out = (a == b) ? 1.0f : 0.0f; return NULL;
    case OP_NE:   *out = (a != b) ? 1.0f : 0.0f; return NULL;
    case OP_LT:   *out = (a <  b) ? 1.0f : 0.0f; return NULL;
    case OP_LE:   *out = (a <= b) ? 1.0f : 0.0f; return NULL;
    case OP_GT:   *out = (a >  b) ? 1.0f : 0.0f; return NULL;
    default:      *out = (a >= b) ? 1.0f : 0.0f; return NULL;
    }
}

static float round_half_even(float x)
{
    float f = floorf(x);
    float d = x - f;
    if (d > 0.5f || (d == 0.5f && fmodf(f, 2.0f) != 0.0f)) { f += 1.0f; }
    return f;
}

/* ---- running ------------------------------------------------------------ */

static void flush_out(xvm_t *vm, const xvm_host_t *host, bool eol)
{
    host->print(host->ctx, vm->out, vm->out_len, eol);
    vm->out_len = 0u;
}

static void out_bytes(xvm_t *vm, const xvm_host_t *host, const char *s, uint32_t n)
{
    for (uint32_t i = 0; i < n; i++) {
        if (vm->out_len == sizeof(vm->out)) { flush_out(vm, host, false); }
        vm->out[vm->out_len++] = s[i];
    }
}

static void set_error(xvm_t *vm, uint32_t pc, const char *msg)
{
    text_t t = { vm->error, 0u, sizeof(vm->error) - 1u };
    if (msg != vm->error) {
        puts_(&t, msg);
        vm->error[t.len] = '\0';
    }
    vm->error_line = 0u;
    for (uint32_t i = 0; i < vm->nlines; i++) {
        const uint8_t *l = vm->lines + 4u * i;
        if (get16(l) > pc) { break; }
        vm->error_line = get16(l + 2);
    }
}

/* Check a call's arguments.  The message is built in vm->error. */
static const char *check_args(xvm_t *vm, const func_t *f, const float *args)
{
    text_t t = { vm->error, 0u, sizeof(vm->error) - 1u };
    for (uint32_t i = 0; i < f->nargs; i++) {
        const arg_t *a = &f->args[i];
        bool fraction = a->whole && args[i] != floorf(args[i]);
        if (!fraction && args[i] >= a->lo && args[i] <= a->hi) { continue; }
        puts_(&t, f->name);
        puts_(&t, "(): ");
        puts_(&t, a->name);
        if (fraction) {
            puts_(&t, " must be a whole number");
        } else {
            puts_(&t, " must be between ");
            put_num(&t, a->lo);
            puts_(&t, " and ");
            put_num(&t, a->hi);
            puts_(&t, ", not ");
            put_num(&t, args[i]);
        }
        vm->error[t.len] = '\0';
        return vm->error;
    }
    return NULL;
}

#define FAIL(msg)  do { set_error(vm, at, (msg)); return XVM_ERROR; } while (0)
/* At least n working values on the stack, above the local variables. */
#define NEED(n)    do { if (sp - floor_ < (n)) { FAIL(E_DAMAGED); } } while (0)
#define PUSH(v)    do { st[sp++] = (v); } while (0)

xvm_result_t xvm_run(xvm_t *vm, const xvm_host_t *host)
{
    const uint8_t *code = vm->code;
    float   *st     = vm->stack;
    uint32_t pc     = get16(vm->funcs);
    uint32_t at     = pc;
    uint32_t count  = 0u;
    int      depth  = 0;
    int      bp     = 0;               /* this function's first local */
    uint8_t  func   = 0u;
    int      nloc   = vm->funcs[3];
    int      floor_ = nloc;            /* first working value */
    int      sp     = nloc;            /* next free stack slot */

    for (int i = 0; i < nloc; i++)            { st[i] = NAN; }
    for (int i = 0; i < XVM_GLOBALS_MAX; i++) { vm->globals[i] = NAN; }
    vm->out_len    = 0u;
    vm->error[0]   = '\0';
    vm->error_line = 0u;

    for (;;) {
        at = pc;
        if (pc >= vm->code_len) { FAIL(E_DAMAGED); }
        uint8_t op = code[pc];
        if (op >= OP_COUNT || pc + 1u + s_operands[op] > vm->code_len) { FAIL(E_DAMAGED); }
        const uint8_t *arg = code + pc + 1u;
        pc += 1u + s_operands[op];

        if (++count >= XVM_INSTR_PER_MS) {
            count = 0u;
            if (!host->tick(host->ctx, 1u)) { return XVM_STOPPED; }
        }

        switch (op) {
        case OP_HALT:
            return XVM_DONE;

        case OP_CONST:
            if (arg[0] >= vm->nconsts) { FAIL(E_DAMAGED); }
            PUSH(getf(vm->consts + 4u * arg[0]));
            break;
        case OP_INT:
            PUSH((float)(int8_t)arg[0]);
            break;

        case OP_LDG:
        case OP_LDL: {
            if (arg[0] >= (op == OP_LDG ? vm->nglobals : nloc)) { FAIL(E_DAMAGED); }
            float v = (op == OP_LDG) ? vm->globals[arg[0]] : st[bp + arg[0]];
            if (unset(v)) { FAIL("a variable is used here before it has a value"); }
            PUSH(v);
            break;
        }
        case OP_STG:
            NEED(1);
            if (arg[0] >= vm->nglobals) { FAIL(E_DAMAGED); }
            vm->globals[arg[0]] = st[--sp];
            break;
        case OP_STL:
            NEED(1);
            if (arg[0] >= nloc) { FAIL(E_DAMAGED); }
            st[bp + arg[0]] = st[--sp];
            break;
        case OP_POP:
            NEED(1);
            sp--;
            break;

        case OP_ADD: case OP_SUB: case OP_MUL: case OP_DIV:
        case OP_FDIV: case OP_MOD: case OP_POW:
        case OP_EQ: case OP_NE: case OP_LT: case OP_LE: case OP_GT: case OP_GE: {
            NEED(2);
            sp--;
            const char *e = binary(op, st[sp - 1], st[sp], &st[sp - 1]);
            if (e != NULL) { FAIL(e); }
            break;
        }
        case OP_NEG:
            NEED(1);
            st[sp - 1] = -st[sp - 1];
            break;
        case OP_NOT:
            NEED(1);
            st[sp - 1] = (st[sp - 1] == 0.0f) ? 1.0f : 0.0f;
            break;

        case OP_JMP:
            pc = get16(arg);
            break;
        case OP_JZ:
            NEED(1);
            if (st[--sp] == 0.0f) { pc = get16(arg); }
            break;
        case OP_JZK:
        case OP_JNZK:
            NEED(1);
            if ((st[sp - 1] == 0.0f) == (op == OP_JZK)) { pc = get16(arg); }
            else { sp--; }
            break;

        case OP_CALL: {
            if (arg[0] == 0u || arg[0] >= vm->nfuncs) { FAIL(E_DAMAGED); }
            const uint8_t *f = vm->funcs + 4u * arg[0];
            NEED(f[2]);
            if (depth >= XVM_CALL_MAX) { FAIL("too many functions inside functions"); }
            int new_bp = sp - f[2];
            if (new_bp + f[3] > XVM_STACK_MAX) { FAIL(E_MEMORY); }
            vm->frames[depth].ret  = (uint16_t)pc;
            vm->frames[depth].bp   = (uint16_t)bp;
            vm->frames[depth].func = func;
            depth++;
            bp     = new_bp;
            func   = arg[0];
            nloc   = f[3];
            floor_ = bp + nloc;
            while (sp < floor_) { PUSH(NAN); }
            pc = get16(f);
            break;
        }
        case OP_RET: {
            NEED(1);
            if (depth == 0) { FAIL(E_DAMAGED); }
            float v = st[sp - 1];
            sp = bp;
            depth--;
            pc     = vm->frames[depth].ret;
            bp     = vm->frames[depth].bp;
            func   = vm->frames[depth].func;
            nloc   = vm->funcs[4u * func + 3u];
            floor_ = bp + nloc;
            PUSH(v);
            break;
        }

        case OP_SYS: {
            uint8_t id = arg[0];
            if (id >= N_FUNCS || s_funcs[id].name == NULL) { FAIL(E_DAMAGED); }
            const func_t *f = &s_funcs[id];
            NEED(f->nargs);
            sp -= f->nargs;
            const float *a = &st[sp];
            const char  *e = check_args(vm, f, a);
            if (e != NULL) { FAIL(e); }
            float v = 0.0f;
            switch (id) {
            case XVM_ABS:   v = (a[0] < 0.0f) ? -a[0] : a[0]; break;
            case XVM_MIN:   v = (a[1] < a[0]) ? a[1] : a[0];  break;
            case XVM_MAX:   v = (a[1] > a[0]) ? a[1] : a[0];  break;
            case XVM_INT:   v = truncf(a[0]);                 break;
            case XVM_ROUND: v = round_half_even(a[0]);        break;
            default:
                if (!host->call(host->ctx, id, a, &v)) { return XVM_STOPPED; }
                break;
            }
            e = finish(v, &v);
            if (e != NULL) { FAIL(e); }
            PUSH(v);
            break;
        }

        case OP_FORPREP:
        case OP_FORNEXT: {
            if (arg[0] + 3 > nloc) { FAIL(E_DAMAGED); }
            float *v = &st[bp + arg[0]];       /* counter, stop, step */
            if (op == OP_FORPREP) {
                for (int i = 0; i < 3; i++) {
                    if (v[i] != floorf(v[i]) || v[i] > WHOLE_MAX || v[i] < -WHOLE_MAX) {
                        FAIL("range() needs whole numbers");
                    }
                }
                if (v[2] == 0.0f) { FAIL("range() cannot count in steps of 0"); }
            } else if (unset(v[0]) || unset(v[1]) || unset(v[2])) {
                FAIL(E_DAMAGED);
            } else if ((v[2] > 0.0f) ? (v[0] < v[1]) : (v[0] > v[1])) {
                PUSH(v[0]);
                const char *e = finish(v[0] + v[2], &v[0]);
                if (e != NULL) { FAIL(e); }
            } else {
                pc = get16(arg + 1);
            }
            break;
        }

        case OP_PSTR: {
            if (arg[0] >= vm->nstrings) { FAIL(E_DAMAGED); }
            const uint8_t *s = vm->strings;
            for (uint32_t i = 0; i < arg[0]; i++) { s += 1u + s[0]; }
            out_bytes(vm, host, (const char *)(s + 1), s[0]);
            break;
        }
        case OP_PNUM:
        case OP_PFIX: {
            NEED(1);
            if (op == OP_PFIX && arg[0] > 6u) { FAIL(E_DAMAGED); }
            char   num[32];
            text_t t = { num, 0u, sizeof(num) };
            sp--;
            if (op == OP_PNUM) { put_num(&t, st[sp]); }
            else               { put_fix(&t, st[sp], arg[0]); }
            out_bytes(vm, host, num, t.len);
            break;
        }
        case OP_PNL:
            flush_out(vm, host, true);
            if (!host->tick(host->ctx, 1u)) { return XVM_STOPPED; }
            break;

        default:
            FAIL(E_DAMAGED);
        }

        if (sp > XVM_STACK_MAX) { FAIL(E_MEMORY); }
    }
}
