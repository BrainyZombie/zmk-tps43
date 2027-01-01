#pragma once
#include "sensor_config.h"

// Start-to-start budget, not a delay after I2C. A previous-cycle measurement
// can belong to the old mode. Never carry a slow sleep through a wake or fault.
static inline uint32_t poll_period(enum cadence c, unsigned mode, unsigned previous, bool valid,
                                   bool contact, const uint8_t *rates) {
    unsigned floor = valid && mode == 0 ? CONFIG_TPS43_ACTIVE_FLOOR_US : CONFIG_TPS43_IDLE_FLOOR_US;
    if (c == FIXED || !valid || mode > 4)
        return floor;
    if (mode == 0) {
        // Allow a little lead for whole-ms quantization and the next transaction.
        return previous >= 5 && previous <= 20 ? previous * 1000 - CONFIG_TPS43_ACTIVE_LEAD_US
                                               : floor;
    }
    if (contact)
        return CONFIG_TPS43_IDLE_FLOOR_US;
    unsigned target = rates[mode];
    // A newly entered mode may still report the previous mode's period.
    if (previous + 3 >= target && previous <= target + 3)
        target = previous;
    return target * 1000;
}
