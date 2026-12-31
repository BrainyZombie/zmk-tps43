// SPDX-License-Identifier: GPL-3.0-only
#pragma once
#include <stdint.h>
#include <stddef.h>
#include <stdbool.h>

enum trace { SCROLL, REVERSE, SPREAD, PINCH, LEFT, RIGHT, PEEK, OVERLAP, INVALID };
enum { STEP_MS = 8, MAX_TOUCH = 38, MAX_FEATURE = 71 };
enum trace parse_trace(const char *name);
unsigned steps(enum trace trace);
unsigned fingers(enum trace trace);
size_t frame(enum trace trace, unsigned index, unsigned first_id, uint32_t ms, uint8_t *out);
struct features {
    uint8_t query, mode;
};
void feature_write(struct features *state, uint8_t id, uint8_t value);
size_t feature_read(const struct features *state, uint8_t id, uint8_t *out);
