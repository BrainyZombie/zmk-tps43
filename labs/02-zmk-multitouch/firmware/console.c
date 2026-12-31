// SPDX-License-Identifier: GPL-3.0-only
#include <zephyr/kernel.h>
#include <zephyr/drivers/uart.h>
#include <zephyr/sys/printk.h>
#include <zmk/ble.h>
#include <string.h>
#include <zephyr/retention/bootmode.h>
#include <zephyr/sys/reboot.h>
#include "lab.h"

static const struct device *const serial = DEVICE_DT_GET(DT_NODELABEL(lab_uart));
extern int update_advertising(void);
static atomic_t pairing;
bool lab_pairing_open(void) { return atomic_get(&pairing) != 0; }
static void close_pairing(struct k_work *work) {
    atomic_clear(&pairing);
    update_advertising();
}
K_WORK_DELAYABLE_DEFINE(pair_timeout, close_pairing);

static void reply(const char *line) {
    while (*line)
        uart_poll_out(serial, *line++);
    uart_poll_out(serial, '\n');
}

static void request(const char *cmd) {
    char response[180];
    if (!strcmp(cmd, "lab status")) {
        describe_link(response, sizeof response);
        reply(response);
        return;
    }
    if (!strcmp(cmd, "lab restart") || !strcmp(cmd, "lab bootloader")) {
        bool dfu = !strcmp(cmd, "lab bootloader");
        if (bootmode_set(dfu ? BOOT_MODE_TYPE_BOOTLOADER : BOOT_MODE_TYPE_NORMAL)) {
            reply("boot mode failed");
            return;
        }
        reply(dfu ? "bootloader" : "restart");
        k_msleep(250);
        sys_reboot(SYS_REBOOT_WARM);
        return;
    }
    if (!strcmp(cmd, "lab pair")) {
        if (!zmk_ble_active_profile_is_open()) {
            reply("profile occupied");
            return;
        }
        atomic_set(&pairing, 1);
        k_work_reschedule(&pair_timeout, K_SECONDS(120));
        reply(update_advertising() ? "advertising failed" : "pairing 120s");
        return;
    }
    enum trace t = !strncmp(cmd, "lab play ", 9) ? parse_trace(cmd + 9) : INVALID;
    if (t == INVALID) {
        reply("invalid");
        return;
    }
    int rc = run_trace(t);
    if (rc)
        snprintk(response, sizeof response, "aborted %d", rc);
    reply(rc ? response : "queued");
}

static void console(void *a, void *b, void *c) {
    if (!device_is_ready(serial))
        return;
    char line[32];
    unsigned used = 0;
    bool bad = false;
    for (;;) {
        uint8_t ch;
        uint32_t dtr = 0;
        if (uart_line_ctrl_get(serial, UART_LINE_CTRL_DTR, &dtr) || !dtr) {
            used = 0;
            bad = false;
            while (!uart_poll_in(serial, &ch)) {
            }
            k_msleep(10);
            continue;
        }
        if (uart_poll_in(serial, &ch)) {
            k_msleep(2);
            continue;
        }
        if (ch == '\n') {
            line[used] = 0;
            if (!bad)
                request(line);
            else
                reply("invalid");
            used = 0;
            bad = false;
            // Never defer a second trigger received during a trace.
            while (!uart_poll_in(serial, &ch)) {
            }
        } else if (used >= sizeof(line) - 1 || ch < 32 || ch > 126)
            bad = true;
        else
            line[used++] = ch;
    }
}
K_THREAD_DEFINE(lab_console, 4096, console, NULL, NULL, NULL, 6, 0, 500);
