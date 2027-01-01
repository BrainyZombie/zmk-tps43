#pragma once
#include <stdbool.h>
#include <stdint.h>

// Byte fields preserve the CDC request layout. Keep register units here.
enum bus_speed { BUS_100, BUS_250, BUS_390 };
enum cadence { FIXED, FOLLOW };

struct touch_config {
    uint8_t active_ms, split, filter, touch_set, touch_clear, palm;
};

struct idle_config {
    uint8_t idle, lp1, lp2, idle_seconds, lp1_units; // LP1 in units of 20 seconds
};

struct lab_profile {
    uint8_t speed, cadence;
    struct touch_config touch;
    struct idle_config idle;
};

_Static_assert(sizeof(struct lab_profile) == 13, "CDC profile layout");
extern const struct lab_profile default_profile;
bool allowed_idle(struct idle_config v);
bool valid_profile(const struct lab_profile *profile);
