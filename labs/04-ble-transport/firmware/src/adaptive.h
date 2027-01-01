#pragma once
#include "wire.h"

enum pressure { HEALTHY, BACKLOG, HOST_DELAY, TX_BUSY };
struct delivery {
    enum pressure reason;
    uint32_t since, switches, expired;
};
static inline uint32_t link_budget(uint16_t interval) {
    uint32_t us = interval * 1250u;
    return us < 15000 ? 15000 : us > 30000 ? 30000 : us;
}
static inline void pressure(struct delivery *d, uint32_t now, enum pressure cause) {
    if (!d->reason)
        d->switches++;
    d->reason = cause;
    d->since = now;
}
static inline void update_delivery(struct delivery *d, struct backlog *q, uint32_t now,
                                   uint32_t budget, unsigned pending, bool slow) {
    if (slow)
        pressure(d, now, HOST_DELAY);
    else if (q->count >= 3 || pending >= 4 || (q->count && now - front(q)->enqueue_us > budget))
        pressure(d, now, BACKLOG);
    else if (d->reason && !q->count && pending <= 1 && now - d->since >= 2000000) {
        d->reason = HEALTHY;
        d->switches++;
    }
}
// Never expire a transition, sync, invalid sample or first frame after a gap.
static inline void prune(struct delivery *d, struct backlog *q, uint32_t now, uint32_t budget) {
    while (q->count && !edge(front(q)) && (q->count > 1 || now - front(q)->enqueue_us > budget)) {
        d->expired++;
        pop(q);
    }
}
