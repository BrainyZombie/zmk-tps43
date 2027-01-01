// SPDX-License-Identifier: GPL-3.0-only
#pragma once
#include <zephyr/kernel.h>

struct telemetry {
    atomic_t armed, synced, paired, sec, mtu, interval, subscribed, selected;
    atomic_t valid, last_ms, mode, contacts, downs, lifts, cancelled, faults;
    atomic_t sent, dropped, resets, pressure, error;
    atomic_t latency, timeout, budget;
};
extern struct telemetry stats;
void output_arm(bool enabled);
void output_reset(void);
bool tps43_pairing_open(void);

enum link_kind { LINK_UP = 1, LINK_PARAMS, LINK_MTU, LINK_DOWN, LINK_SECURITY };
struct link_event {
    unsigned seq, session, up, kind, interval, latency, timeout, mtu, reason;
};
struct link_event link_history(bool split, unsigned back);
extern atomic_t split_security, key_drops, local_edges, split_edges, key_failures;
bool split_permit(const char *peer);
bool local_identity(char *out);

struct delivery {
    unsigned replaced, late, skipped, overflow, stale, failed, peak_depth;
    unsigned frames, max_us, over5, over10, over15;
};
struct delivery delivery_snapshot(void);
