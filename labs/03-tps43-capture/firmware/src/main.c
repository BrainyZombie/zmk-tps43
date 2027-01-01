#include "iqs.h"
#include <hal/nrf_power.h>
#include <string.h>
#include <zephyr/drivers/gpio.h>
#include <zephyr/drivers/i2c.h>
#include <zephyr/drivers/uart.h>
#include <zephyr/kernel.h>
#include <zephyr/sys/crc.h>
#include <zephyr/sys/printk.h>
#include <zephyr/sys/reboot.h>

static const struct device *const cdc = DEVICE_DT_GET(DT_NODELABEL(capture));
static const struct device *const twim = DEVICE_DT_GET(DT_NODELABEL(i2c0));
static const struct device *const port = DEVICE_DT_GET(DT_NODELABEL(gpio0));
static bool powered;
enum { ADDR = 0x74, DURATION_US = 12000000 };
struct sample {
    uint32_t start, read, end;
    uint16_t tick;
    int16_t rc, close;
    uint8_t attempt, data[REPORT_BYTES];
};
static struct sample samples[3000];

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
static void send_line(const char *line) {
    char tail[12];
    snprintk(tail, sizeof tail, " %08x\n", crc32_ieee((const uint8_t *)line, strlen(line)));
    while (*line)
        uart_poll_out(cdc, *line++);
    for (char *c = tail; *c; ++c)
        uart_poll_out(cdc, *c);
}
static void hex(char *out, const uint8_t *in, unsigned n) {
    const char *digits = "0123456789abcdef";
    for (unsigned i = 0; i < n; ++i) {
        *out++ = digits[in[i] >> 4];
        *out++ = digits[in[i] & 15];
    }
    *out = 0;
}
static uint32_t since(uint32_t base) { return k_cyc_to_us_floor32(k_cycle_get_32() - base); }

// Skip missed deadlines. Record every read attempt, including the low-power wake retry.
static unsigned collect(uint32_t period, const char **reason, const uint8_t *identity) {
    uint32_t base = k_cycle_get_32();
    unsigned n = 0, failures = 0;
    *reason = "complete";
    for (uint32_t due = 0; due < DURATION_US; due += period) {
        uint32_t now = since(base);
        if (now >= due + period)
            continue;
        if (now < due)
            k_usleep(due - now);
        if (!connected()) {
            *reason = "disconnect";
            break;
        }
        for (unsigned attempt = 0; attempt < 2; ++attempt) {
            if (n == ARRAY_SIZE(samples)) {
                *reason = "capacity";
                return n;
            }
            struct sample *s = &samples[n++];
            *s = (struct sample){.tick = due / period, .attempt = attempt, .start = since(base)};
            s->rc = read_report(s->data);
            s->read = since(base);
            if (!s->rc)
                s->close = close_window();
            s->end = since(base);
            if (!s->rc && !memcmp(s->data, identity, 7) && (s->data[15] & 0x80)) {
                *reason = "reset";
                return n;
            }
            if (s->rc && !attempt) {
                wait_retry();
                continue;
            }
            if (s->rc || s->close) {
                if (++failures >= 5) {
                    *reason = "bus";
                    return n;
                }
                wait_retry();
            } else
                failures = 0;
            break;
        }
    }
    return n;
}

static void append_points(char *line, size_t size, int used, const struct frame *f) {
    for (unsigned j = 0; j < f->n; ++j) {
        const struct point *e = &f->events[j];
        used += snprintk(line + used, size - used, " %u,%u,%u,%u,%u,%u,%u", e->slot, e->id,
                         e->phase, e->x, e->y, e->strength, e->area);
    }
}

// DTR loss, any byte other than a heartbeat, or a silent client ends the stream.
// No sample batch, gestures or host input. Rate-limit the fastest polls to 125 Hz.
static void live(const struct limits *limits) {
    struct tracker state = {0};
    uint32_t origin = k_cycle_get_32(), heartbeat = origin, seq = 0;
    unsigned failures = 0;
    while (connected()) {
        uint8_t byte;
        while (!uart_poll_in(cdc, &byte)) {
            if (byte != '~')
                return;
            heartbeat = k_cycle_get_32();
        }
        if (since(heartbeat) > 1500000)
            return;
        uint32_t start = k_cycle_get_32();
        uint8_t raw[REPORT_BYTES] = {0};
        int rc = read_report(raw);
        bool retry = rc != 0;
        if (retry) {
            wait_retry();
            rc = read_report(raw);
        }
        uint32_t read_time = since(origin);
        int close = rc ? 0 : close_window();
        struct frame f;
        track(&state, &f, *limits, read_time, rc, close, raw);
        char line[320];
        int used = snprintk(line, sizeof line, "L %u %u %u %u %u %u", seq++, read_time, raw[12],
                            raw[15] & 7, retry, f.error);
        append_points(line, sizeof line, used, &f);
        send_line(line);
        if (f.error == RESET_SEEN || ((rc || close) && ++failures >= 5))
            return;
        if (!rc && !close)
            failures = 0;
        uint32_t elapsed = since(start);
        if (elapsed < 8000)
            k_usleep(8000 - elapsed);
    }
}

