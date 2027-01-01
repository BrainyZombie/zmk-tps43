// SPDX-License-Identifier: GPL-3.0-only
#pragma once
#include <zephyr/kernel.h>

struct telemetry {
    atomic_t armed, synced, paired, sec, mtu, interval, subscribed, selected;
    atomic_t valid, last_ms, mode, contacts, downs, lifts, cancelled, faults;
    atomic_t sent, dropped, resets, pressure, error;
};
extern struct telemetry stats;
void output_arm(bool enabled);
void output_reset(void);
bool tps43_pairing_open(void);
