#include "profile.h"
#include <zephyr/sys/util.h>

#define VALID_PERIOD(ms) ((ms) >= 10 && (ms) <= 250 && (ms) % 5 == 0)
BUILD_ASSERT(CONFIG_TPS43_BUS_KHZ == 100 || CONFIG_TPS43_BUS_KHZ == 250 ||
                 CONFIG_TPS43_BUS_KHZ == 390,
             "Unsupported TWIM speed");
BUILD_ASSERT(CONFIG_TPS43_TOUCH_CLEAR < CONFIG_TPS43_TOUCH_SET, "Release must be below touch");
BUILD_ASSERT(CONFIG_TPS43_LP1_SECONDS % 20 == 0, "LP1 duration must be a multiple of 20 seconds");
BUILD_ASSERT(VALID_PERIOD(CONFIG_TPS43_IDLE_MS) && VALID_PERIOD(CONFIG_TPS43_LP1_MS) &&
                 VALID_PERIOD(CONFIG_TPS43_LP2_MS),
             "Scan periods must be multiples of 5 ms");

const struct lab_profile default_profile = {
    .speed = CONFIG_TPS43_BUS_KHZ == 390   ? BUS_390
             : CONFIG_TPS43_BUS_KHZ == 250 ? BUS_250
                                           : BUS_100,
    .cadence = IS_ENABLED(CONFIG_TPS43_FOLLOW) ? FOLLOW : FIXED,
    .touch =
        {
            .active_ms = CONFIG_TPS43_ACTIVE_MS,
            .split = CONFIG_TPS43_SPLIT,
            .filter = CONFIG_TPS43_FILTER,
            .touch_set = CONFIG_TPS43_TOUCH_SET,
            .touch_clear = CONFIG_TPS43_TOUCH_CLEAR,
            .palm = CONFIG_TPS43_PALM,
        },
    .idle =
        {
            .idle = CONFIG_TPS43_IDLE_MS,
            .lp1 = CONFIG_TPS43_LP1_MS,
            .lp2 = CONFIG_TPS43_LP2_MS,
            .idle_seconds = CONFIG_TPS43_IDLE_SECONDS,
            .lp1_units = CONFIG_TPS43_LP1_SECONDS / 20,
        },
};

bool allowed_idle(struct idle_config v) {
    return VALID_PERIOD(v.idle) && VALID_PERIOD(v.lp1) && VALID_PERIOD(v.lp2) &&
           v.idle_seconds >= 1 && v.idle_seconds <= 240 && v.lp1_units >= 1 && v.lp1_units <= 60;
}

bool valid_profile(const struct lab_profile *p) {
    const struct touch_config *t = &p->touch;
    return p->speed <= BUS_390 && p->cadence <= FOLLOW && allowed_idle(p->idle) &&
           t->active_ms >= 5 && t->active_ms <= 20 && t->split <= 12 && t->filter >= 8 &&
           t->filter <= 11 && t->touch_set >= 8 && t->touch_set <= 32 && t->touch_clear >= 1 &&
           t->touch_clear < t->touch_set && t->palm >= 8 && t->palm <= 64;
}
