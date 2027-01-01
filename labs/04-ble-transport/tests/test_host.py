import plistlib
import struct
import unittest
import zlib
from types import SimpleNamespace
from unittest.mock import patch

from capture import find
from monitor import Timing, elapsed
from settings import DEFAULT_PROFILE, Profile
from wire import MAGIC, SIZE, checked, decode, extract


def frame(seq, serial=0, replaced=0, epoch=1):
    data = bytearray(SIZE)
    struct.pack_into(
        "<4sIIQ4B",
        data,
        0,
        MAGIC,
        54,
        seq,
        seq * 10000,
        10,
        64 if serial == 1 else 0,
        0,
        1,
    )
    struct.pack_into(
        "<15IHH",
        data,
        84,
        seq,
        0,
        0,
        0,
        0,
        0,
        epoch,
        serial,
        replaced,
        0,
        0,
        seq * 10000 + 300,
        seq * 10000 + 400,
        0,
        0,
        185,
        16,
    )
    struct.pack_into("<IIIHBB", data, 148, 8000, 0, 0, 160, 1, 0)
    struct.pack_into("<I", data, SIZE - 4, zlib.crc32(data[:-4]))
    return bytes(data)


class TestProtocol(unittest.TestCase):
    def test_integrity(self):
        data = frame(1)
        for i in range(SIZE):
            bad = bytearray(data)
            bad[i] ^= 1
            with self.assertRaises(ValueError):
                decode(bad, "usb", 0, 54)
        with self.assertRaises(ValueError):
            decode(data, "usb", 0, 55)
        with self.assertRaises(ValueError):
            checked(b"RESTART 11111111\n")
        buf = bytearray(b"xx" + data[:-5] + data[:2])
        self.assertEqual(list(extract(buf)), [])
        buf.extend(data[2:])
        self.assertEqual(list(extract(buf)), [None, data])
        self.assertEqual(Profile.from_values(DEFAULT_PROFILE.values()), DEFAULT_PROFILE)
        with self.assertRaises(ValueError):
            Profile.from_values(
                DEFAULT_PROFILE.values()[:6] + [1] + DEFAULT_PROFILE.idle()
            )

    def test_relative_clock_and_loss(self):
        t = Timing(DEFAULT_PROFILE.touch(), "compare", "latest")
        for seq, serial, replaced, epoch in [
            (1, 1, 0, 1),
            (4, 2, 2, 1),
            (6, 4, 2, 1),
            (10, 1, 2, 2),
        ]:
            usb = decode(frame(seq), "usb", seq * 10000000, 54)
            ble = decode(
                frame(seq, serial, replaced, epoch),
                "ble",
                seq * 10000000 + (-2000000 if seq == 1 else 5000000),
                54,
            )
            for r in (ble, usb) if seq == 1 else (usb, ble):
                t.add(r)
        self.assertEqual(t.totals["ble_lost"], 1)
        self.assertEqual(t.totals["usb_lost"], 6)
        self.assertEqual(t.totals["replaced"], 2)
        self.assertEqual(t.totals["sync"], 2)
        self.assertEqual(t.totals["unexplained_gap_events"], 0)
        view = t.snapshot(110000000)
        self.assertEqual(view["plot"], [-2, 5, 5, 5])
        self.assertEqual(view["rate"], 100)
        self.assertEqual(elapsed(500, 2**32 - 500), 1)
        self.assertFalse(t.snapshot(3000000000)["plot"])

    def test_identity_fail_closed(self):
        name = "/dev/cu.usbmodemtest"
        d = {
            "USB Product Name": "TPS43 BLE Lab",
            "idVendor": 0x1209,
            "idProduct": 5,
            "USB Serial Number": "0" * 16,
            "IORegistryEntryChildren": [
                {"bInterfaceClass": 2, "IOCalloutDevice": name},
                {"bInterfaceClass": 10},
            ],
        }
        port = SimpleNamespace(device=name, product="TPS43 BLE Lab", vid=0x1209, pid=5)
        for tree in [
            [],
            [d, d],
            [d],
            [dict(d, bInterfaceClass=3)],
            [dict(d, idProduct=4)],
        ]:
            with (
                patch(
                    "capture.subprocess.check_output", return_value=plistlib.dumps(tree)
                ),
                patch("capture.list_ports.comports", return_value=[port]),
                patch("capture.PIN") as pin,
            ):
                pin.exists.return_value = False
                with self.assertRaises(ValueError):
                    find()


class TestPressure(unittest.TestCase):
    def test_feedback(self):
        t = Timing(DEFAULT_PROFILE.touch(), "compare", "adaptive")
        for i, delay in enumerate([48, 5, 46, 6, 56], 1):
            t.add(decode(frame(i), "usb", i * 60_000_000, 54))
            t.add(decode(frame(i, i), "ble", i * 60_000_000 + delay * 1_000_000, 54))
            self.assertEqual(t.pressure, i == 5)
        self.assertEqual(t.totals["host_pressure"], 1)
        t = Timing(DEFAULT_PROFILE.touch(), "ble", "adaptive")
        for i in range(1, 20):
            t.add(decode(frame(i, i), "ble", i * 10_000_000, 54))
        self.assertFalse(t.pressure)
        for i in range(20, 23):
            t.add(decode(frame(i, i), "ble", 190_000_000 + (i - 19) * 70_000_000, 54))
        self.assertTrue(t.pressure)
        self.assertEqual(t.totals["host_pressure"], 1)

    def test_no_false_alarm(self):
        t = Timing(DEFAULT_PROFILE.touch(), "compare", "adaptive")
        for i in range(1, 20):
            t.observe_delay(i * 300_000_000, 80)
        self.assertFalse(t.pressure)
        t = Timing(DEFAULT_PROFILE.touch(), "compare", "all")
        for i in range(1, 20):
            t.observe_delay(i * 30_000_000, 80)
        self.assertFalse(t.pressure)


class TestLifecycle(unittest.TestCase):
    def test_cancellation_is_not_a_contact_or_lift(self):
        from monitor import active
        from wire import LIFECYCLE_MAGIC

        data = bytearray(frame(2))
        data[:4] = LIFECYCLE_MAGIC
        data[22] = 5
        data[161] = 0x78
        struct.pack_into("<IHHHBB", data, 24, 10, 400, 300, 255, 2, 4)
        data[-4:] = struct.pack("<I", zlib.crc32(data[:-4]))
        packet = decode(data, "usb", 0, 54)
        self.assertEqual(packet["health"], 0x78)
        self.assertTrue(packet["cancelled"])
        self.assertFalse(active(packet))
        t = Timing(DEFAULT_PROFILE.touch(), "usb", "all")
        t.add(packet)
        self.assertEqual(t.totals["usb_cancel"], 1)
        self.assertEqual(t.totals["usb_lift"], 0)
        self.assertEqual(t.totals["pad_ati_error"], 1)
        self.assertEqual(list(extract(bytearray(frame(1) + data))), [frame(1), data])
        for error, phase in [(0, 4), (5, 1), (1, 4)]:
            data[22] = error
            data[35] = phase
            data[-4:] = struct.pack("<I", zlib.crc32(data[:-4]))
            with self.assertRaises(ValueError):
                decode(data, "usb", 0, 54)
