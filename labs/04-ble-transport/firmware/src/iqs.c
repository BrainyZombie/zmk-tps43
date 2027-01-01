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

static int settings(struct probe *p, uint8_t out[PARAMS]) {
    uint8_t filter;
    int rc = inspect(p, false);
    if (rc)
        return rc;
    if ((rc = closed_read(p, 0x0632, &filter, 1)) || (rc = closed_read(p, 0x0596, &out[3], 2)))
        return rc;
    if (p->rates[0] || (p->rates[20] & 0xc0) != 0x40 || p->xy[1] != 4)
        return -EINVAL;
    out[0] = p->rates[1];
    out[1] = p->xy[2];
    out[2] = filter;
    out[5] = p->xy[3];
    return 0;
}

static int write_checked(struct probe *p, uint16_t reg, uint8_t before, uint8_t after) {
    if (before == after)
        return 0;
    uint8_t value;
    int rc = fetch(p, reg, &value, 1);
    if (rc)
        return rc;
    rc = value == before ? bus_write(reg, after) : -EIO;
    int end = close_window();
    if (rc || end)
        return rc ? rc : end;
    rc = closed_read(p, reg, &value, 1);
    return rc ? rc : value == after ? 0 : -EIO;
}

int tuning(uint8_t out[PARAMS], const uint8_t *requested) {
    struct probe p;
    int rc = settings(&p, out);
    if (rc || !requested)
        return rc;
    const uint8_t *v = requested;
    if (v[0] < 5 || v[0] > 20 || v[1] > 12 || (v[2] & 0xf8) != (out[2] & 0xf8) || v[3] < 2 ||
        v[3] > 100 || v[4] < 1 || v[4] > v[3] || v[5] < 8 || v[5] > 64)
        return -EINVAL;
    const uint16_t reg[] = {0x057b, 0x066b, 0x0632, 0x0596, 0x0597, 0x066c};
    // Maintain hysteresis while moving the pair in either direction.
    unsigned order[] = {0, 1, 2, 3, 4, 5};
    if (v[3] < out[4]) {
        order[3] = 4;
        order[4] = 3;
    }
    for (unsigned i = 0; i < PARAMS; i++) {
        unsigned j = order[i];
        rc = write_checked(&p, reg[j], out[j], v[j]);
        if (rc)
            break;
    }
    int readback = settings(&p, out);
    if (rc || readback)
        return rc ? rc : readback;
    return memcmp(out, v, PARAMS) ? -EIO : 0;
}

// LP2 is a single big-endian word. Avoid transient intermediate values when
// crossing 255 ms. The identity, modes and neighboring fields were checked by setup.
int set_lp2(struct probe *p, uint16_t wanted) {
    uint8_t value[2];
    unsigned before = be16(p->rates + 8);
    if ((before != 150 && before != 160 && before != 300) ||
        (wanted != 150 && wanted != 160 && wanted != 300))
        return -EINVAL;
    if (before == wanted)
        return 0;
    int rc = fetch(p, 0x0582, value, 2);
    if (rc)
        return rc;
    rc = be16(value) == before ? bus_lp2(wanted) : -EIO;
    int end = close_window();
    if (rc || end)
        return rc ? rc : end;
    rc = closed_read(p, 0x0582, value, 2);
    return rc ? rc : be16(value) == wanted ? 0 : -EIO;
}
