#pragma once
#include <stdbool.h>
#include <stdint.h>

enum { SLOTS = 5, REPORT_BYTES = 57 };
enum validity {
    OK,
    READ_ERROR,
    CLOSE_ERROR,
    RESET_SEEN,
    TUNING,
    PALM,
    EXCESS,
    COUNT,
    RANGE,
    MODE,
    ALIGNMENT
};
enum phase { DOWN, MOVE, HOLD, LIFT };

struct point {
    uint32_t id;
    uint16_t x, y, strength;
    uint8_t area, slot;
    enum phase phase;
};
struct frame {
    uint64_t time_us;
    enum validity error;
    bool gap;
    unsigned n;
    struct point events[SLOTS]; // includes lifts, which retain the last good measurement
};
struct tracker {
    uint32_t next_id;
    bool gap;
    struct point active[SLOTS];
};
struct limits {
    uint16_t x, y;
    uint8_t max_fingers;
    uint8_t identity[7];
};
static inline uint16_t be16(const uint8_t *p) { return (uint16_t)(p[0] << 8 | p[1]); }
void track(struct tracker *state, struct frame *out, struct limits limits, uint64_t time_us,
           int read_rc, int close_rc, const uint8_t raw[REPORT_BYTES]);
