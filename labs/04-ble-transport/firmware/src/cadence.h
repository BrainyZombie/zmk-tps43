#pragma once
#include "track.h"

enum cadence { FIXED, FOLLOW, SLEEP_150, SLEEP_250 };
static inline unsigned lp2_period(enum cadence c) {
    return c == SLEEP_250 ? 250 : c == SLEEP_150 ? 150 : 160;
}

// Start-to-start budget, not a delay after I2C. A previous-cycle measurement
// can belong to the old mode. Never carry a slow sleep through a wake or fault.
static inline uint32_t poll_period(enum cadence c, unsigned mode, unsigned previous, bool valid,
                                   bool contact, const uint8_t *rates) {
    unsigned floor = valid && mode == 0 ? 3500 : 8000;
    if (c == FIXED || !valid || mode > 4)
        return floor;
    if (mode == 0) {
        // Allow a little lead for whole-ms quantization and the next transaction.
        return previous >= 5 && previous <= 20 ? previous * 1000 - 500 : floor;
    }
    if (contact)
        return 8000;
    unsigned target = rates[2 * mode + 1];
    // A newly entered mode may still report the previous mode's period.
    if (previous + 3 >= target && previous <= target + 3)
        target = previous;
    return target * 1000;
}
