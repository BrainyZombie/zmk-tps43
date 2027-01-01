// SPDX-License-Identifier: GPL-3.0-only
#ifdef CONFIG_TPS43
#include "apple/encoder.h"
#endif
#include "control.h"
#include <hal/nrf_power.h>
#include <string.h>
#include <zephyr/bluetooth/bluetooth.h>
#include <zephyr/drivers/uart.h>
#include <zephyr/sys/crc.h>
#include <zephyr/sys/printk.h>
#include <zephyr/sys/reboot.h>
#include <zmk/ble.h>
#include <zmk/endpoints.h>

BUILD_ASSERT(IS_ENABLED(CONFIG_USB_DEVICE_STACK) &&
             !IS_ENABLED(CONFIG_USB_DEVICE_INITIALIZE_AT_BOOT));
BUILD_ASSERT(CONFIG_ZMK_BOOTMODE_BOOTLOADER_MAGIC_VALUE == 0x57);
static const struct device *const cdc = DEVICE_DT_GET(DT_NODELABEL(recovery));
#if defined(CONFIG_TPS43) && !defined(CONFIG_TPS43_DAILY)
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

// No waits for a peer, sensor, endpoint or system workqueue on the recovery
// path.
static bool reply(const char *s) {
    char line[IS_ENABLED(CONFIG_TPS43_DAILY) ? 64 : 384];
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
#ifdef CONFIG_TPS43_DAILY
#ifdef CONFIG_TPS43_LEFT
        reply("TPS43/6BL-daily-recovery");
#elif defined(CONFIG_ZMK_STUDIO)
        reply("TPS43/6BR-daily-recovery");
#else
        reply("TPS43/6BR-daily-no-studio-recovery");
#endif
#else
#ifdef CONFIG_TPS43_PRESSURE_PROBE
        reply("TPS43/6BR-press1");
    } else if (!strcmp(cmd, "e5 pressure-start") || !strcmp(cmd, "e5 pressure")) {
        char s[360];
        pressure_read(s, !strcmp(cmd, "e5 pressure-start"));
        reply(s);
#else
        reply(IS_ENABLED(CONFIG_TPS43_LEFT) ? "TPS43/6BL-mac2" : "TPS43/6BR-mac2");
#endif
    } else if (!strcmp(cmd, "e5 identity")) {
        char id[13];
        reply(local_identity(id) ? id : "NOT READY");
    } else if (!strncmp(cmd, "e5 permit ", 10)) {
        reply(split_permit(cmd + 10) ? "PERMIT" : "DENIED");
    } else if (!strcmp(cmd, "e5 keys") ||
               (IS_ENABLED(CONFIG_TPS43_LEFT) && !strcmp(cmd, "e5 status"))) {
        char s[192];
        snprintk(s, sizeof s, "split_sec=%u drops=%u failed=%u up=%u",
                 (unsigned)atomic_get(&split_security), (unsigned)atomic_get(&key_drops),
                 (unsigned)atomic_get(&key_failures), k_uptime_get_32());
        reply(s);
#ifdef CONFIG_TPS43
    } else if (!strcmp(cmd, "e5 usb") || !strcmp(cmd, "e5 ble")) {
        // Diagnostic routing never overrides a live trial. Keymap routing is
        // independent.
        if (atomic_get(&stats.armed)) {
            reply("DISARM FIRST");
            return;
        }
        k_work_submit(cmd[3] == 'u' ? &usb_work : &select_work);
        reply("ROUTE requested");
    } else if (!strcmp(cmd, "e5 status")) {
        char s[360];
#define V(x) ((unsigned)atomic_get(&stats.x))
        snprintk(s, sizeof s,
                 "armed=%u sync=%u paired=%u pairing=%u sec=%u mtu=%u interval=%u "
                 "sub=%u ble=%u "
                 "usb=%u feature=%u usb_tx=%u ble_tx=%u "
                 "valid=%u age=%u contacts=%u faults=%u dropped=%u err=%u up=%u",
                 V(armed), V(synced), V(paired), tps43_pairing_open(), V(sec), V(mtu), V(interval),
                 V(subscribed), V(selected), V(wired), V(feature), V(usb_tx), V(ble_tx), V(valid),
                 k_uptime_get_32() - V(last_ms), V(contacts), V(faults), V(dropped), V(error),
                 k_uptime_get_32());
        reply(s);
    } else if (!strcmp(cmd, "e5 pair")) {
        k_work_submit(&open_work);
        reply("PAIR requested");
    } else if (!strcmp(cmd, "e5 arm") || !strcmp(cmd, "e5 arm-usb")) {
        bool usb = !strcmp(cmd, "e5 arm-usb");
        bool ready =
            usb ? V(wired) && V(feature) : V(subscribed) && V(paired) && V(mtu) >= TOUCH_MTU;
        if (V(error) || !ready || !V(valid) || k_uptime_get_32() - V(last_ms) > 500) {
            reply("NOT READY");
            return;
        }
        if (!usb)
            k_work_submit(&select_work);
        output_arm(true);
        reply("ARM requested");
    } else if (!strcmp(cmd, "e5 disarm")) {
        output_arm(false);
        reply("DISARM");
#endif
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
