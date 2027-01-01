// SPDX-License-Identifier: GPL-3.0-only
#pragma once
#include <zephyr/kernel.h>

struct touch_status {
#ifdef CONFIG_TPS43_DAILY
    atomic_t armed, synced, selected, wired;
#else
    atomic_t armed, synced, paired, sec, mtu, interval, subscribed, selected;
    atomic_t wired, feature, usb_tx, ble_tx;
    atomic_t valid, last_ms, contacts, faults, dropped, error;
#endif
};
extern struct touch_status stats;
#ifdef CONFIG_TPS43_PRESSURE_PROBE
void pressure_read(char line[360], bool start);
#endif
void output_arm(bool enabled);
void output_reset(void);
void output_usb_changed(void);
void output_ble_changed(void);
void output_wake(void);
bool tps43_pairing_open(void);

extern atomic_t split_security, key_drops, key_failures;
bool split_permit(const char *peer);
bool local_identity(char *out);
