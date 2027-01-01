#pragma once
#include <stdbool.h>
#include <stdint.h>

enum bus_speed { BUS_100, BUS_250, BUS_390 };
enum cadence { FIXED, FOLLOW };

struct touch_config {
    uint8_t active_ms, split, filter, touch_set, touch_clear, palm;
};

struct idle_config {
    uint8_t idle, lp1, lp2, idle_seconds, lp1_units; // LP1 in units of 20 seconds
};

bool allowed_idle(struct idle_config v);
bool valid_touch(struct touch_config v);

struct sensor_config {
    uint8_t speed, cadence;
    struct touch_config touch;
    struct idle_config idle;
};
