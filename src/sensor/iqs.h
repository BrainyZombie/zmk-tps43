#pragma once
#include "sensor_config.h"
#include "track.h"

enum { IQS_LEGACY_MANUAL = 1 };

struct sensor {
    struct limits limits;
    uint8_t periods[5]; // indexed by IQS mode
};

struct reading {
    uint64_t time_us;
    uint8_t data[REPORT_BYTES];
    int read_rc, close_rc;
    bool retried;
};

int sensor_prepare(struct sensor *sensor, struct touch_config touch, struct idle_config idle);
int sensor_reset_stale(void);
void sensor_read(struct reading *reading);
