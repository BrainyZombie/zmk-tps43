// SPDX-License-Identifier: GPL-3.0-only
#include "apple/encoder.h"
#include "control.h"
#include <hal/nrf_power.h>
#include <zephyr/drivers/uart.h>
#include <zephyr/sys/crc.h>
#include <zephyr/sys/printk.h>
#include <zephyr/sys/reboot.h>
#include <zephyr/bluetooth/bluetooth.h>
#include <zmk/ble.h>
#include <zmk/endpoints.h>
#include <string.h>

BUILD_ASSERT(IS_ENABLED(CONFIG_ZMK_USB) && !IS_ENABLED(CONFIG_USB_DEVICE_INITIALIZE_AT_BOOT));
BUILD_ASSERT(CONFIG_ZMK_BOOTMODE_BOOTLOADER_MAGIC_VALUE == 0x57);
static const struct device *const cdc = DEVICE_DT_GET(DT_NODELABEL(recovery));
static atomic_t pairing;
extern int update_advertising(void);
bool tps43_pairing_open(void) { return atomic_get(&pairing); }

static void close_pair(struct k_work *work) {
    atomic_clear(&pairing);
    update_advertising();
}
K_WORK_DELAYABLE_DEFINE(close_work, close_pair);

static void open_pair(struct k_work *work) {
    if (zmk_ble_active_profile_is_open()) {
        atomic_set(&pairing, 1);
        k_work_reschedule(&close_work, K_SECONDS(120));
        if (update_advertising())
            atomic_clear(&pairing);
    }
}
K_WORK_DEFINE(open_work, open_pair);

static void select_ble(struct k_work *work) {
    zmk_endpoint_set_preferred_transport(ZMK_TRANSPORT_BLE);
}
K_WORK_DEFINE(select_work, select_ble);

// No waits for a peer, sensor, endpoint or system workqueue on the recovery path.
static bool reply(const char *s) {
    char line[384];
    int n = snprintk(line, sizeof line, "%s %08x\n", s, crc32_ieee((const uint8_t *)s, strlen(s)));
    return n > 0 && n < sizeof line && uart_fifo_fill(cdc, (uint8_t *)line, n) == n;
}
__attribute__((noinline)) void tps43_command(const char *cmd) {
    if (!strcmp(cmd, "e5 restart") || !strcmp(cmd, "e5 bootloader")) {
        bool dfu = !strcmp(cmd, "e5 bootloader");
        if (!reply(dfu ? "UF2" : "RESTART"))
            return;
        k_msleep(250);
        nrf_power_gpregret_set(NRF_POWER, 0, dfu ? 0x57 : 0x00);
        sys_reboot(SYS_REBOOT_WARM);
    } else if (!strcmp(cmd, "e5 version")) {
        reply("TPS43/5A5");
    } else if (!strcmp(cmd, "e5 status")) {
        char s[360];
#define V(x) ((unsigned)atomic_get(&stats.x))
        snprintk(s, sizeof s,
                 "armed=%u sync=%u paired=%u pairing=%u sec=%u mtu=%u interval=%u sub=%u ble=%u "
                 "valid=%u age=%u mode=%u contacts=%u down=%u lift=%u cancel=%u faults=%u "
                 "sent=%u dropped=%u resets=%u pressure=%u err=%u up=%u",
                 V(armed), V(synced), V(paired), tps43_pairing_open(), V(sec), V(mtu), V(interval),
                 V(subscribed), V(selected), V(valid), k_uptime_get_32() - V(last_ms), V(mode),
                 V(contacts), V(downs), V(lifts), V(cancelled), V(faults), V(sent), V(dropped),
                 V(resets), V(pressure), V(error), k_uptime_get_32());
        reply(s);
    } else if (!strcmp(cmd, "e5 pair")) {
        k_work_submit(&open_work);
        reply("PAIR requested");
    } else if (!strcmp(cmd, "e5 arm")) {
        if (!V(subscribed) || !V(paired) || V(mtu) < TOUCH_MTU || !V(valid) ||
            k_uptime_get_32() - V(last_ms) > 500) {
            reply("NOT READY");
            return;
        }
        k_work_submit(&select_work);
        output_arm(true);
        reply("ARM requested");
    } else if (!strcmp(cmd, "e5 disarm")) {
        output_arm(false);
        reply("DISARM");
    } else
        reply("ERR command");
}
static void recovery_thread(void *a, void *b, void *c) {
    char line[32];
    unsigned used = 0;
    bool bad = false;
    for (;;) {
        uint32_t dtr = 0;
        uint8_t ch;
        if (!device_is_ready(cdc) || uart_line_ctrl_get(cdc, UART_LINE_CTRL_DTR, &dtr) || !dtr) {
            used = 0;
            bad = false;
            k_msleep(30);
        } else if (uart_poll_in(cdc, &ch)) {
            k_msleep(8);
        } else if (ch == '\n') {
            line[used] = 0;
            if (!bad && used)
                tps43_command(line);
            used = 0;
            bad = false;
        } else if (used >= sizeof line - 1 || ch < 32 || ch > 126) {
            bad = true;
        } else
            line[used++] = ch;
    }
}
K_THREAD_DEFINE(tps43_recovery, 4096, recovery_thread, NULL, NULL, NULL, 4, 0, 100);
