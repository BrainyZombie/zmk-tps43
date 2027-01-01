// SPDX-License-Identifier: GPL-3.0-only
#include "features.h"
#include <string.h>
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
