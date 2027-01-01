#pragma once
#include <stdbool.h>
#include <stdint.h>

enum { SLOTS = 5, REPORT_BYTES = 57 };
enum validity {
    OK,
    READ_ERROR,
    CLOSE_ERROR,
    RESET_SEEN,
    // Code 4 was the combined calibration flag in earlier lab builds.
    PALM = 5,
    EXCESS,
    COUNT,
    RANGE,
    MODE,
    ALIGNMENT,
    STALE,
    OFFLINE,
    STOPPED
};
enum phase { DOWN, MOVE, HOLD, LIFT, CANCEL };

// IQS5xx System Info 0, bits 3–6 describe the last calibration, not this scan.
enum sensor_health {
    PAD_ATI_ERROR = 0x08,
    PAD_RECALIBRATED = 0x10,
    LP_ATI_ERROR = 0x20,
    LP_RECALIBRATED = 0x40,
};

struct point {
    uint32_t id;
    uint16_t x, y, strength;
    uint8_t area, slot;
    enum phase phase;
};
struct frame {
    uint64_t time_us;
    enum validity error;
    uint8_t health;
    bool gap;
    unsigned n;
    struct point events[SLOTS]; // lifts and cancellations retain the last good measurement
};
struct tracker {
    uint32_t next_id;
    uint64_t last_good_us;
    bool gap;
    struct point active[SLOTS];
};
struct limits {
    uint16_t x, y;
    uint8_t max_fingers;
    uint8_t identity[7];
};
static inline uint16_t be16(const uint8_t *p) { return (uint16_t)(p[0] << 8 | p[1]); }
bool contacts_active(const struct tracker *state);
bool cancel_contacts(struct tracker *state, struct frame *out, uint64_t time_us,
                     enum validity cause);
bool expire_contacts(struct tracker *state, struct frame *out, uint64_t time_us,
                     uint32_t timeout_us);
void track(struct tracker *state, struct frame *out, struct limits limits, uint64_t time_us,
           int read_rc, int close_rc, const uint8_t raw[REPORT_BYTES]);
