"""Host-side USB simulation against linked ARM handlers. Never opens a device."""

import hashlib
import struct

from arm import (
    UC_ARM_REG_LR,
    UC_ARM_REG_PC,
    UC_ARM_REG_R0,
    UC_ARM_REG_R1,
    UC_ARM_REG_R2,
    UC_ARM_REG_SP,
    hook,
    m,
    symbols,
)
from unicorn.arm_const import UC_ARM_REG_R3

from image_config import CDC, LEFT, RECOVERY, STUDIO, USB

keyboard = 4 if RECOVERY else 2
setup = 0x20037000
data = setup + 32


def call(name, *args):
    for reg, val in zip(
        (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3), args
    ):
        m.reg_write(reg, val)
    m.reg_write(UC_ARM_REG_SP, 0x20040000)
    m.reg_write(UC_ARM_REG_LR, 0x20001)
    m.emu_start(symbols[name] | 1, 0x20000, count=200000)
    assert m.reg_read(UC_ARM_REG_PC) == 0x20000, name
    return m.reg_read(UC_ARM_REG_R0)


def request(index, value, size=128, payload=None, descriptor=False, reject=False):
    direction, code, handler = (0xA1, 1, "class_handler")
    if descriptor:
        direction, code, handler = (0x81, 6, "custom_handler")
    if payload is not None:
        direction, code, size = 0x21, 9, len(payload)
    m.mem_write(
        setup,
        struct.pack(
            "<BBHHHII", direction, code, value, index, size, len(payload or b""), data
        ),
    )
    m.mem_write(data, payload or bytes(128))
    rc = call(handler, setup, setup + 8, setup + 12)
    assert bool(rc) == reject, (index, hex(value), rc)
    if reject or payload is not None:
        return
    n, ptr = struct.unpack("<II", m.mem_read(setup + 8, 8))
    assert n <= size
    return bytes(m.mem_read(ptr, n))


def bus(status, config=1):
    m.mem_write(data, bytes([config]))
    call("pad_status", symbols["pad_touch"], status, data)


def enumerate_usb():
    if not USB:
        assert LEFT and "usb_enable" not in symbols
        print("Left USB device stack absent")
        return
    if not LEFT:
        hook(
            "z_impl_device_get_binding", lambda *_: symbols["__device_usb_hid_device_0"]
        )
        assert not call("zmk_usb_hid_init")
    hook(
        "z_impl_hwinfo_get_device_id",
        lambda p, *_: m.mem_write(p, bytes(range(8))) or 8,
    )
    start = call("usb_get_device_descriptor")
    assert start == symbols["__usb_descriptor_start"]
    assert not call("usb_set_config", start)
    raw = bytes(m.mem_read(start, symbols["__usb_descriptor_end"] - start))
    assert raw[7:12] == bytes.fromhex("40 09 12 07 00" if LEFT else "40 ac 05 65 02")
    n, count = struct.unpack_from("<HB", raw, 20)
    hid_count = 0 if LEFT else 3
    assert (n, count) == (
        9 + 25 * hid_count + 66 * len(CDC),
        hid_count + 2 * len(CDC),
    ), (n, count)
    desc = raw[18 : 18 + n]
    interfaces, endpoints, iads, unions, calls, hids = [], [], [], [], [], []
    while desc:
        size, kind = desc[:2]
        assert 2 <= size <= len(desc)
        if kind == 4:
            index = desc[2]
            interfaces.append((index, desc[5]))
        elif kind == 5:
            endpoints.append((index, *struct.unpack_from("<BBHB", desc, 2)))
        elif kind == 11:
            iads.append(tuple(desc[2:4]))
        elif kind == 0x24 and desc[2] == 6:
            unions.append(tuple(desc[3:5]))
        elif kind == 0x24 and desc[2] == 1:
            calls.append(desc[4])
        elif kind == 0x21:
            assert request(index, 0x2100, descriptor=True) == desc[:size]
            hids.append((index, int.from_bytes(desc[7:9], "little")))
        desc = desc[size:]
    classes, expected_eps, controls = [], [], []

    def cdc():
        i = len(classes)
        classes.extend([2, 10])
        controls.append(i)
        expected_eps.extend(
            [
                (i, 129 + i, 3, 16, 10),
                (i + 1, 130 + i, 2, 64, 0),
                (i + 1, len(controls), 2, 64, 0),
            ]
        )

    if not LEFT:
        classes.extend([3, 3])
        expected_eps.extend([(0, 129, 3, 8, 10), (1, 130, 3, 64, 1)])
    if RECOVERY:
        cdc()
    if not LEFT:
        classes.append(3)
        expected_eps.append((keyboard, 129 + keyboard, 3, 16, 1))
    if STUDIO:
        cdc()
    assert interfaces == list(enumerate(classes)), interfaces
    assert iads == [(i, 2) for i in controls]
    assert unions == [(i, i + 1) for i in controls] and calls == [
        i + 1 for i in controls
    ]
    assert endpoints == expected_eps, endpoints

    # Check the endpoint callback tables updated by Zephyr, too. On Cortex-M
    # usb_ep_cfg_data is an 8-byte struct with ep_addr after the callback.
    def allocated(name, idx=0):
        return m.mem_read(symbols[name] + idx * 8 + 4, 1)[0]

    for i, control in enumerate(controls):
        actual = [allocated(f"cdc_acm_ep_data_{i}", j) for j in range(3)]
        assert actual == [129 + control, i + 1, 130 + control], actual
    if not LEFT:
        assert allocated("management_ep") == 0x81 and allocated("touch_ep") == 0x82
        assert allocated("hid_ep_data_0") == 129 + keyboard
    assert hids == ([] if LEFT else [(0, 31), (1, 110), (keyboard, 77)]), hids
    print(
        f"Linked USB fixup: {count} interfaces, {count} IN + {len(controls)} OUT, CDC {dict(zip(CDC, controls))}"
    )
    if LEFT:
        return
    for (index, n), digest in zip(
        hids,
        [
            "3027e5f58feea3aabca51f0da29ebfac7dfa915a4d328dda9065939ae882e724",
            "6204bc73c605b918d0f443820a185a791fec3c49541e4c8dfe5237582ac1c98b",
            "275909170cec72219ffba411e19954460544facbb636734ba2f6144f43d1e5eb",
        ],
    ):
        report = request(index, 0x2200, descriptor=True)
        assert len(report) == n and hashlib.sha256(report).hexdigest() == digest
    print("Management/touch/keyboard report descriptors passed")


