#include "sensor_config.h"

static bool valid_period(unsigned ms) { return ms >= 10 && ms <= 250 && ms % 5 == 0; }
bool allowed_idle(struct idle_config v) {
    return valid_period(v.idle) && valid_period(v.lp1) && valid_period(v.lp2) &&
           v.idle_seconds >= 1 && v.idle_seconds <= 240 && v.lp1_units >= 1 && v.lp1_units <= 60;
}

bool valid_touch(struct touch_config t) {
    return t.active_ms >= 5 && t.active_ms <= 20 && t.split <= 12 && t.filter >= 8 &&
           t.filter <= 11 && t.touch_set >= 8 && t.touch_set <= 32 && t.touch_clear >= 1 &&
           t.touch_clear < t.touch_set && t.palm >= 8 && t.palm <= 64;
}
