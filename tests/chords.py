"""Drive the linked right keymap offline. No USB, radio, events or input on the Mac."""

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


def call(name, a=0, b=0, c=0):
    sp = 0x2003FFE0
    m.mem_write(sp, struct.pack("<Q", 1000))
    for reg, v in [
        (UC_ARM_REG_SP, sp),
        (UC_ARM_REG_LR, 0x20001),
        (UC_ARM_REG_R0, a),
        (UC_ARM_REG_R1, b),
        (UC_ARM_REG_R2, c),
    ]:
        m.reg_write(reg, v)
    m.emu_start(symbols[name] | 1, 0x20000, count=200000)
    assert m.reg_read(UC_ARM_REG_PC) == 0x20000
    return m.reg_read(UC_ARM_REG_R0)


def posmap(ptr, *_):
    m.mem_write(ptr, struct.pack("<I", 0x20038000))
    return 42


m.mem_write(0x20038000, struct.pack("<42I", *range(42)))
hook("zmk_physical_layouts_get_selected_to_stock_position_map", posmap)
hook("z_impl_device_is_ready", lambda *_: 1)
hook("z_impl_k_sched_current_thread_query", lambda *_: 0x20037000)
hook("sys_clock_elapsed", lambda *_: 0)
hook("k_work_submit", lambda *_: 0)
assert call("keymap_init") == 0
reports = []
hook(
    "zmk_hog_send_keyboard_report",
    lambda p, *_: reports.append(bytes(m.mem_read(p, 8))),
)
hook(
    "zmk_hog_send_consumer_report",
    lambda p, *_: reports.append(bytes(m.mem_read(p, 12))),
)


def usb(p, n, _):
    report = bytes(m.mem_read(p, n))
    assert (report[0], n) in [(49, 9), (50, 13)]
    reports.append(report[1:])


hook("zmk_usb_hid_send_report", usb)


def test_chords():
    for route in (1, 2):
        m.mem_write(symbols["current_instance"], bytes([route]))
        # Position, chord partner, expected (modifier, HID usage) snapshots.
        for x, y, expected in [
            (24, 19, [(2, 0), (2, 13), (2, 0), (0, 0)]),
            (37, 12, [(1, 0), (0, 0)]),  # Lower+Ctrl cannot clear the Mac bond
            (37, 6, [(0, 35), (0, 0)]),
            (40, 1, [(2, 30), (0, 0)]),
        ]:
            reports.clear()
            for position, down in [(x, 1), (y, 1), (y, 0), (x, 0)]:
                source = (
                    0
                    if (position < 36 and position % 12 < 6) or 36 <= position < 39
                    else 255
                )
                rc = call("zmk_keymap_position_state_changed", source, position, down)
                assert rc == 0, (rc, position)
            assert reports == [
                bytes([mod, 0, usage]) + bytes(5) for mod, usage in expected
            ], reports

        # The upstream keymap has no media binding. Exercise HID through endpoint dispatch.
        reports.clear()
        for action in ("zmk_hid_press", "zmk_hid_release"):
            call(action, 0xC00E9)
            assert call("zmk_endpoint_send_report", 12) == 0
        assert reports == [bytes([0xE9]) + bytes(11), bytes(12)], reports
    print(
        "Linked BLE and USB simulated Shift+J, Lower+Y, Raise+Q and consumer volume-up with releases"
    )


if __name__ == "__main__":
    test_chords()
