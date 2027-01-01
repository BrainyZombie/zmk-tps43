#pragma once
#include "wire.h"

static inline bool edge(const struct packet *p) {
    if (p->error || (p->flags & (SYNC | GAP)))
        return true;
    for (unsigned i = 0; i < SLOTS; i++)
        if (p->slot[i].id &&
            (p->slot[i].phase == DOWN || p->slot[i].phase == LIFT || p->slot[i].phase == CANCEL))
            return true;
    return false;
}

enum { CAPACITY = CONFIG_TPS43_QUEUE_SIZE };
struct backlog {
    struct packet ring[CAPACITY];
    unsigned head, count, replaced, overflow;
};
static inline struct packet *front(struct backlog *q) { return &q->ring[q->head]; }
static inline void pop(struct backlog *q) {
    q->head = (q->head + 1) % CAPACITY;
    q->count--;
}
// Replace only pending motion within the same uninterrupted contact lifetime.
// Overflow is explicit. The caller forces resynchronization before another epoch.
static inline bool offer(struct backlog *q, const struct packet *p, enum policy policy) {
    unsigned end = (q->head + q->count) % CAPACITY;
    unsigned prev = (end + CAPACITY - 1) % CAPACITY;
    if (policy != ALL && q->count && !edge(p) && !edge(&q->ring[prev])) {
        q->replaced++;
        end = prev;
    } else if (q->count == CAPACITY) {
        q->overflow++;
        return false;
    } else
        q->count++;
    q->ring[end] = *p;
    q->ring[end].replaced = q->replaced;
    return true;
}
