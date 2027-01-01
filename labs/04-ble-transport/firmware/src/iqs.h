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
int bus_lp2(uint16_t ms);
int set_lp2(struct probe *p, uint16_t wanted);
