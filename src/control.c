// SPDX-License-Identifier: GPL-3.0-only
#ifdef CONFIG_TPS43
#include "apple/encoder.h"
#endif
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

BUILD_ASSERT(IS_ENABLED(CONFIG_USB_DEVICE_STACK) && !IS_ENABLED(CONFIG_USB_DEVICE_INITIALIZE_AT_BOOT));
BUILD_ASSERT(CONFIG_ZMK_BOOTMODE_BOOTLOADER_MAGIC_VALUE == 0x57);
static const struct device *const cdc = DEVICE_DT_GET(DT_NODELABEL(recovery));
#ifdef CONFIG_TPS43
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
static void select_usb(struct k_work *work) {
    zmk_endpoint_set_preferred_transport(ZMK_TRANSPORT_USB);
}
K_WORK_DEFINE(usb_work, select_usb);

#endif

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
        reply(IS_ENABLED(CONFIG_TPS43_LEFT) ? "TPS43/6BL" : "TPS43/6BR");
    } else if ((!strncmp(cmd, "e5 link ", 8) || !strncmp(cmd, "e5 half ", 8)) && cmd[8] && !cmd[9] &&
               strchr("0123456789abcdef", cmd[8])) {
        unsigned back = cmd[8] <= '9' ? cmd[8] - '0' : cmd[8] - 'a' + 10;
        struct link_event e = link_history(cmd[3] == 'h', back);
        char s[224];
        snprintk(s, sizeof s, "seq=%u session=%u up=%u kind=%u interval=%u latency=%u "
                 "timeout=%u mtu=%u reason=%u", e.seq, e.session, e.up, e.kind,
                 e.interval, e.latency, e.timeout, e.mtu, e.reason);
        reply(s);
    } else if (!strcmp(cmd, "e5 identity")) {
        char id[13];
        reply(local_identity(id) ? id : "NOT READY");
    } else if (!strncmp(cmd, "e5 permit ", 10)) {
        reply(split_permit(cmd + 10) ? "PERMIT" : "DENIED");
    } else if (!strcmp(cmd, "e5 keys") ||
               (IS_ENABLED(CONFIG_TPS43_LEFT) && !strcmp(cmd, "e5 status"))) {
        char s[192];
        snprintk(s, sizeof s, "split_sec=%u local=%u remote=%u drops=%u failed=%u up=%u",
                 (unsigned)atomic_get(&split_security), (unsigned)atomic_get(&local_edges),
                 (unsigned)atomic_get(&split_edges), (unsigned)atomic_get(&key_drops),
                 (unsigned)atomic_get(&key_failures), k_uptime_get_32());
        reply(s);
#ifdef CONFIG_TPS43
    } else if (!strcmp(cmd, "e5 usb") || !strcmp(cmd, "e5 ble")) {
        if (atomic_get(&stats.armed)) {
            reply("DISARM FIRST");
            return;
        }
        k_work_submit(cmd[3] == 'u' ? &usb_work : &select_work);
        reply("ROUTE requested");
    } else if (!strcmp(cmd, "e5 metrics")) {
        struct delivery d = delivery_snapshot();
        char s[360];
        snprintk(s, sizeof s, "replaced=%u late=%u skipped=%u overflow=%u stale=%u failed=%u "
                 "peak_depth=%u frames=%u max_us=%u over5=%u over10=%u over15=%u "
                 "latency=%u timeout=%u budget=%u",
                 d.replaced, d.late, d.skipped, d.overflow, d.stale, d.failed, d.peak_depth,
                 d.frames, d.max_us, d.over5, d.over10, d.over15, (unsigned)atomic_get(&stats.latency),
                 (unsigned)atomic_get(&stats.timeout), (unsigned)atomic_get(&stats.budget));
        reply(s);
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
#endif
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
