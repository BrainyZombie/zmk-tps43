// SPDX-License-Identifier: GPL-3.0-only
#include "encoder.h"
#include <string.h>

static void stamp(struct report *r, uint32_t ms) {
    r->data[6] = r->active ? 3 : 2;
    r->data[7] = 0x31;
    uint32_t clock = (ms << 3) | 4;
    for (unsigned i = 0; i < 3; i++)
        r->data[8 + i] = clock >> (8 * i);
}

// Reserve existing IDs through the whole scan, including simultaneous lifts.
static uint8_t allocate(struct encoder *e) {
    for (;;) {
        e->next = e->next % 15 + 1;
        unsigned i = 0;
        while (i < SLOTS && e->slot[i].id != e->next)
            i++;
        if (i == SLOTS)
            return e->next;
    }
}

bool apple_frame(struct encoder *e, const struct frame *f, struct report *r) {
    if (f->error || f->n > SLOTS)
        return false;
    struct encoder next = *e;
    *r = (struct report){.len = HEADER_BYTES + RECORD_BYTES * f->n};
    unsigned seen = 0, lifted = 0, active = 0;
    for (unsigned j = 0; j < f->n; j++) {
        const struct point *p = &f->events[j];
        if (p->slot >= SLOTS || !p->id || p->phase >= CANCEL || p->x > 1024 || p->y > 1024 ||
            (seen & (1u << p->slot)))
            return false;
        seen |= 1u << p->slot;
        struct apple_slot *s = &next.slot[p->slot];
        if (p->phase == DOWN) {
            if (s->source)
                return false;
            s->id = allocate(&next);
            s->source = p->id;
        } else if (s->source != p->id)
            return false;

        bool lift = p->phase == LIFT;
        if (lift)
            lifted |= 1u << p->slot;
        else
            active++;
        // Same 180 degree projection as the wired viewer, then Y positive up.
        int x = -3678 + ((1024 - p->x) * 7612 + 512) / 1024;
        int y = 2478 - ((1024 - p->y) * 5065 + 512) / 1024;
        uint32_t state = lift ? 7 : p->phase == DOWN ? 3 : 4;
        uint32_t packed =
            (x & 8191u) | ((y & 8191u) << 13) | ((2u + p->slot) << 26) | (state << 29);
        uint8_t *b = r->data + HEADER_BYTES + j * RECORD_BYTES;
        for (unsigned k = 0; k < 4; k++)
            b[k] = packed >> (8 * k);
        if (!lift)
            memcpy(b + 4, (uint8_t[]){0x66, 0x58, 0x17, 0x25}, 4);
        b[8] = 0x80 | s->id;
    }
    if (active > 4)
        return false;
    for (unsigned i = 0; i < SLOTS; i++) {
        if (next.slot[i].source && !(seen & (1u << i)))
            return false;
        if (lifted & (1u << i))
            next.slot[i] = (struct apple_slot){0};
    }
    *e = next;
    r->active = active != 0;
    stamp(r, f->time_us / 1000);
    return true;
}

// After the measured final lift, repeat at +10, clear the first record at
// +10, then send a bare header at +20 and every 8 ms through the idle tail.
void apple_tail(struct report *r, unsigned stage, uint32_t ms) {
    if (stage == 2)
        r->data[HEADER_BYTES + 3] &= 3;
    if (stage >= 3)
        r->len = HEADER_BYTES;
    stamp(r, ms);
}
