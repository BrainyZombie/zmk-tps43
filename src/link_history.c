// SPDX-License-Identifier: GPL-3.0-only
// Single, standalone host only. Keep negotiation events even before CDC opens.
#include "control.h"
#include <zephyr/bluetooth/conn.h>
#include <zephyr/bluetooth/gatt.h>

BUILD_ASSERT(CONFIG_BT_MAX_CONN == 1);
BUILD_ASSERT(CONFIG_ZMK_BLE_INIT_PRIORITY > 41);
static struct k_spinlock history_lock;
static struct link_event events[16];
static unsigned sequence, sessions;

static void record_link(unsigned kind, unsigned interval, unsigned latency, unsigned timeout,
                        unsigned mtu, unsigned reason) {
    K_SPINLOCK(&history_lock) {
        if (kind == LINK_UP)
            sessions++;
        sequence++;
        events[sequence % ARRAY_SIZE(events)] = (struct link_event){
            .seq = sequence, .session = sessions, .up = k_uptime_get_32(), .kind = kind,
            .interval = interval, .latency = latency, .timeout = timeout, .mtu = mtu,
            .reason = reason};
    }
}

struct link_event link_history(unsigned back) {
    struct link_event event = {0};
    K_SPINLOCK(&history_lock) {
        if (back < ARRAY_SIZE(events) && back < sequence)
            event = events[(sequence - back) % ARRAY_SIZE(events)];
    }
    return event;
}

static void snapshot(struct bt_conn *conn, unsigned kind, unsigned mtu) {
    struct bt_conn_info info = {0};
    if (bt_conn_get_info(conn, &info))
        return;
    record_link(kind, info.le.interval, info.le.latency, info.le.timeout, mtu, 0);
}
static void link_connected(struct bt_conn *conn, uint8_t error) {
    if (!error)
        snapshot(conn, LINK_UP, bt_gatt_get_mtu(conn));
}
static void link_updated(struct bt_conn *conn, uint16_t interval, uint16_t latency,
                         uint16_t timeout) {
    record_link(LINK_PARAMS, interval, latency, timeout, bt_gatt_get_mtu(conn), 0);
}
static void link_disconnected(struct bt_conn *conn, uint8_t reason) {
    record_link(LINK_DOWN, 0, 0, 0, 0, reason);
}
static void link_mtu(struct bt_conn *conn, uint16_t tx, uint16_t rx) {
    snapshot(conn, LINK_MTU, tx);
}
BT_CONN_CB_DEFINE(host_history) = {.connected = link_connected,
                                   .le_param_updated = link_updated,
                                   .disconnected = link_disconnected};
static struct bt_gatt_cb gatt_history = {.att_mtu_updated = link_mtu};
static int init_history(void) {
    bt_gatt_cb_register(&gatt_history);
    return 0;
}
SYS_INIT(init_history, APPLICATION, 41);
