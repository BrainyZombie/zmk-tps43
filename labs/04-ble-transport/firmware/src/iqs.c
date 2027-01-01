#include "iqs.h"
#include "bus.h"
#include "clock.h"
#include <errno.h>
#include <string.h>

// IQS5xx-B000 v2.1. Periods use the low byte of a checked 16-bit word.
enum iqs_register {
    REG_REPORT_START = 0x0000,
    REG_REPORT_STATUS = 0x000f,
    REG_ACK_RESET = 0x0431,
    REG_SYSTEM_CONTROL_1 = 0x0432,
    REG_SYSTEM_CONFIG = 0x058e,
    REG_RATES = 0x057a,
    REG_ACTIVE_PERIOD = 0x057b,
    REG_IDLE_PERIOD = 0x057f,
    REG_LP1_PERIOD = 0x0581,
    REG_LP2_PERIOD = 0x0583,
    REG_IDLE_DURATION = 0x0586,
    REG_LP1_DURATION = 0x0587,
    REG_EVENT_MODE = 0x058f,
    REG_TOUCH_SET = 0x0596,
    REG_TOUCH_CLEAR = 0x0597,
    REG_FILTER = 0x0632,
    REG_XY_SETTINGS = 0x0669,
    REG_FINGER_SPLIT = 0x066b,
    REG_PALM_THRESHOLD = 0x066c,
    REG_DEFAULT_POINTER = 0x0676,
    REG_END_WINDOW = 0xeeee,
};

struct probe {
    uint8_t id[7], rates[22], xy[14], status[2];
    struct limits limits;
};

static const uint8_t identity[] = {0, 58, 0, 15, 2, 1, 0xa5};

static int close_window(void) { return bus_write(REG_END_WINDOW, 0); }

static int fetch(uint16_t reg, uint8_t *buf, unsigned len) {
    for (unsigned i = 0;; ++i) {
        int rc = bus_read(reg, buf, len);
        if (!rc || i == 3)
            return rc;
        wait_retry();
    }
}

static int closed_read(uint16_t reg, uint8_t *buf, unsigned len) {
    int rc = fetch(reg, buf, len);
    return rc ? rc : close_window();
}

static int inspect(struct probe *p, bool initial) {
    *p = (struct probe){0};
    int rc = fetch(REG_REPORT_START, p->id, sizeof p->id);
    if (rc)
        return rc;
    // Never write to a different device, including after a setup retry.
    if (memcmp(p->id, identity, sizeof identity))
        return -ENODEV;
    if ((rc = close_window()))
        return rc;
    if ((rc = closed_read(REG_RATES, p->rates, sizeof p->rates)))
        return rc;
    if ((rc = closed_read(REG_XY_SETTINGS, p->xy, sizeof p->xy)))
        return rc;
    // Only the exact legacy manual-mode signature is eligible for soft reset.
    if (be16(p->rates + 20) == 0xb804)
        return IQS_LEGACY_MANUAL;
    p->limits =
        (struct limits){.x = be16(p->xy + 5), .y = be16(p->xy + 7), .max_fingers = p->xy[1]};
    memcpy(p->limits.identity, p->id, sizeof p->id);
    if (p->limits.x != 1024 || p->limits.y != 1024 || p->xy[0] != 12 ||
        p->limits.max_fingers != 4 || (be16(p->rates + 20) & 0xfffe) != 0x6c06 ||
        (be16(p->xy + 12) != 0 && be16(p->xy + 12) != 13))
        return -EINVAL;
    if ((rc = fetch(REG_REPORT_STATUS, p->status, 2)))
        return rc;
    // A reset during configuration invalidates the whole readback. Only
    // acknowledge it at the beginning of the next verified setup pass.
    if (p->status[0] & 0x80)
        rc = initial ? bus_write(REG_ACK_RESET, 0x80) : -EAGAIN;
    int end = close_window();
    return rc ? rc : end;
}

int sensor_reset_stale(void) {
    // Recheck device and signature immediately before the volatile IQS reset.
    // This is unrelated to either USB controller recovery command.
    struct probe p;
    int rc = inspect(&p, false);
    if (rc != IQS_LEGACY_MANUAL)
        return rc ? rc : -EAGAIN;
    uint8_t cfg[2];
    rc = fetch(REG_SYSTEM_CONFIG, cfg, sizeof cfg);
    if (rc)
        return rc;
    rc = be16(cfg) == 0xb804 ? bus_write(REG_SYSTEM_CONTROL_1, 2) : -EAGAIN;
    int end = close_window();
    return rc ? rc : end;
}

static int write_checked(uint16_t reg, uint8_t before, uint8_t after) {
    if (before == after)
        return 0;
    uint8_t value;
    int rc = fetch(reg, &value, 1);
    if (rc)
        return rc;
    rc = value == before ? bus_write(reg, after) : -EIO;
    int end = close_window();
    if (rc || end)
        return rc ? rc : end;
    rc = closed_read(reg, &value, 1);
    if (rc)
        return rc;
    return value == after ? 0 : -EIO;
}

