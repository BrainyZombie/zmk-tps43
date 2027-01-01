#include "track.h"
#include <string.h>

// IQS5xx B000 section 5.2.6. A slot stays assigned until the contact lifts.
// Validate the entire sample before advancing any contact.
static enum validity decode(struct point p[SLOTS], struct limits lim, const uint8_t *r) {
    r += 12; // cycle time at 0x000c
    if ((r[3] & 7) > 4)
        return MODE;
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

bool contacts_active(const struct tracker *s) {
    for (unsigned i = 0; i < SLOTS; i++)
        if (s->active[i].id)
            return true;
    return false;
}

// Cancellation ends a contact lifetime without claiming that a lift was observed.
// Keep next_id monotonic across sensor resets and retries within the same session.
bool cancel_contacts(struct tracker *s, struct frame *f, uint64_t t, enum validity cause) {
    *f = (struct frame){.time_us = t, .error = cause, .gap = true};
    for (unsigned i = 0; i < SLOTS; i++) {
        struct point *p = &s->active[i];
        if (!p->id)
            continue;
        p->phase = CANCEL;
        f->events[f->n++] = *p;
        *p = (struct point){0};
    }
    s->gap = true;
    return f->n != 0;
}

bool expire_contacts(struct tracker *s, struct frame *f, uint64_t t, uint32_t timeout_us) {
    return contacts_active(s) && t >= s->last_good_us && t - s->last_good_us >= timeout_us &&
           cancel_contacts(s, f, t, STALE);
}

void track(struct tracker *s, struct frame *f, struct limits lim, uint64_t t, int read_rc,
           int close_rc, const uint8_t r[REPORT_BYTES]) {
    struct point p[SLOTS];
    *f = (struct frame){.time_us = t, .gap = s->gap};
    // A trusted reset or suppression flag ends the old contacts even when
    // the subsequent close failed. Never accept new coordinates on failure.
    if (read_rc)
        f->error = READ_ERROR;
    else if (memcmp(r, lim.identity, sizeof lim.identity))
        f->error = ALIGNMENT;
    else if (r[15] & 0x80)
        f->error = RESET_SEEN;
    else if (r[16] & 2)
        f->error = PALM;
    else if ((r[16] & 4) || r[17] > lim.max_fingers)
        f->error = EXCESS;
    else if (close_rc)
        f->error = CLOSE_ERROR;
    else
        f->error = decode(p, lim, r);
    if (f->error == RESET_SEEN || f->error == PALM || f->error == EXCESS)
        cancel_contacts(s, f, t, f->error);
    if (!read_rc && f->error != ALIGNMENT)
        f->health = r[15] & (PAD_ATI_ERROR | PAD_RECALIBRATED | LP_ATI_ERROR | LP_RECALIBRATED);
    if (f->error != OK) {
        s->gap = true;
        return;
    }
    s->last_good_us = t;
    s->gap = false;
    for (unsigned i = 0; i < SLOTS; ++i) {
        struct point old = s->active[i], cur = p[i];
        if (cur.strength) {
            if (!old.id) {
                s->next_id++;
                if (!s->next_id)
                    s->next_id = 1; // zero always means empty
            }
            cur.id = old.id ? old.id : s->next_id;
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
