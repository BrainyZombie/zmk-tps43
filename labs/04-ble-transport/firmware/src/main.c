#include "radio.h"
#include "session.h"
#include <hal/nrf_power.h>
#include <string.h>
#include <zephyr/drivers/uart.h>
#include <zephyr/sys/crc.h>
#include <zephyr/sys/printk.h>
#include <zephyr/sys/reboot.h>

static const struct device *const cdc = DEVICE_DT_GET(DT_NODELABEL(capture));
static bool connected(void) {
    uint32_t dtr = 0;
    return !uart_line_ctrl_get(cdc, UART_LINE_CTRL_DTR, &dtr) && dtr;
}

// This CDC driver copies to its ring immediately, even with a stalled consumer.
// Single writes prevent interleaving command replies with data.
void send_line(const char *line) {
    char buf[96];
    if (strlen(line) + 11 > sizeof buf)
        return;
    int n = snprintk(buf, sizeof buf, "%s %08x\n", line,
                     crc32_ieee((const uint8_t *)line, strlen(line)));
    uart_fifo_fill(cdc, (uint8_t *)buf, n);
}
void send_sample(struct packet *p) {
    seal(p);
    if (uart_fifo_fill(cdc, (uint8_t *)p, sizeof *p) != sizeof *p)
        p->usb_short++;
}

K_MSGQ_DEFINE(requests, sizeof(struct request), 1, 4);
static atomic_t running, busy, heartbeat;
bool session_running(void) { return atomic_get(&running) != 0; }

static void sensor_worker(void *a, void *b, void *c) {
    struct request r;
    for (;;) {
        k_msgq_get(&requests, &r, K_FOREVER);
        acquire(&r);
        atomic_clear(&running);
        memset(r.token, 0, sizeof r.token);
        atomic_clear(&busy);
    }
}
K_THREAD_DEFINE(sensor, 6144, sensor_worker, NULL, NULL, NULL, 5, 0, 0);

// A preset carries only session identity, routing and the per-run token.
// It cannot be confused with a truncated full-profile start.
static bool parse_request(const char *cmd, struct request *r) {
    static const char full[] = "lab4 start ", preset[] = "lab4 preset ";
    if (!strncmp(cmd, full, sizeof full - 1)) {
        const char *hex = cmd + sizeof full - 1;
        if (strlen(hex) != 2 * sizeof *r ||
            hex2bin(hex, strlen(hex), (uint8_t *)r, sizeof *r) != sizeof *r)
            return false;
    } else if (!strncmp(cmd, preset, sizeof preset - 1)) {
        const char *hex = cmd + sizeof preset - 1;
        const size_t prefix = offsetof(struct request, profile);
        if (strlen(hex) != 2 * (prefix + sizeof r->token) ||
            hex2bin(hex, 2 * prefix, (uint8_t *)r, prefix) != prefix ||
            hex2bin(hex + 2 * prefix, 2 * sizeof r->token, r->token, sizeof r->token) !=
                sizeof r->token)
            return false;
        r->profile = default_profile;
    } else
        return false;
    return r->run && r->mode <= COMPARE && r->policy <= ADAPTIVE && valid_profile(&r->profile);
}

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
        send_line("TPS43/4B5");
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
    if (!parse_request(cmd, &r)) {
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
