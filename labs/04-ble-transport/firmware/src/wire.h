#pragma once
#include "track.h"
#include <string.h>

struct sample;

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
    uint8_t lp2, health;
    uint8_t cadence, reason;
    uint32_t retry_failed, immediate;
    uint32_t crc;
};
_Static_assert(sizeof(struct packet) == 176, "wire size");
enum { RETRY = 8, MISSED = 16, GAP = 32, SYNC = 64 };
enum mode { USB, BLE, COMPARE };
enum policy { ALL, LATEST, COALESCE, ADAPTIVE };

void encode_sample(struct packet *p, const struct sample *s);
void seal(struct packet *p);
