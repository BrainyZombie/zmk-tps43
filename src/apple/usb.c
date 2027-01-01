// SPDX-License-Identifier: GPL-3.0-only
// USB wire format adapted from the Corne Rust experiment and
// ELAN-Magic-Trackpad. See README.md for attribution. The BLE feature payloads
// omit the report ID.
#include "usb.h"
#include "control.h"
#include "features.h"
#include "management.h"
#include <string.h>
#include <zephyr/kernel.h>
#include <zephyr/usb/class/usb_hid.h>
#include <zephyr/usb/usb_device.h>

static const uint8_t usb_touch_map[] = {
    0x05, 0x01, 0x09, 0x02, 0xa1, 0x01, 0x09, 0x01, 0xa1, 0x00, 0x05, 0x09, 0x19, 0x01, 0x29, 0x03,
    0x15, 0x00, 0x25, 0x01, 0x85, 0x02, 0x95, 0x03, 0x75, 0x01, 0x81, 0x02, 0x95, 0x01, 0x75, 0x05,
    0x81, 0x01, 0x05, 0x01, 0x09, 0x30, 0x09, 0x31, 0x15, 0x81, 0x25, 0x7f, 0x75, 0x08, 0x95, 0x02,
    0x81, 0x06, 0x95, 0x04, 0x75, 0x08, 0x81, 0x01, 0xc0, 0xc0, 0x05, 0x0d, 0x09, 0x05, 0xa1, 0x01,
    0x06, 0x00, 0xff, 0x09, 0x0c, 0x15, 0x00, 0x26, 0xff, 0x00, 0x75, 0x08, 0x95, 0x10, 0x85, 0x3f,
    0x81, 0x22, 0xc0, 0x06, 0x00, 0xff, 0x09, 0x0c, 0xa1, 0x01, 0x06, 0x00, 0xff, 0x09, 0x0c, 0x15,
    0x00, 0x26, 0xff, 0x00, 0x85, 0x44, 0x75, 0x08, 0x96, 0x6b, 0x05, 0x81, 0x00, 0xc0,
};

enum { MANAGEMENT, TOUCH, INPUT = 0x100, FEATURE = 0x300 };
BUILD_ASSERT(sizeof(usb_touch_map) == 110 && TOUCH_BYTES + 1 <= USB_MAX_FS_INT_MPS);
BUILD_ASSERT(MAX_FEATURE + 1 <= CONFIG_USB_REQUEST_BUFFER_SIZE);

// AppleUSBTopCaseHIDDriver matches these exact interface numbers. The pinned
// linker sorts .0 (device/config), .0.1 (these two), .1.* (CDC, HID, CDC).
// Each function must start with interface number zero for Zephyr's fixup.
struct pad_interface {
    struct usb_if_descriptor iface;
    uint8_t hid[9];
    struct usb_ep_descriptor ep;
} __packed;
#define PAD_HID(map, mps, poll)                                                                    \
    {                                                                                              \
        .iface = {.bLength = 9,                                                                    \
                  .bDescriptorType = USB_DESC_INTERFACE,                                           \
                  .bNumEndpoints = 1,                                                              \
                  .bInterfaceClass = USB_BCC_HID},                                                 \
        .hid = {9, USB_DESC_HID, 0x11, 1, 0, 1, USB_DESC_HID_REPORT, sizeof(map), 0},              \
        .ep = {.bLength = 7,                                                                       \
               .bDescriptorType = USB_DESC_ENDPOINT,                                               \
               .bEndpointAddress = USB_EP_DIR_IN,                                                  \
               .bmAttributes = USB_DC_EP_INTERRUPT,                                                \
               .wMaxPacketSize = mps,                                                              \
               .bInterval = poll}                                                                  \
    }
static __in_section(usb, descriptor_primary.0, 1) __used
    __aligned(1) struct pad_interface pad_if[] = {
        [MANAGEMENT] = PAD_HID(management_map, 8, 10),
        [TOUCH] = PAD_HID(usb_touch_map, 64, 1),
};

static void assign_interface(struct usb_desc_header *head, uint8_t index) {
    ((struct usb_if_descriptor *)head)->bInterfaceNumber = index;
}

static int pad_descriptor(struct usb_setup_packet *s, int32_t *len, uint8_t **data) {
    if (s->bmRequestType != 0x81 || s->bRequest != USB_SREQ_GET_DESCRIPTOR ||
        s->wIndex >= ARRAY_SIZE(pad_if))
        return -EINVAL;
    if (s->wValue == (USB_DESC_HID << 8)) {
        *data = pad_if[s->wIndex].hid;
        *len = sizeof(pad_if[0].hid);
    } else if (s->wValue == (USB_DESC_HID_REPORT << 8)) {
        *data = (uint8_t *)(s->wIndex == TOUCH ? usb_touch_map : management_map);
        *len = s->wIndex == TOUCH ? sizeof(usb_touch_map) : sizeof(management_map);
    } else
        return -EINVAL;
    *len = MIN(*len, s->wLength);
    return 0;
}

