// SPDX-License-Identifier: GPL-3.0-only
#include <zephyr/kernel.h>
#include <zephyr/bluetooth/bluetooth.h>
#include <zephyr/bluetooth/gatt.h>
#include <zephyr/sys/byteorder.h>
#include <zephyr/sys/printk.h>
#include <zephyr/drivers/hwinfo.h>
#include <zmk/ble.h>
#include <zmk/hog.h>
#include <zmk/events/position_state_changed.h>
#include "maps.h"
#include "lab.h"

// Give each GATT topology its own static address before ZMK calls bt_enable.
// Use the device ID, distinct from the default Nordic device address.
static int lab_identity(void) {
    uint8_t id[8];
    if (hwinfo_get_device_id(id, sizeof id) != sizeof id)
        return -EIO;
    bt_addr_le_t addr = {.type = BT_ADDR_LE_RANDOM};
    memcpy(addr.a.val, id, 6);
    addr.a.val[5] |= 0xc0;
#ifdef LAB_COMBO
    addr.a.val[0] ^= 0x42;
#else
    addr.a.val[0] ^= 0x41;
#endif
    return bt_id_create(&addr, NULL);
}
SYS_INIT(lab_identity, APPLICATION, 40);
BUILD_ASSERT(CONFIG_ZMK_BLE_INIT_PRIORITY > 40);

static struct features features = {.mode = 1};
static atomic_t reads, writes;
static void reset_session(struct bt_conn *c, uint8_t reason) {
    features = (struct features){.mode = 1};
    atomic_clear(&reads);
    atomic_clear(&writes);
}
BT_CONN_CB_DEFINE(lab_conn) = {.disconnected = reset_session};

struct bytes {
    const uint8_t *data;
    size_t len;
};
static ssize_t read_bytes(struct bt_conn *c, const struct bt_gatt_attr *a, void *buf, uint16_t len,
                          uint16_t off) {
    const struct bytes *v = a->user_data;
    return bt_gatt_attr_read(c, a, buf, len, off, v->data, v->len);
}
static ssize_t read_report(struct bt_conn *c, const struct bt_gatt_attr *a, void *buf, uint16_t len,
                           uint16_t off) {
    const uint8_t *ref = a->user_data;
    uint8_t data[MAX_FEATURE] = {0};
    size_t n = 0;
    if (ref[1] == 3) {
        atomic_inc(&reads);
        n = feature_read(&features, ref[0], data);
    } else if (ref[0] == 0x90) {
        data[0] = 5;
        data[1] = 100;
        n = 2;
    }
#ifdef LAB_COMBO
    else if (ref[0] == 0x31) {
        n = sizeof(struct zmk_hid_keyboard_report_body);
        memcpy(data, &zmk_hid_get_keyboard_report()->body, n);
    }
#endif
    return bt_gatt_attr_read(c, a, buf, len, off, data, n);
}
static ssize_t read_ref(struct bt_conn *c, const struct bt_gatt_attr *a, void *buf, uint16_t len,
                        uint16_t off) {
    return bt_gatt_attr_read(c, a, buf, len, off, a->user_data, 2);
}
static ssize_t write_report(struct bt_conn *c, const struct bt_gatt_attr *a, const void *buf,
                            uint16_t len, uint16_t off, uint8_t flags) {
    if (off)
        return BT_GATT_ERR(BT_ATT_ERR_INVALID_OFFSET);
    const uint8_t *ref = a->user_data;
    if (ref && ref[1] == 3 && len) {
        atomic_inc(&writes);
        feature_write(&features, ref[0], *(const uint8_t *)buf);
    }
    return len; // No physical actuator.
}

static const uint8_t info[] = {0x11, 1, 0, 3};
#define ENC_R BT_GATT_PERM_READ_ENCRYPT
#define ENC_W BT_GATT_PERM_WRITE_ENCRYPT
#define VALUE(uuid, bytes_)                                                                        \
    BT_GATT_CHARACTERISTIC(uuid, BT_GATT_CHRC_READ, ENC_R, read_bytes, NULL,                       \
                           ((struct bytes[]){{bytes_, sizeof(bytes_)}}))
