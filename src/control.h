// SPDX-License-Identifier: GPL-3.0-only
#pragma once
#include <zephyr/kernel.h>

struct touch_status {
    atomic_t armed, synced, paired, sec, mtu, interval, subscribed, selected;
    atomic_t valid, last_ms, contacts, faults, dropped, error;
};
extern struct touch_status stats;
void output_arm(bool enabled);
void output_reset(void);
bool tps43_pairing_open(void);

extern atomic_t split_security, key_drops, key_failures;
bool split_permit(const char *peer);
bool local_identity(char *out);
