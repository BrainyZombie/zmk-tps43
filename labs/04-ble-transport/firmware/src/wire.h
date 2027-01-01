#pragma once
#include "track.h"
#include <string.h>

// Little endian on both nRF52840 and the offline test host. Slot position is implicit.
struct __attribute__((packed)) contact {
    uint32_t id;
    uint16_t x, y, strength;
    uint8_t area, phase;
};
struct __attribute__((packed)) packet {
    char tag[4];
    uint32_t run, seq;
    uint64_t us;
    uint8_t cycle, flags, error, depth;
    struct contact slot[SLOTS];
    uint32_t valid, missed, palms, bus, retries, usb_short;
    uint32_t epoch, serial, replaced, overflow, rejected;
    uint32_t enqueue_us, submit_us, done_seq, done_us;
    uint16_t mtu, interval;
    uint32_t period_us, expired, switches;
    uint16_t lp2;
    uint8_t cadence, reason;
    uint32_t retry_failed, immediate;
    uint32_t crc;
};
_Static_assert(sizeof(struct packet) == 176, "wire size");
enum { RETRY = 8, MISSED = 16, GAP = 32, SYNC = 64 };
enum mode { USB, BLE, COMPARE };
enum policy { ALL, LATEST, COALESCE, ADAPTIVE };

static inline bool edge(const struct packet *p) {
    if (p->error || (p->flags & (SYNC | GAP)))
        return true;
    for (unsigned i = 0; i < SLOTS; i++)
        if (p->slot[i].id && (p->slot[i].phase == DOWN || p->slot[i].phase == LIFT))
            return true;
    return false;
}

enum { CAPACITY = 32 };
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