#define HEADER(map)                                                                                \
    BT_GATT_PRIMARY_SERVICE(BT_UUID_HIDS), VALUE(BT_UUID_HIDS_INFO, info),                         \
        VALUE(BT_UUID_HIDS_REPORT_MAP, map),                                                       \
        BT_GATT_CHARACTERISTIC(BT_UUID_HIDS_CTRL_POINT, BT_GATT_CHRC_WRITE_WITHOUT_RESP, ENC_W,    \
                               NULL, write_report, NULL)
#define REF(id, type) ((uint8_t[]){id, type})
#define REFERENCE(id, type)                                                                        \
    BT_GATT_DESCRIPTOR(BT_UUID_HIDS_REPORT_REF, ENC_R, read_ref, NULL, REF(id, type))
#define INPUT(id)                                                                                  \
    BT_GATT_CHARACTERISTIC(BT_UUID_HIDS_REPORT, BT_GATT_CHRC_READ | BT_GATT_CHRC_NOTIFY, ENC_R,    \
                           read_report, NULL, REF(id, 1)),                                         \
        BT_GATT_CCC(NULL, ENC_R | ENC_W), REFERENCE(id, 1)
#define WRITABLE(id, type, extra)                                                                  \
    BT_GATT_CHARACTERISTIC(BT_UUID_HIDS_REPORT, BT_GATT_CHRC_READ | BT_GATT_CHRC_WRITE | extra,    \
                           ENC_R | ENC_W, read_report, write_report, REF(id, type)),               \
        REFERENCE(id, type)
#define FEATURE(id) WRITABLE(id, 3, 0)

// Zephyr sorts static services by symbol name. HEADER occupies attributes 0..6.
BT_GATT_SERVICE_DEFINE(lab01_management, HEADER(management_map), INPUT(0x90));
BT_GATT_SERVICE_DEFINE(lab02_touch, HEADER(touch_map), INPUT(2), FEATURE(0), FEATURE(1), FEATURE(2),
                       FEATURE(0xdb), FEATURE(0xd1), FEATURE(0xd3), FEATURE(0xd0), FEATURE(0xa1),
                       FEATURE(0xd9), FEATURE(0x7f), FEATURE(0xc8), FEATURE(0xf1));
BT_GATT_SERVICE_DEFINE(lab03_actuator, HEADER(actuator_map), FEATURE(0x22), FEATURE(0x23),
                       WRITABLE(0x53, 2, BT_GATT_CHRC_WRITE_WITHOUT_RESP));
#define TOUCH (&attr_lab02_touch[8])
#ifdef LAB_COMBO
BT_GATT_SERVICE_DEFINE(lab04_keyboard, HEADER(keyboard_map), INPUT(0x31));
#define KEYBOARD (&attr_lab04_keyboard[8])
BUILD_ASSERT(sizeof(struct zmk_hid_keyboard_report_body) == 8);
#endif

static bool subscribed(struct bt_conn *c, const struct bt_gatt_attr *a) {
    return c && bt_conn_get_security(c) >= BT_SECURITY_L2 &&
           bt_gatt_is_subscribed(c, a, BT_GATT_CCC_NOTIFY);
}
static bool keyboard_ready(struct bt_conn *c) {
#ifdef LAB_COMBO
    return subscribed(c, KEYBOARD);
#else
    return false;
#endif
}
void describe_link(char *buf, size_t size) {
    struct bt_conn *c = zmk_ble_active_profile_conn();
    struct bt_conn_info ci = {0};
    if (c)
        bt_conn_get_info(c, &ci);
    snprintk(buf, size,
             "lab2 %s profile=%d sec=%u mtu=%u interval=%u touch=%d keyboard=%d reads=%d writes=%d "
             "up=%u",
             IS_ENABLED(LAB_COMBO) ? "combo" : "pad", !zmk_ble_active_profile_is_open(),
             c ? bt_conn_get_security(c) : 0, c ? bt_gatt_get_mtu(c) : 0, ci.le.interval,
             subscribed(c, TOUCH), keyboard_ready(c), (int)atomic_get(&reads),
             (int)atomic_get(&writes), k_uptime_get_32());
    if (c)
        bt_conn_unref(c);
}

static int send_input(struct bt_conn *c, const struct bt_gatt_attr *a, const void *buf, size_t n) {
    for (int i = 0; i < 5; i++) {
        if (!subscribed(c, a))
            return -ENOTCONN;
        if (bt_gatt_get_mtu(c) < n + 3)
            return -EMSGSIZE;
        int err = bt_gatt_notify(c, a, buf, n);
        if (err != -ENOMEM && err != -EAGAIN)
            return err;
        k_msleep(3);
    }
    return -EAGAIN;
}

