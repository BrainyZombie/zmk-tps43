#include "iqs.h"
#include <errno.h>
#include <string.h>

int close_window(void) { return bus_write(0xeeee, 0); }
int read_report(uint8_t raw[REPORT_BYTES]) { return bus_read(0, raw, REPORT_BYTES); }

static int fetch(struct probe *p, uint16_t reg, uint8_t *buf, unsigned len) {
    for (unsigned i = 0;; ++i) {
        int rc = bus_read(reg, buf, len);
        if (!rc || i == 3)
            return rc;
        ++p->retries;
        wait_retry();
    }
}

static int closed_read(struct probe *p, uint16_t reg, uint8_t *buf, unsigned len) {
    int rc = fetch(p, reg, buf, len);
    return rc ? rc : close_window();
}

int inspect(struct probe *p, bool prepare) {
    *p = (struct probe){0};
    int rc = fetch(p, 0, p->id, sizeof p->id);
    if (rc)
        return rc;
    // Unknown devices get no data writes. A window can expire on its own.
    if (be16(p->id) != 58 || be16(p->id + 2) != 15 || p->id[4] != 2 ||
        (p->id[6] != 0xa5 && p->id[6] != 0xee))
        return -ENODEV;
    if ((rc = close_window()))
        return rc;
    if ((rc = closed_read(p, 0x057a, p->rates, sizeof p->rates)))
        return rc;
    if ((rc = closed_read(p, 0x0669, p->xy, sizeof p->xy)))
        return rc;
    p->limits =
        (struct limits){.x = be16(p->xy + 5), .y = be16(p->xy + 7), .max_fingers = p->xy[1]};
    memcpy(p->limits.identity, p->id, sizeof p->id);
    if (p->xy[0] & 4) {
        uint16_t tmp = p->limits.x;
        p->limits.x = p->limits.y;
        p->limits.y = tmp;
    }
    if ((rc = fetch(p, 0x000f, p->status, 2)))
        return rc;
    if (prepare) {
        if (!p->limits.x || !p->limits.y || p->limits.x > 2048 || p->limits.y > 2048 ||
            !p->limits.max_fingers || p->limits.max_fingers > SLOTS ||
            (p->rates[20] & 0xc0) != 0x40) {
            rc = -EINVAL; // do not override manual mode or incomplete setup
        } else if (p->status[0] & 0x80) {
            rc = bus_write(0x0431, 0x80);
            p->acknowledged = !rc;
        }
    }
    int end = close_window();
    return rc ? rc : end;
}

// Explicit volatile commands only. Re-identify before every command and read
// the target in the same window before changing individual fields.
int configure_sensor(struct probe *p, enum operation op) {
    int rc = inspect(p, false);
    if (rc)
        return rc;
    uint8_t current[2];
    uint16_t reg = op == SENSOR_RESET ? 0x000f : op == STREAM ? 0x058e : 0x0675;
    rc = fetch(p, reg, current, 2);
    if (rc)
        return rc;
    switch (op) {
    case SENSOR_RESET:
        rc = bus_write(0x0432, 2);
        break;
    case STREAM:
        if (current[1] & 1)
            rc = bus_write(0x058f, current[1] & ~1);
        if (!rc && (current[0] & 0xc0) != 0x40)
            rc = bus_write(0x058e, (current[0] & 0x3f) | 0x40);
        break;
    case POINTER_ZERO:
    case POINTER_DEFAULT:
        // 0x000d is this module's default first register at window rollover.
        if ((be16(current) != 0 && be16(current) != 0x0d) || memcmp(current, p->xy + 12, 2))
            rc = -EINVAL;
        else
            rc = bus_write(0x0676, op == POINTER_ZERO ? 0 : 0x0d);
        break;
    default:
        rc = -EINVAL;
    }
    int end = close_window();
    return rc ? rc : end;
}