static void dump(struct limits limits, unsigned n, const char *reason, unsigned period) {
    struct tracker state = {0};
    char line[448], raw[2 * REPORT_BYTES + 1];
    for (unsigned i = 0; i < n; ++i) {
        if (!connected())
            return;
        struct sample *s = &samples[i];
        struct frame f;
        track(&state, &f, limits, s->read, s->rc, s->close, s->data);
        if (s->rc)
            strcpy(raw, "-");
        else
            hex(raw, s->data, sizeof s->data);
        int used =
            snprintk(line, sizeof line, "S %u %u %u %u %u %u %d %d %s %u %u", i, s->tick * period,
                     s->attempt, s->start, s->read, s->end, s->rc, s->close, raw, f.error, f.gap);
        append_points(line, sizeof line, used, &f);
        send_line(line);
    }
    snprintk(line, sizeof line, "END %u %s", n, reason);
    send_line(line);
}

static void command(const char *cmd) {
    if (!strcmp(cmd, "lab3 status")) {
        send_line("TPS43/5");
        return;
    }
    if (!strcmp(cmd, "lab3 bootloader") || !strcmp(cmd, "lab3 restart")) {
        bool dfu = !strcmp(cmd, "lab3 bootloader");
        send_line(dfu ? "UF2" : "RESTART");
        k_msleep(250);
        // Adafruit nRF52 bootloader 0.6.0, GPREGRET (volatile). No NVMC or UICR.
        nrf_power_gpregret_set(NRF_POWER, 0, dfu ? 0x57 : 0);
        sys_reboot(SYS_REBOOT_WARM);
    }
    // Explicit v2 rail enable only. No change to reset, RDY or regulator settings.
    if (!strcmp(cmd, "lab3 vcc")) {
        if (!device_is_ready(port) || gpio_pin_configure(port, 13, GPIO_OUTPUT_HIGH)) {
            send_line("ERR power");
            return;
        }
        powered = true;
        k_msleep(500);
        send_line("VCC 1");
        return;
    }
    unsigned period = !strcmp(cmd, "lab3 run8")    ? 8000
                      : !strcmp(cmd, "lab3 run10") ? 10000
                      : !strcmp(cmd, "lab3 run16") ? 16000
                                                   : 0;
    bool streaming = !strcmp(cmd, "lab3 live");
    int op = !strcmp(cmd, "lab3 sensor-reset")      ? SENSOR_RESET
             : !strcmp(cmd, "lab3 stream")          ? STREAM
             : !strcmp(cmd, "lab3 pointer-zero")    ? POINTER_ZERO
             : !strcmp(cmd, "lab3 pointer-default") ? POINTER_DEFAULT
                                                    : -1;
    if (op < 0 && !period && !streaming && strcmp(cmd, "lab3 probe")) {
        send_line("ERR command");
        return;
    }
    if (!device_is_ready(twim) && device_init(twim)) {
        send_line("ERR i2c");
        return;
    }
    struct probe p;
    int rc;
    if (op >= 0) {
        rc = configure_sensor(&p, op);
        if (!rc) {
            k_msleep(op == SENSOR_RESET ? 900 : 300);
            rc = inspect(&p, false);
        }
    } else
        rc = inspect(&p, streaming || period != 0);
    char line[220], id[15], rates[45], xy[29], status[5];
    hex(id, p.id, sizeof p.id);
    hex(rates, p.rates, sizeof p.rates);
    hex(xy, p.xy, sizeof p.xy);
    hex(status, p.status, sizeof p.status);
    snprintk(line, sizeof line, "P %d %u %u %u %u %s %s %s %s", rc, period, powered, p.retries,
             p.acknowledged, id, rates, xy, status);
    send_line(line);
    if (!rc && streaming)
        live(&p.limits);
    if (rc || !period)
        return;
    k_msleep(100);
    const char *reason;
    unsigned n = collect(period, &reason, p.id);
    dump(p.limits, n, reason, period);
}

int main(void) {
    if (!device_is_ready(cdc))
        return 1;
    char cmd[32];
    unsigned used = 0;
    bool bad = false;
    for (;;) {
        uint8_t c;
        if (!connected()) {
            used = 0;
            bad = false;
            k_msleep(10);
            continue;
        }
        if (uart_poll_in(cdc, &c)) {
            k_msleep(2);
            continue;
        }
        if (c == '\n') {
            cmd[used] = 0;
            if (!bad && used)
                command(cmd);
            used = 0;
            bad = false;
            while (!uart_poll_in(cdc, &c)) {
            }
        } else if (used >= sizeof cmd - 1 || c < 32 || c > 126)
            bad = true;
        else
            cmd[used++] = c;
    }
}