int zmk_hog_send_consumer_report(struct zmk_hid_consumer_report_body *body) { return -ENOTSUP; }
#ifdef LAB_COMBO
// Only allow reports synchronous with the console's deliberate ZMK position event.
static struct bt_conn *key_link;
static k_tid_t key_thread;
static int key_result;
static bool expected_down;
int zmk_hog_send_keyboard_report(struct zmk_hid_keyboard_report_body *body) {
    if (key_thread != k_current_get() || !key_link)
        return -EACCES;
    const uint8_t expected[8] = {0, 0, expected_down ? 0x0e : 0};
    if (memcmp(body, expected, sizeof expected))
        return key_result = -EINVAL;
    return key_result = send_input(key_link, KEYBOARD, body, sizeof(*body));
}
static int key_event(struct bt_conn *c, bool down) {
    key_thread = k_current_get();
    key_link = c;
    expected_down = down;
    key_result = -ENOMSG;
    raise_zmk_position_state_changed(
        (struct zmk_position_state_changed){.source = ZMK_POSITION_STATE_CHANGE_SOURCE_LOCAL,
                                            .position = 0,
                                            .state = down,
                                            .timestamp = k_uptime_get()});
    key_link = NULL;
    key_thread = NULL;
    // Retry a failed release from the cleared ZMK report, never replay a press.
    if (!down && key_result && keyboard_ready(c)) {
        struct zmk_hid_keyboard_report_body *body = &zmk_hid_get_keyboard_report()->body;
        if (!memcmp(body, (uint8_t[8]){0}, 8))
            key_result = send_input(c, KEYBOARD, body, sizeof(*body));
        if (key_result)
            bt_conn_disconnect(c, BT_HCI_ERR_REMOTE_USER_TERM_CONN);
    }
    return key_result;
}
#else
int zmk_hog_send_keyboard_report(struct zmk_hid_keyboard_report_body *body) { return -ENOTSUP; }
#endif

int run_trace(enum trace t) {
    if (t >= INVALID)
        return -EINVAL;
    struct bt_conn *c = zmk_ble_active_profile_conn();
    if (!c)
        return -ENOTCONN;
    if (!subscribed(c, TOUCH) || (t == OVERLAP && !keyboard_ready(c)) ||
        bt_gatt_get_mtu(c) < (14 + 9 * fingers(t))) {
        bt_conn_unref(c);
        return -EACCES;
    }
    // Hold this connection reference until cleanup. Never resume on another link.
    static unsigned first_id = 1;
    uint8_t buf[MAX_TOUCH];
    int err = 0;
    unsigned end = steps(t);
    int64_t start = k_uptime_get();
#ifdef LAB_COMBO
    bool held = false;
#endif
    for (unsigned i = 0; i < end; i++) {
        size_t n = frame(t, i, first_id, k_uptime_get_32(), buf);
        err = send_input(c, TOUCH, buf, n);
        if (err)
            break;
#ifdef LAB_COMBO
        if (t == OVERLAP && (i == 40 || i == 48)) {
            held = i == 40;
            err = key_event(c, held);
            if (err)
                break;
        }
#endif
        int64_t target = start + (i + 1) * STEP_MS;
        if (k_uptime_get() > target + STEP_MS) {
            err = -ETIMEDOUT;
            break;
        }
        k_sleep(K_TIMEOUT_ABS_MS(target));
    }
#ifdef LAB_COMBO
    if (held)
        key_event(c, false);
#endif
    uint32_t lift = k_uptime_get_32();
    for (unsigned j = 0; j < 4; j++) {
        unsigned delta = (unsigned[]){0, 10, 10, 20}[j];
        if (j == 1 || j == 3)
            k_msleep(10);
        size_t n = frame(t, end + j, first_id, lift + delta, buf);
        int rc = send_input(c, TOUCH, buf, n);
        if (rc && !err)
            err = rc;
    }
    first_id = (first_id - 1 + fingers(t)) % 15 + 1;
    while (!err && k_uptime_get_32() - lift < 242) {
        k_msleep(STEP_MS);
        size_t n = frame(t, end + 3, first_id, k_uptime_get_32(), buf);
        err = send_input(c, TOUCH, buf, n);
    }
    bt_conn_unref(c);
    return err;
}
