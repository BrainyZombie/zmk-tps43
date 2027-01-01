// SPDX-License-Identifier: GPL-3.0-only
#pragma once
#include "track.h"
#include <stddef.h>

enum {
    HEADER_BYTES = 11,
    RECORD_BYTES = 9,
    TOUCH_BYTES = HEADER_BYTES + SLOTS * RECORD_BYTES,
    TOUCH_MTU = TOUCH_BYTES + 3
};
struct apple_slot {
    uint32_t source;
    uint8_t id;
};
struct encoder {
    struct apple_slot slot[SLOTS];
    uint8_t next;
};
struct report {
    uint8_t data[TOUCH_BYTES], len;
    bool active;
};

// Returns false on discontinuity or CANCEL. Caller must abandon the session.
bool apple_frame(struct encoder *e, const struct frame *f, struct report *out);
// 5A3 splits one measured DOWN into two host reports. No additional scan.
bool apple_approach(struct report *r, uint32_t ms);
void apple_make(struct report *r, uint32_t ms);
void apple_tail(struct report *r, unsigned stage, uint32_t ms);
