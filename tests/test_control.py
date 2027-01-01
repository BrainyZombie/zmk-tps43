"""Exercise the CDC client without opening a serial port or reading a board pin."""

import unittest
import zlib
from unittest.mock import patch

import control
from image_config import BASELINE, LEFT, VERSION


def reply(body):
    data = body.encode("ascii")
    return data + b" %08x\n" % zlib.crc32(data)


class PortSelection(unittest.TestCase):
    def test_port_order_and_missing_studio(self):
        def interface(index, port):
            return {
                "bInterfaceClass": 10,
                "bInterfaceNumber": index,
                "IORegistryEntryChildren": [{"IOCalloutDevice": port}],
            }

        recovery = interface(1, "z")
        studio = interface(4, "a")

        def choose(*nodes, baseline=False):
            return control.recovery_port(
                list(control.walk({"IORegistryEntryChildren": nodes})),
                baseline=baseline,
            )

        self.assertEqual(choose(recovery, baseline=True), "z")
        self.assertEqual(choose(recovery), "z")
        with self.assertRaises(ValueError):
            choose(recovery, studio, baseline=True)
        if LEFT:
            with self.assertRaises(ValueError):
                choose(recovery, studio)
        else:
            self.assertEqual(choose(studio, recovery), "z")
            for bad in [
                (studio,),
                (recovery, interface(1, "q")),
                (recovery, interface(4, "z")),
            ]:
                with self.assertRaises(ValueError):
                    choose(*bad)


class Client(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(control.time, "sleep"))
        self.identify = self.enterContext(
            patch.object(control, "identify", return_value=("port", 1))
        )
        serial = self.enterContext(patch.object(control.serial, "Serial"))
        self.port = serial.return_value.__enter__.return_value
        self.port.write.side_effect = len

    def test_role_and_version(self):
        for baseline, expected in [(True, BASELINE), (False, VERSION)]:
            self.port.read_until.return_value = reply(expected)
            with control.opened(baseline=baseline) as (_, location):
                self.assertEqual(location, 1)
            self.port.write.assert_called_with(b"e5 version\n")
            other = expected.replace("6BL" if LEFT else "6BR", "6BR" if LEFT else "6BL")
            for wrong in [other, VERSION if baseline else BASELINE]:
                self.port.read_until.return_value = reply(wrong)
                with self.assertRaisesRegex(ValueError, "Unexpected firmware"):
                    control.request("restart", baseline=baseline)
                self.port.write.assert_called_with(b"e5 version\n")

    def test_reject_corruption_or_changed_port(self):
        self.port.read_until.return_value = reply(VERSION)[:-2] + b"x\n"
        with self.assertRaisesRegex(ValueError, "checksum"):
            control.request("bootloader")
        self.port.read_until.return_value = reply(VERSION)
        self.identify.side_effect = [("port", 1), ("port", 2)]
        with self.assertRaisesRegex(ValueError, "USB identity changed"):
            control.request("bootloader")
        self.port.write.assert_called_with(b"e5 version\n")

    def test_wrong_ack(self):
        for command, wrong in [("bootloader", "RESTART"), ("restart", "UF2")]:
            self.port.read_until.side_effect = [reply(VERSION), reply(wrong)]
            with self.assertRaisesRegex(ValueError, "acknowledgement"):
                control.request(command)


if __name__ == "__main__":
    unittest.main()