static int read_touch(struct probe *p, struct touch_config *out) {
    int rc = inspect(p, false);
    if (rc)
        return rc;
    uint8_t thresholds[2];
    if (p->rates[0])
        return -EINVAL;
    if ((rc = closed_read(REG_FILTER, &out->filter, 1)) ||
        (rc = closed_read(REG_TOUCH_SET, thresholds, 2)))
        return rc;
    out->active_ms = p->rates[1];
    out->split = p->xy[2];
    out->palm = p->xy[3];
    out->touch_set = thresholds[0];
    out->touch_clear = thresholds[1];
    return 0;
}

static int set_touch(struct probe *p, struct touch_config next) {
    struct touch_config old;
    int rc = read_touch(p, &old);
    if (rc)
        return rc;
    if ((old.filter & 0xf8) != (next.filter & 0xf8))
        return -EINVAL;
    // Write release first when lowering touch across the old release level.
    // Keep the two thresholds ordered even if a transaction fails midway.
    struct change {
        uint16_t reg;
        uint8_t before, after;
    };
    const struct change touch = {REG_TOUCH_SET, old.touch_set, next.touch_set};
    const struct change release = {REG_TOUCH_CLEAR, old.touch_clear, next.touch_clear};
    const bool release_first = next.touch_set <= old.touch_clear;
    const struct change changes[] = {
        {REG_ACTIVE_PERIOD, old.active_ms, next.active_ms},
        {REG_FINGER_SPLIT, old.split, next.split},
        {REG_FILTER, old.filter, next.filter},
        release_first ? release : touch,
        release_first ? touch : release,
        {REG_PALM_THRESHOLD, old.palm, next.palm},
    };
    for (unsigned i = 0; i < ARRAY_SIZE(changes); i++) {
        rc = write_checked(changes[i].reg, changes[i].before, changes[i].after);
        if (rc)
            return rc;
    }
    for (unsigned i = 0; i < 2; i++) {
        struct touch_config actual;
        rc = read_touch(p, &actual);
        if (rc || memcmp(&actual, &next, sizeof next))
            return rc ? rc : -EIO;
    }
    return 0;
}

static bool read_idle(const struct probe *p, struct idle_config *v) {
    const uint8_t *r = p->rates;
    // Preserve the independent Idle Touch period, Active and Idle Touch timers.
    if (be16(r + 2) != 50 || r[4] || r[6] || r[8] || r[10] != 5 || r[11] != 60)
        return false;
    *v = (struct idle_config){r[5], r[7], r[9], r[12], r[13]};
    return allowed_idle(*v);
}
static int set_idle(struct probe *p, struct idle_config wanted) {
    struct idle_config before;
    if (!allowed_idle(wanted) || !read_idle(p, &before))
        return -EINVAL;
    // All periods fit the verified zero high byte. No generic register writer.
    const uint16_t regs[] = {REG_IDLE_PERIOD, REG_LP1_PERIOD, REG_LP2_PERIOD, REG_IDLE_DURATION,
                             REG_LP1_DURATION};
    _Static_assert(sizeof before == sizeof regs / sizeof regs[0], "idle register layout");
    for (unsigned i = 0; i < sizeof before; i++) {
        int rc =
            write_checked(regs[i], ((const uint8_t *)&before)[i], ((const uint8_t *)&wanted)[i]);
        if (rc)
            return rc;
    }
    return 0;
}

int sensor_prepare(struct sensor *sensor, struct touch_config touch, struct idle_config idle) {
    struct probe p;
    struct idle_config current;
    if (!valid_touch(touch) || !allowed_idle(idle))
        return -EINVAL;
    int rc = inspect(&p, true);
    if (rc || !read_idle(&p, &current))
        return rc ? rc : -EINVAL;

    // Force streaming and align the default pointer with the start of the burst.
    if ((rc = write_checked(REG_EVENT_MODE, p.rates[21], 0x06)) ||
        (rc = write_checked(REG_DEFAULT_POINTER, p.xy[13], 0)) || (rc = set_idle(&p, idle)) ||
        (rc = set_touch(&p, touch)) || (rc = inspect(&p, false)))
        return rc;
    if (p.rates[21] != 0x06 || be16(p.xy + 12) || !read_idle(&p, &current) ||
        memcmp(&current, &idle, sizeof current))
        return -EIO;
    *sensor = (struct sensor){.limits = p.limits};
    for (unsigned i = 0; i < sizeof sensor->periods; i++)
        sensor->periods[i] = p.rates[2 * i + 1];
    return 0;
}

void sensor_read(struct reading *r) {
    *r = (struct reading){0};
    r->read_rc = bus_read(REG_REPORT_START, r->data, sizeof r->data);
    if (r->read_rc) {
        r->retried = true;
        wait_retry();
        r->read_rc = bus_read(REG_REPORT_START, r->data, sizeof r->data);
    }
    r->time_us = now_us();
    if (!r->read_rc)
        r->close_rc = close_window();
}
