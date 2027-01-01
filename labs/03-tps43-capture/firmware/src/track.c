#include "track.h"
#include <string.h>

// IQS5xx B000 section 5.2.6. A slot stays assigned until the contact lifts.
// Validate the entire sample before advancing any contact.
static enum validity decode(struct point p[SLOTS], struct limits lim, const uint8_t *r) {
    if (memcmp(r, lim.identity, sizeof lim.identity))
        return ALIGNMENT;
    r += 12; // cycle time at 0x000c
    if (r[3] & 0x80)
        return RESET_SEEN;
    if (r[3] & 0x78)
        return TUNING;
    if ((r[3] & 7) > 4)
        return MODE;
    if (r[4] & 2)
        return PALM;
    if ((r[4] & 4) || r[5] > lim.max_fingers)
        return EXCESS;
    unsigned count = 0;
    for (unsigned i = 0; i < SLOTS; ++i) {
        const uint8_t *b = &r[10 + 7 * i];
        p[i] = (struct point){
            .slot = i, .x = be16(b), .y = be16(b + 2), .strength = be16(b + 4), .area = b[6]};
        if (!p[i].strength)
            continue;
        if (p[i].x > lim.x || p[i].y > lim.y)
            return RANGE;
        count++;
    }
    return count == r[5] ? OK : COUNT;
}

void track(struct tracker *s, struct frame *f, struct limits lim, uint64_t t, int read_rc,
           int close_rc, const uint8_t r[REPORT_BYTES]) {
    struct point p[SLOTS];
    *f = (struct frame){.time_us = t, .gap = s->gap};
    f->error = read_rc ? READ_ERROR : close_rc ? CLOSE_ERROR : decode(p, lim, r);
    if (f->error != OK) {
        // A missing measurement cannot establish a lift. Reset breaks all IDs.
        s->gap = true;
        if (!read_rc && !memcmp(r, lim.identity, 7) && (r[15] & 0x80))
            memset(s->active, 0, sizeof s->active);
        return;
    }
    s->gap = false;
    for (unsigned i = 0; i < SLOTS; ++i) {
        struct point old = s->active[i], cur = p[i];
        if (cur.strength) {
            cur.id = old.id ? old.id : ++s->next_id;
            cur.phase = !old.id ? DOWN : old.x != cur.x || old.y != cur.y ? MOVE : HOLD;
            f->events[f->n++] = cur;
            s->active[i] = cur;
        } else if (old.id) {
            old.phase = LIFT;
            f->events[f->n++] = old;
            s->active[i] = (struct point){0};
        }
    }
}