if __name__ == "__main__":
    hook("k_work_submit", lambda *_: 0)
    enumerate_usb()
    if LEFT:
        raise SystemExit(0)
    request(1, 0x302, reject=True)
    bus(3)
    assert request(0, 0x190) == bytes([0x90, 5, 100])
    request(0, 0x291, payload=bytes(8), reject=True)
    request(0, 0x302, reject=True)
    request(1, 0x301, reject=True)
    request(1, 0x3DB, 71, reject=True)
    request(1, 0x3F1, reject=True)
    request(1, 0x301, payload=b"\x02\xdb", reject=True)
    request(1, 0x301, payload=b"\x01\xdb\0\0\0")
    assert not call("apple_usb_ready")
    assert request(1, 0x301, 5) == bytes([1, 0xDB, 0, 71, 0])
    token = call("apple_usb_ready")
    assert token
    record = request(1, 0x3DB, 72)
    assert record == bytes.fromhex(
        "db 01 02 00 d1 81 0d 00 d3 01 16 1e 03 95 00 14 1e 62 05 00 00 "
        "10 00 d0 02 01 00 14 01 00 1e 00 02 14 02 01 0e 02 00 07 00 a1 "
        "00 00 05 00 fe 01 11 00 d9 98 3a 00 00 28 23 00 00 44 e3 52 ff bd 1e e4 26 7f 00 00 00 00"
    )
    assert request(1, 0x300) == b"\x00\x01"
    assert request(1, 0x3C8) == b"\xc8\x08"
    request(1, 0x302, payload=b"\x02\x55")
    assert request(1, 0x302) == b"\x02\x55"
    bus(5)
    assert not call("apple_usb_ready")
    bus(6)
    assert call("apple_usb_ready") == token
    bus(3, 0)
    assert not call("apple_usb_ready")
    bus(3)
    assert not call("apple_usb_ready")
    request(1, 0x301, reject=True)
    assert request(1, 0x302) == b"\x02\x01"
    assert call("apple_usb_ready") != token
    print(
        "USB feature handshake, isolated queries, mode, 72-byte record, rejected writes and host sessions passed"
    )

    # Real USB sender with simulated semaphore and HID IN endpoint. A release
    # missed during suspend must reach the old host even if BLE is now selected.
    writes = []
    hook("z_impl_k_sem_take", lambda *_: 0)
    hook("z_impl_k_sem_give", lambda *_: 0)
    hook("usb_wakeup_request", lambda *_: 0)
    hook("k_work_reschedule", lambda *_: 0)
    hook(
        "hid_int_ep_write", lambda dev, ptr, n: writes.append(bytes(m.mem_read(ptr, n)))
    )
    call("usb_status_cb", 3, 0)
    m.mem_write(symbols["current_instance"], b"\1")
    call("zmk_hid_press", 0x70004)
    assert not call("zmk_usb_hid_send_keyboard_report")
    assert writes == [bytes([49, 0, 0, 4]) + bytes(5)]
    assert request(keyboard, 0x131) == writes[0]
    call("usb_status_cb", 5, 0)
    call("zmk_hid_release", 0x70004)
    call("zmk_usb_hid_send_keyboard_report")
    call("zmk_usb_hid_send_consumer_report")
    assert len(writes) == 1
    m.mem_write(symbols["current_instance"], b"\2")
    call("zmk_hid_press", 0x7000D)
    call("usb_status_cb", 6, 0)
    request(keyboard, 0x131, reject=True)
    call("retry_keyboard", 0)
    call("retry_keyboard", 0)
    assert writes[1:] == [b"\x31" + bytes(8), b"\x32" + bytes(12)]
    print(
        "USB key and consumer releases after suspend, no BLE key disclosure over GET_REPORT passed"
    )
