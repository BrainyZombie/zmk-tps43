// SPDX-License-Identifier: GPL-3.0-only
#pragma once
#include <stdint.h>
#include <stddef.h>
enum { MAX_FEATURE = 71 };
struct features {
    uint8_t query, mode;
};
void feature_write(struct features *state, uint8_t id, uint8_t value);
size_t feature_read(const struct features *state, uint8_t id, uint8_t *out);
