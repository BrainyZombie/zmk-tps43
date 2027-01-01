#include "cadence.h"
#include "iqs.h"
#include "radio.h"
#include <hal/nrf_power.h>
#include <hal/nrf_twim.h>
#include <zephyr/drivers/i2c.h>
#include <zephyr/drivers/uart.h>
#include <zephyr/sys/printk.h>
#include <zephyr/sys/reboot.h>
#include <zmk/event_manager.h>

static const struct device *const cdc = DEVICE_DT_GET(DT_NODELABEL(capture));
static const struct device *const twim = DEVICE_DT_GET(DT_NODELABEL(i2c0));
enum { ADDR = 0x74 };
int bus_read(uint16_t reg, uint8_t *dst, unsigned len) {
    uint8_t b[] = {reg >> 8, reg};
    return i2c_write_read(twim, ADDR, b, sizeof b, dst, len);
}
int bus_write(uint16_t reg, uint8_t value) {
    uint8_t b[] = {reg >> 8, reg, value};
    return i2c_write(twim, b, sizeof b, ADDR);
}
void wait_retry(void) { k_busy_wait(220); }
static bool connected(void) {
    uint32_t dtr = 0;
    return !uart_line_ctrl_get(cdc, UART_LINE_CTRL_DTR, &dtr) && dtr;
}

// This CDC driver copies to its ring immediately, even with a stalled consumer.
// Single writes prevent interleaving command replies with data.
static void send_line(const char *line) {
    char buf[96];
    int n = snprintk(buf, sizeof buf, "%s %08x\n", line,
                     crc32_ieee((const uint8_t *)line, strlen(line)));
    uart_fifo_fill(cdc, (uint8_t *)buf, n);
}
struct __attribute__((packed)) request {
    uint32_t run;
    uint8_t mode, policy, speed, cadence, profile[PARAMS];
    struct idle_config idle;
    uint8_t token[16];
};
K_MSGQ_DEFINE(requests, sizeof(struct request), 1, 4);
static atomic_t running, busy, heartbeat;
struct lab_sample {
    struct packet *p;
    enum mode mode;
};
ZMK_EVENT_DECLARE(lab_sample);
ZMK_EVENT_IMPL(lab_sample);
static int dispatch(const zmk_event_t *event) {
    struct lab_sample *s = as_lab_sample(event);
    if (s->mode != USB)
        lab_radio_offer(s->p);
    if (s->mode != BLE) {
        seal(s->p);
        if (uart_fifo_fill(cdc, (uint8_t *)s->p, sizeof *s->p) != sizeof *s->p)
            s->p->usb_short++;
    }
    return ZMK_EV_EVENT_BUBBLE;
}
ZMK_LISTENER(transport, dispatch);
ZMK_SUBSCRIPTION(transport, lab_sample);

