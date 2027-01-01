// SPDX-License-Identifier: GPL-3.0-only
#include "control.h"
#include <zephyr/bluetooth/bluetooth.h>
#include <zephyr/bluetooth/conn.h>
#include <zephyr/drivers/hwinfo.h>
#include <zephyr/sys/util.h>

atomic_t split_security, key_drops, local_edges, split_edges, key_failures;
static struct k_spinlock permit_lock;
static bt_addr_le_t expected;
static int64_t until;

// Only trusted USB exchanges the two random static identities. No peer in source or logs.
bool tps43_split_permitted(const bt_addr_le_t *addr) {
    bool ok;
    K_SPINLOCK(&permit_lock) {
        ok = k_uptime_get() < until && (!addr || !bt_addr_le_cmp(&expected, addr));
    }
    return ok;
}

extern void tps43_split_start(void);
static void start(struct k_work *work) { tps43_split_start(); }
K_WORK_DEFINE(split_start, start);

bool split_permit(const char *peer) {
    bt_addr_le_t addr = {.type = BT_ADDR_LE_RANDOM};
    if (strlen(peer) != 12 || hex2bin(peer, 12, addr.a.val, 6) != 6 ||
        !BT_ADDR_IS_STATIC(&addr.a) || atomic_get(&split_security))
        return false;
    K_SPINLOCK(&permit_lock) {
        expected = addr;
        until = k_uptime_get() + 120000;
    }
    k_work_submit(&split_start);
    return true;
}

bool local_identity(char *out) {
    size_t count = 1;
    bt_addr_le_t addr;
    bt_id_get(&addr, &count);
    return count == 1 && addr.type == BT_ADDR_LE_RANDOM && BT_ADDR_IS_STATIC(&addr.a) &&
           bin2hex(addr.a.val, 6, out, 13) == 12;
}

#ifdef CONFIG_TPS43_LEFT
static enum bt_security_err accept_split(struct bt_conn *conn,
                                         const struct bt_conn_pairing_feat *const feat) {
    return tps43_split_permitted(bt_conn_get_dst(conn)) ? BT_SECURITY_ERR_SUCCESS
                                                        : BT_SECURITY_ERR_PAIR_NOT_ALLOWED;
}
static const struct bt_conn_auth_cb auth = {.pairing_accept = accept_split};

static int left_identity(void) {
    uint8_t id[8];
    if (hwinfo_get_device_id(id, sizeof id) != sizeof id)
        return -EIO;
    bt_addr_le_t addr = {.type = BT_ADDR_LE_RANDOM};
    memcpy(addr.a.val, id, 6);
    addr.a.val[5] |= 0xc0;
    addr.a.val[0] ^= 0x6b;
    if (bt_id_create(&addr, NULL) != BT_ID_DEFAULT)
        return -EIO;
    return bt_conn_auth_cb_register(&auth);
}
SYS_INIT(left_identity, APPLICATION, 40);
#endif
