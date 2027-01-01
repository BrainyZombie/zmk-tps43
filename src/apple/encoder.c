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

// IQS572 reports a channel count, not independent axes or force. Blend
// area and signal to soften one-channel steps without adding a frame of lag.
// The wired median (4 channels, strength 2268) is near the 5A1 axes.
// Bound broad contacts and keep a pressure floor for light touches.
static void contact_shape(uint8_t *out, const struct point *p) {
    unsigned strength = p->strength > 4800 ? 4800 : p->strength;
    unsigned area = p->area > 8 ? 8 : p->area;
    unsigned extent = area * 600 + strength;   // 0..9600
    out[0] = 80 + (44 * extent + 4800) / 9600; // estimated major axis
    out[1] = 72 + (32 * extent + 4800) / 9600; // estimated minor axis
    out[2] = 8 + (20 * extent + 4800) / 9600;  // contact size
    out[3] = 25 + (strength + 100) / 200;      // relative pressure
}

// Scale about the advertised surface center. For a validated 0..1024 input,
// the largest intermediate is 1024 * 150 * 7612 + 512 * 150 (fits in 32 bits).
// Round once so a full-sized region reproduces the original mapping exactly.
static int centered_axis(int raw, int region_mm, int surface_mm, int span) {
    int position = 512 * surface_mm + (512 - raw) * region_mm;
    return (position * span + 512 * surface_mm) / (1024 * surface_mm);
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
        int x = -3678 + centered_axis(p->x, CONFIG_TPS43_APPLE_WIDTH_MM, 150, 7612);
        int y = 2478 - centered_axis(p->y, CONFIG_TPS43_APPLE_HEIGHT_MM, 90, 5065);
        uint32_t state = lift ? 7 : p->phase == DOWN ? 3 : 4;
        uint32_t packed =
            (x & 8191u) | ((y & 8191u) << 13) | ((2u + p->slot) << 26) | (state << 29);
        uint8_t *b = r->data + HEADER_BYTES + j * RECORD_BYTES;
        for (unsigned k = 0; k < 4; k++)
            b[k] = packed >> (8 * k);
        if (!lift)
            contact_shape(b + 4, p);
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

// Keep the current coordinates, shape and ID, including on the first
// observation of a contact. Only change the state bits of arriving fingers.
bool apple_approach(struct report *r, uint32_t ms) {
    bool found = false;
    for (unsigned i = HEADER_BYTES; i < r->len; i += RECORD_BYTES) {
        if ((r->data[i + 3] >> 5) == 3) {
            r->data[i + 3] ^= (3u ^ 1u) << 5;
            found = true;
        }
    }
    if (found)
        stamp(r, ms);
    return found;
}

// Called on the accepted approach report. A simultaneous lift was already
// delivered in that report. Do not send it twice or allocate new IDs.
void apple_make(struct report *r, uint32_t ms) {
    unsigned out = HEADER_BYTES;
    for (unsigned i = HEADER_BYTES; i < r->len; i += RECORD_BYTES) {
        unsigned state = r->data[i + 3] >> 5;
        if (state == 7)
            continue;
        if (state == 1)
            r->data[i + 3] ^= (1u ^ 3u) << 5;
        if (out != i)
            memcpy(r->data + out, r->data + i, RECORD_BYTES);
        out += RECORD_BYTES;
    }
    r->len = out;
    stamp(r, ms);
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