static int setup_sensor(struct probe *p, const struct request *r) {
    static const uint8_t id[] = {0, 58, 0, 15, 2, 1, 0xa5};
    if (inspect(p, false) || memcmp(p->id, id, 7) || p->limits.x != 1024 || p->limits.y != 1024 ||
        p->xy[0] != 12 || p->xy[1] != 4 || (be16(p->rates + 20) & 0xfffe) != 0x6c06 ||
        (be16(p->xy + 12) != 0 && be16(p->xy + 12) != 13))
        return -EINVAL;
    struct idle_config current;
    if (!read_idle(p, &current) || !allowed_idle(r->idle))
        return -EINVAL;
    if ((p->rates[21] & 1) && configure_sensor(p, STREAM))
        return -EIO;
    if (be16(p->xy + 12) && configure_sensor(p, POINTER_ZERO))
        return -EIO;
    if (set_idle(p, r->idle))
        return -EIO;
    const uint8_t *v = r->profile;
    uint8_t out[PARAMS];
    if (tuning(out, v) || tuning(out, NULL) || memcmp(out, v, PARAMS))
        return -EIO;
    if (inspect(p, true) || memcmp(p->id, id, 7) || p->limits.x != 1024 || p->limits.y != 1024 ||
        p->xy[0] != 12 || p->xy[1] != 4 || !read_idle(p, &current) ||
        memcmp(&current, &r->idle, sizeof current) || be16(p->rates + 20) != 0x6c06 ||
        be16(p->xy + 12))
        return -EINVAL;
    return 0;
}
static void speed(unsigned level) {
    nrf_twim_frequency_set(NRF_TWIM0, level == 2   ? (nrf_twim_frequency_t)0x06200000
                                      : level == 1 ? NRF_TWIM_FREQ_250K
                                                   : NRF_TWIM_FREQ_100K);
}
static void acquire(struct request *r) {
    struct probe probe;
    if (!device_is_ready(twim) && device_init(twim)) {
        send_line("ERR i2c");
        return;
    }
    int err = -1;
    for (int i = 0; i < 4 && err && atomic_get(&running); i++) {
        if (i)
            k_msleep(40);
        err = setup_sensor(&probe, r);
    }
    if (!atomic_get(&running))
        return;
    if (err) {
        send_line("ERR sensor");
        return;
    }
    if (r->mode != USB && lab_radio_start(r->run, r->policy, r->token)) {
        send_line("ERR radio");
        return;
    }
    if (!atomic_get(&running))
        return;
    char msg[58], hex[13], timings[11];
    bin2hex((const uint8_t *)&r->idle, sizeof r->idle, timings, sizeof timings);
    bin2hex(r->profile, PARAMS, hex, sizeof hex);
    snprintk(msg, sizeof msg, "READY %08x %s %u %s", r->run, hex, r->cadence, timings);
    send_line(msg);
    speed(r->speed);
    struct tracker tr = {0};
    struct packet p = {.tag = {'T', '4', 'B', '4'},
                       .run = r->run,
                       .cadence = r->cadence,
                       .lp2 = be16(probe.rates + 8)};
    unsigned faults = 0;
    while (atomic_get(&running)) {
        uint64_t start = now_us();
        uint8_t raw[REPORT_BYTES] = {0};
        int rc = read_report(raw);
        bool retry = rc != 0;
        if (retry) {
            wait_retry();
            rc = read_report(raw);
        }
        p.us = now_us();
        int close = rc ? 0 : close_window();
        struct frame f;
        track(&tr, &f, probe.limits, p.us, rc, close, raw);
        bool trusted = !rc && !memcmp(raw, probe.id, 7);
        bool missed = trusted && (raw[16] & 8);
        p.seq++;
        p.flags = (trusted ? raw[15] & 7 : 7) | (retry ? RETRY : 0) | (missed ? MISSED : 0) |
                  (f.gap ? GAP : 0);
        p.error = f.error;
        p.cycle = trusted ? raw[12] : 0;
        p.valid += !f.error;
        p.missed += missed;
        p.retries += retry;
        p.retry_failed += retry && rc != 0;
        p.palms += f.error == PALM;
        p.bus += !!(rc || close);
        memset(p.slot, 0, sizeof p.slot);
        for (unsigned i = 0; i < f.n; i++) {
            struct point *e = &f.events[i];
            p.slot[e->slot] = (struct contact){e->id, e->x, e->y, e->strength, e->area, e->phase};
        }
        p.period_us =
            poll_period(r->cadence, p.flags & 7, p.cycle, !p.error, f.n != 0, probe.rates);
        if (!atomic_get(&running))
            break;
        raise_lab_sample((struct lab_sample){&p, r->mode});
        faults = (rc || close) ? faults + 1 : 0;
        if (f.error == RESET_SEEN || faults >= 5) {
            send_line("ERR halted");
            break;
        }
        uint32_t elapsed = now_us() - start;
        if (elapsed < p.period_us)
            k_usleep(p.period_us - elapsed);
        else
            p.immediate++;
    }
    speed(0);
}
static void sensor_worker(void *a, void *b, void *c) {
    struct request r;
    for (;;) {
        k_msgq_get(&requests, &r, K_FOREVER);
        acquire(&r);
        atomic_clear(&running);
        if (r.mode != USB)
            lab_radio_stop();
        atomic_clear(&busy);
    }
}
K_THREAD_DEFINE(sensor, 6144, sensor_worker, NULL, NULL, NULL, 5, 0, 0);

__attribute__((noinline)) void command(const char *cmd) {
    if (!strcmp(cmd, "lab4 restart") || !strcmp(cmd, "lab4 bootloader")) {
        bool dfu = !strcmp(cmd, "lab4 bootloader");
        atomic_clear(&running);
        send_line(dfu ? "UF2" : "RESTART");
        k_msleep(250);
        nrf_power_gpregret_set(NRF_POWER, 0, dfu ? 0x57 : 0);
        sys_reboot(SYS_REBOOT_WARM);
    }
    if (!strcmp(cmd, "lab4 status")) {
        send_line("TPS43/4B4");
        return;
    }
    if (!strcmp(cmd, "lab4 stop")) {
        atomic_clear(&running);
        send_line("STOP");
        return;
    }
    if (!strcmp(cmd, "lab4 pressure")) {
        lab_radio_pressure();
        return;
    }
    if (!strcmp(cmd, "lab4 ping")) {
        atomic_set(&heartbeat, k_uptime_get_32());
        return;
    }
    struct request r;
    if (strncmp(cmd, "lab4 start ", 11) || strlen(cmd) != 11 + 2 * sizeof r ||
        hex2bin(cmd + 11, 2 * sizeof r, (uint8_t *)&r, sizeof r) != sizeof r || !r.run ||
        r.mode > COMPARE || r.cadence > FOLLOW || !allowed_idle(r.idle) || r.policy > ADAPTIVE ||
        r.speed > 2) {
        send_line("ERR command");
        return;
    }
    if (!atomic_cas(&busy, 0, 1)) {
        send_line("ERR busy");
        return;
    }
    atomic_set(&heartbeat, k_uptime_get_32());
    atomic_set(&running, 1);
    k_msgq_put(&requests, &r, K_NO_WAIT);
}
int main(void) {
    if (!device_is_ready(cdc))
        return 1;
    char cmd[96];
    unsigned used = 0;
    bool bad = false;
    for (;;) {
        uint8_t c;
        if (!connected()) {
            atomic_clear(&running);
            used = 0;
            bad = false;
            k_msleep(30);
            continue;
        }
        if (k_uptime_get_32() - (uint32_t)atomic_get(&heartbeat) > 2500)
            atomic_clear(&running);
        if (uart_poll_in(cdc, &c)) {
            k_msleep(8);
            continue;
        }
        if (c == '\n') {
            cmd[used] = 0;
            if (!bad && used)
                command(cmd);
            used = 0;
            bad = false;
        } else if (used >= sizeof cmd - 1 || c < 32 || c > 126)
            bad = true;
        else
            cmd[used++] = c;
    }
}
