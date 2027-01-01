#pragma once
#include "track.h"

// Platform supplies only transactions at 7-bit address 0x74 and a retry delay.
int bus_read(uint16_t reg, uint8_t *dst, unsigned len);
int bus_write(uint16_t reg, uint8_t value);
void wait_retry(void);

struct probe {
    uint8_t id[7], rates[22], xy[14], status[2];
    struct limits limits;
    unsigned retries;
    bool acknowledged;
};
int inspect(struct probe *p, bool prepare);
int read_report(uint8_t raw[REPORT_BYTES]);
int close_window(void);

enum operation { SENSOR_RESET, STREAM, POINTER_ZERO, POINTER_DEFAULT };
int configure_sensor(struct probe *p, enum operation op);

// Volatile, bounded tuning of identified B000 modules. No arbitrary register access.
enum { PARAMS = 6 };
int tuning(uint8_t out[PARAMS], const uint8_t *requested);
// Periods in ms, then Idle duration in s and LP1 duration in 20 s units.
struct idle_config {
    uint8_t idle, lp1, lp2, idle_seconds, lp1_units;
};
bool allowed_idle(struct idle_config v);
bool read_idle(const struct probe *p, struct idle_config *v);
int set_idle(struct probe *p, struct idle_config wanted);
