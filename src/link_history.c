// SPDX-License-Identifier: GPL-3.0-only
// One ring per role. The initial ATT callback can precede .connected.
#include "control.h"
#include <zephyr/bluetooth/conn.h>
#include <zephyr/bluetooth/gatt.h>

BUILD_ASSERT(CONFIG_ZMK_BLE_INIT_PRIORITY > 41);
static struct k_spinlock history_lock;
static struct history {
    struct link_event events[16];
    unsigned sequence, sessions;
} rings[2];

struct link_event link_history(bool split, unsigned back) {
    struct link_event event = {0};
    struct history *h = &rings[split];
    K_SPINLOCK(&history_lock) {
        if (back < ARRAY_SIZE(h->events) && back < h->sequence)
            event = h->events[(h->sequence - back) % ARRAY_SIZE(h->events)];
    }
    return event;
}

static void record_link(struct bt_conn *conn, unsigned kind, unsigned mtu, unsigned reason) {
    struct bt_conn_info info;
    if (bt_conn_get_info(conn, &info))
        return;
    bool split = IS_ENABLED(CONFIG_TPS43_LEFT) || info.role == BT_CONN_ROLE_CENTRAL;
    struct history *h = &rings[split];
    if (kind == LINK_DOWN)
        memset(&info.le, 0, sizeof info.le);
    K_SPINLOCK(&history_lock) {
        if (kind == LINK_UP)
            h->sessions++;
        h->sequence++;
        h->events[h->sequence % ARRAY_SIZE(h->events)] = (struct link_event){
            .seq = h->sequence, .session = h->sessions, .up = k_uptime_get_32(), .kind = kind,
            .interval = info.le.interval, .latency = info.le.latency, .timeout = info.le.timeout,
            .mtu = mtu, .reason = reason};
        if (split && kind == LINK_DOWN)
            atomic_clear(&split_security);
    }
}

static void link_connected(struct bt_conn *conn, uint8_t error) {
    if (!error)
        record_link(conn, LINK_UP, bt_gatt_get_mtu(conn), 0);
}
static void link_updated(struct bt_conn *conn, uint16_t interval, uint16_t latency,
                         uint16_t timeout) {
    record_link(conn, LINK_PARAMS, bt_gatt_get_mtu(conn), 0);
}
static void link_disconnected(struct bt_conn *conn, uint8_t reason) {
    record_link(conn, LINK_DOWN, 0, reason);
}
static void link_mtu(struct bt_conn *conn, uint16_t tx, uint16_t rx) {
    record_link(conn, LINK_MTU, tx, 0);
}
static void link_security(struct bt_conn *conn, bt_security_t level, enum bt_security_err err) {
    struct bt_conn_info info;
    if (!bt_conn_get_info(conn, &info) &&
        (IS_ENABLED(CONFIG_TPS43_LEFT) || info.role == BT_CONN_ROLE_CENTRAL)) {
        atomic_set(&split_security, err ? 0 : level);
        record_link(conn, LINK_SECURITY, bt_gatt_get_mtu(conn), err);
    }
}
BT_CONN_CB_DEFINE(role_history) = {.connected = link_connected,
                                   .le_param_updated = link_updated,
                                   .security_changed = link_security,
                                   .disconnected = link_disconnected};
static struct bt_gatt_cb gatt_history = {.att_mtu_updated = link_mtu};
static int init_history(void) {
    bt_gatt_cb_register(&gatt_history);
    return 0;
}
SYS_INIT(init_history, APPLICATION, 41);
