// SPDX-License-Identifier: GPL-3.0-only
// Synthetic subset of ELAN-Magic-Trackpad and the Corne BLE reference.
// All GATT values omit the report ID. Positions are in mm on a 150 x 90 surface.
#include "protocol.h"
#include <string.h>

enum trace parse_trace(const char *name) {
    static const char *const names[] = {"scroll", "reverse", "spread", "pinch",
                                        "left",   "right",   "peek",   "overlap"};
    for (unsigned i = 0; i < INVALID; i++)
        if (!strcmp(name, names[i]))
            return i;
    return INVALID;
}

unsigned fingers(enum trace t) { return t == LEFT || t == RIGHT || t == PEEK ? 3 : 2; }
unsigned steps(enum trace t) { return t == PEEK ? 180 : fingers(t) == 3 ? 68 : 108; }
static float ease(float x) { return x * x * (3 - 2 * x); }

static void position(enum trace t, unsigned i, unsigned finger, float *x, float *y) {
    float u = i <= 5 ? 0 : (float)(i - 5) / (steps(t) - 6);
    float p = ease(u);
    switch (t) {
    case LEFT:
    case RIGHT:
    case PEEK: {
        float v = (u < 0.5f ? u : 1 - u) * 2.5f;
        float center = t == LEFT    ? 115 - 80 * p
                       : t == RIGHT ? 35 + 80 * p
                                    : 90 - 24 * ease(v > 1 ? 1 : v);
        *x = center - 16 + 16 * finger;
        *y = (float[]){48, 43, 46}[finger];
        break;
    }
    case SPREAD:
    case PINCH: {
        float r = t == SPREAD ? 12 + 34 * p : 46 - 34 * p;
        *x = finger ? 75 + r : 75 - r;
        *y = finger ? 45 - r * 0.3f : 45 + r * 0.3f;
        break;
    }
    default:
        *x = finger ? 85 : 65;
        *y = t == REVERSE ? 22 + 46 * p : 68 - 46 * p;
    }
}

size_t frame(enum trace t, unsigned i, unsigned first_id, uint32_t ms, uint8_t *out) {
    unsigned n = fingers(t), end = steps(t);
    bool lift = i >= end;
    memset(out, 0, MAX_TOUCH);
    out[6] = lift ? 2 : 3;
    out[7] = 0x31;
    uint32_t clock = (ms << 3) | 4;
    for (int j = 0; j < 3; j++)
        out[8 + j] = clock >> (8 * j);
    if (i >= end + 3)
        return 11;
    for (unsigned j = 0; j < n; j++) {
        // Match swap-remove ordering of the reference encoder on lift.
        unsigned f = lift && n == 3 && j ? 3 - j : j;
        float x, y;
        position(t, lift ? end - 1 : i, f, &x, &y);
        int a = -3678 + (int)(x / 150 * 7612 + 0.5f);
        int b = 2478 - (int)(y / 90 * 5065 + 0.5f);
        uint32_t state = lift ? 7 : i ? 4 : 3;
        uint32_t packed = (a & 8191) | ((b & 8191) << 13) | ((2 + f) << 26) | (state << 29);
        uint8_t *rec = out + 11 + 9 * j;
        for (int k = 0; k < 4; k++)
            rec[k] = packed >> (8 * k);
        if (i == end + 2 && !j)
            rec[3] &= 3;
        if (!lift)
            memcpy(rec + 4, (uint8_t[]){0x66, 0x58, 0x17, 0x25}, 4);
        rec[8] = 0x80 | (1 + (first_id - 1 + f) % 15);
    }
    return 11 + 9 * n;
}

// Each record segment includes its ID. GATT reads of individual features skip it.
static const uint8_t family[] = {0xd1, 0x81};
static const uint8_t grid[] = {0xd3, 1, 0x16, 0x1e, 3, 0x95, 0, 0x14, 0x1e, 0x62, 5, 0, 0};
static const uint8_t d0[] = {0xd0, 2, 1, 0, 0x14, 1, 0, 0x1e, 0, 2, 0x14, 2, 1, 0x0e, 2, 0};
static const uint8_t a1[] = {0xa1, 0, 0, 5, 0, 0xfe, 1};
static const uint8_t surface[] = {0xd9, 0x98, 0x3a, 0,    0,    0x28, 0x23, 0,   0,
                                  0x44, 0xe3, 0x52, 0xff, 0xbd, 0x1e, 0xe4, 0x26};
static const uint8_t errors[] = {0x7f, 0, 0, 0, 0};
#define SEG(x) {x, sizeof(x)}
static const struct {
    const uint8_t *bytes;
    uint8_t size;
} parts[] = {SEG(family), SEG(grid), SEG(d0), SEG(a1), SEG(surface), SEG(errors)};
_Static_assert(3 + sizeof(family) + sizeof(grid) + sizeof(d0) + sizeof(a1) + sizeof(surface) +
                       sizeof(errors) + 8 ==
                   MAX_FEATURE,
               "Device record size");

static size_t fixed(uint8_t id, uint8_t *out) {
    if (id == 0xc8) {
        out[0] = 8;
        return 1;
    }
    size_t len = 0;
    if (id == 0xdb) {
        out[len++] = 1;
        out[len++] = 2;
        out[len++] = 0;
    }
    for (size_t i = 0; i < sizeof(parts) / sizeof(parts[0]); i++) {
        const uint8_t *data = parts[i].bytes;
        uint8_t size = parts[i].size;
        if (id == data[0]) {
            memcpy(out, data + 1, size - 1);
            return size - 1;
        }
        if (id == 0xdb) {
            if (data != family && data != errors) {
                out[len++] = size;
                out[len++] = 0;
            }
            memcpy(out + len, data, size);
            len += size;
        }
    }
    return len;
}

void feature_write(struct features *s, uint8_t id, uint8_t value) {
    if (id == 1)
        s->query = value;
    if (id == 2)
        s->mode = value;
}

size_t feature_read(const struct features *s, uint8_t id, uint8_t *out) {
    if (id == 0 || id == 2) {
        out[0] = id ? s->mode : 1;
        return 1;
    }
    if (id == 1) {
        size_t len = fixed(s->query, out);
        if (!len)
            return 0;
        memcpy(out, (uint8_t[]){s->query, 0, len, 0}, 4);
        return 4;
    }
    return fixed(id, out);
}
