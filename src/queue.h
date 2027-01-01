// SPDX-License-Identifier: GPL-3.0-only
#pragma once
#include "track.h"
#include <stddef.h>

struct pending {
    struct frame items[CONFIG_TPS43_QUEUE_SIZE];
    unsigned head, count;
    bool congested;
    uint64_t last_pressure;
};
static inline bool transition(const struct frame *f) {
    if (!f->n || f->gap || f->error)
        return true;
    for (unsigned i = 0; i < f->n; i++)
        if (f->events[i].phase != MOVE && f->events[i].phase != HOLD)
            return true;
    return false;
}
static inline struct frame *at(struct pending *q, unsigned i) {
    return &q->items[(q->head + i) % CONFIG_TPS43_QUEUE_SIZE];
}
static inline void pop(struct pending *q) {
    q->head = (q->head + 1) % CONFIG_TPS43_QUEUE_SIZE;
    q->count--;
}
static inline void adapt(struct pending *q, uint64_t now, unsigned budget, unsigned flight,
                         bool busy) {
    if (busy || q->count >= CONFIG_TPS43_QUEUE_PRESSURE || flight >= CONFIG_TPS43_TX_PRESSURE ||
        (q->count && now - at(q, 0)->time_us > budget)) {
        q->congested = true;
        q->last_pressure = now;
    } else if (q->congested && !q->count && flight <= 1 &&
               now - q->last_pressure >= CONFIG_TPS43_RECOVERY_MS * 1000u)
        q->congested = false;
}
enum queued { ADDED, REPLACED, LOST };
static inline enum queued push(struct pending *q, const struct frame *f) {
    if (q->congested && q->count && !transition(f) && !transition(at(q, q->count - 1))) {
        *at(q, q->count - 1) = *f;
        return REPLACED;
    }
    if (q->count == CONFIG_TPS43_QUEUE_SIZE)
        return LOST;
    *at(q, q->count++) = *f;
    return ADDED;
}