// Control transfers and bus notifications are serialized on the nrfx queue.
// Keep this feature state independent of the encrypted GATT session.
static struct features usb_features;
static atomic_t session, awake, handshake, busy;
unsigned apple_usb_session(void) { return atomic_get(&session); }
unsigned apple_usb_ready(void) {
    return atomic_get(&awake) && atomic_get(&handshake) ? apple_usb_session() : 0;
}

static int pad_request(struct usb_setup_packet *s, int32_t *len, uint8_t **data) {
    if (s->wIndex >= ARRAY_SIZE(pad_if) || !atomic_get(&awake))
        return -ENOTSUP;
    uint8_t id = s->wValue;
    if (s->bmRequestType == 0x21) {
        if (s->bRequest == USB_HID_SET_IDLE && !s->wLength)
            return 0;
        // Never accept management writes, including pairing and firmware data.
        if (s->wIndex != TOUCH || s->bRequest != USB_HID_SET_REPORT ||
            s->wValue != (FEATURE | id) || *len != s->wLength || *len < 2 || (*data)[0] != id)
            return -ENOTSUP;
        feature_write(&usb_features, id, (*data)[1]);
        return 0;
    }
    if (s->bmRequestType != 0xa1 || s->bRequest != USB_HID_GET_REPORT)
        return -ENOTSUP;
    // Zephyr supplies the EP0 request buffer. It also handles packet splitting.
    uint8_t *out = *data;
    if (s->wIndex == MANAGEMENT && s->wValue == (INPUT | 0x90) && s->wLength >= 3) {
        memcpy(out, (uint8_t[]){0x90, 5, 100}, 3);
        *len = 3;
        return 0;
    }
    if (s->wIndex != TOUCH || s->wValue != (FEATURE | id))
        return -ENOTSUP;
    size_t n = feature_read(&usb_features, id, out + 1);
    if (!n || s->wLength < n + 1)
        return -ENOTSUP;
    out[0] = id;
    *len = n + 1;
    if (!atomic_set(&handshake, 1))
        output_wake();
    return 0;
}

static void pad_status(struct usb_cfg_data *cfg, enum usb_dc_status_code status,
                       const uint8_t *param) {
    switch (status) {
    case USB_DC_DISCONNECTED:
    case USB_DC_RESET:
    case USB_DC_ERROR:
    case USB_DC_CONFIGURED:
        atomic_clear(&awake);
        atomic_clear(&handshake);
        atomic_inc(&session);
        usb_features = (struct features){.mode = 1};
        if (status == USB_DC_RESET || status == USB_DC_DISCONNECTED ||
            (status == USB_DC_CONFIGURED && param && *param))
            atomic_clear(&busy); // Zephyr has disabled the endpoints.
        if (status == USB_DC_CONFIGURED && param && *param)
            atomic_set(&awake, 1);
        break;
    case USB_DC_SUSPEND:
        atomic_clear(&awake);
        break;
    case USB_DC_RESUME:
        atomic_set(&awake, 1);
        break;
    default:
        return;
    }
    output_usb_changed();
}

static void pad_complete(uint8_t ep, enum usb_dc_ep_cb_status_code status) {
    if (status == USB_DC_EP_DATA_IN && atomic_clear(&busy))
        output_wake();
}
static struct usb_ep_cfg_data management_ep = {.ep_addr = USB_EP_DIR_IN};
static struct usb_ep_cfg_data touch_ep = {.ep_addr = USB_EP_DIR_IN, .ep_cb = pad_complete};
USBD_DEFINE_CFG_DATA(pad_management) = {
    .interface_descriptor = &pad_if[MANAGEMENT].iface,
    .interface_config = assign_interface,
    .interface = {.class_handler = pad_request, .custom_handler = pad_descriptor},
    .num_endpoints = 1,
    .endpoint = &management_ep,
};
USBD_DEFINE_CFG_DATA(pad_touch) = {
    .interface_descriptor = &pad_if[TOUCH].iface,
    .interface_config = assign_interface,
    .cb_usb_status = pad_status,
    .interface = {.class_handler = pad_request, .custom_handler = pad_descriptor},
    .num_endpoints = 1,
    .endpoint = &touch_ep,
};

int apple_usb_send(unsigned token, const struct report *r) {
    // nrfx can retain this pointer until IN completion. Never give it a stack
    // buffer or reuse the packet on disarm, suspend or an endpoint change.
    static uint8_t packet[1 + TOUCH_BYTES] __aligned(4);
    if (!token || token != apple_usb_ready() || r->len > TOUCH_BYTES)
        return -ENODEV;
    if (!atomic_cas(&busy, 0, 1))
        return -EAGAIN;
    packet[0] = 2;
    memcpy(packet + 1, r->data, r->len);
    uint32_t n = 0;
    int rc =
        token == apple_usb_ready() ? usb_write(touch_ep.ep_addr, packet, r->len + 1, &n) : -ENODEV;
    if (rc)
        atomic_clear(&busy);
    return rc ? rc : n == r->len + 1 ? 0 : -EIO;
}
