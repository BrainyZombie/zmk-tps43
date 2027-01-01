// SPDX-License-Identifier: GPL-3.0-only
#include <zephyr/kernel.h>
#include <zephyr/bluetooth/bluetooth.h>
#include <zephyr/bluetooth/gatt.h>
#include <zephyr/sys/byteorder.h>
#include <zephyr/drivers/hwinfo.h>
#include <zmk/ble.h>
#include <zmk/hog.h>

#include "maps.h"
#include "features.h"
#include "control.h"
#include "service.h"

const uint8_t management_map[] = {
    0x06, 0x00, 0xff, 0x09, 0x0b, 0xa1, 0x01, 0x85, 0x90, 0x05, 0x85, 0x15,
    0x00, 0x26, 0xff, 0x00, 0x75, 0x08, 0x95, 0x01, 0x09, 0x44, 0x81, 0x02,
    0x09, 0x65, 0x25, 0x64, 0x81, 0x02, 0xc0,
};

// Give each GATT topology its own static address before ZMK calls bt_enable.
// Use the device ID, distinct from the default Nordic device address.
static int tps43_identity(void) {
    uint8_t id[8];
    if (hwinfo_get_device_id(id, sizeof id) != sizeof id)
        return -EIO;
    bt_addr_le_t addr = {.type = BT_ADDR_LE_RANDOM};
    memcpy(addr.a.val, id, 6);
    addr.a.val[5] |= 0xc0;
    addr.a.val[0] ^= 0x55;
    return bt_id_create(&addr, NULL);
}
SYS_INIT(tps43_identity, APPLICATION, 40);
BUILD_ASSERT(CONFIG_ZMK_BLE_INIT_PRIORITY > 40);

static struct features features = {.mode = 1};

static void reset_session(struct bt_conn *c, uint8_t reason) {
    struct bt_conn_info info;
    if (bt_conn_get_info(c, &info) || info.role != BT_CONN_ROLE_PERIPHERAL)
        return;
    output_ble_changed();
    features = (struct features){.mode = 1};
}
BT_CONN_CB_DEFINE(tps43_link) = {.disconnected = reset_session};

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
        n = feature_read(&features, ref[0], data);
    } else if (ref[0] == 0x90) {
        data[0] = 5;
        data[1] = 100;
        n = 2;
    }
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
static void subscription(const struct bt_gatt_attr *attr, uint16_t value) {
    if (!value)
        output_ble_changed();
}
#define INPUT(id)                                                                                  \
    BT_GATT_CHARACTERISTIC(BT_UUID_HIDS_REPORT, BT_GATT_CHRC_READ | BT_GATT_CHRC_NOTIFY, ENC_R,    \
                           read_report, NULL, REF(id, 1)),                                         \
        BT_GATT_CCC(subscription, ENC_R | ENC_W), REFERENCE(id, 1)
#define WRITABLE(id, type, extra)                                                                  \
    BT_GATT_CHARACTERISTIC(BT_UUID_HIDS_REPORT, BT_GATT_CHRC_READ | BT_GATT_CHRC_WRITE | extra,    \
                           ENC_R | ENC_W, read_report, write_report, REF(id, type)),               \
        REFERENCE(id, type)
#define FEATURE(id) WRITABLE(id, 3, 0)

// Zephyr sorts static services by symbol name. HEADER occupies attributes 0..6.
BT_GATT_SERVICE_DEFINE(apple01_management, HEADER(management_map), INPUT(0x90));
BT_GATT_SERVICE_DEFINE(apple02_touch, HEADER(touch_map), INPUT(2), FEATURE(0), FEATURE(1),
                       FEATURE(2), FEATURE(0xdb), FEATURE(0xd1), FEATURE(0xd3), FEATURE(0xd0),
                       FEATURE(0xa1), FEATURE(0xd9), FEATURE(0x7f), FEATURE(0xc8), FEATURE(0xf1));
BT_GATT_SERVICE_DEFINE(apple03_actuator, HEADER(actuator_map), FEATURE(0x22), FEATURE(0x23),
                       WRITABLE(0x53, 2, BT_GATT_CHRC_WRITE_WITHOUT_RESP));
#define TOUCH (&attr_apple02_touch[8])

const struct bt_gatt_attr *touch_attribute(void) { return TOUCH; }
