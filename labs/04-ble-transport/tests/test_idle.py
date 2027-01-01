import json
import tempfile
import unittest
import zlib
from pathlib import Path
from unittest.mock import patch

import live
from live import (
    DEFAULT,
    IDLE_DEFAULT,
    favorite,
    idle_bytes,
    selection,
    start,
    valid_idle,
)


class IdleTests(unittest.TestCase):
    def test_timing_encoding(self):
        self.assertEqual(idle_bytes(IDLE_DEFAULT).hex(), "3250fa0a01")
        self.assertEqual(
            idle_bytes([1, 25, 65, 210, 35, 180]), bytes([25, 65, 210, 35, 9])
        )
        self.assertTrue(selection([2, 3] + DEFAULT + IDLE_DEFAULT))
        for n, x in enumerate([2, 9, 81, 255, 0, 21]):
            values = IDLE_DEFAULT.copy()
            values[n] = x
            self.assertFalse(valid_idle(values))
            self.assertFalse(selection([2, 3] + DEFAULT + values))

    def test_preference_migration(self):
        with (
            tempfile.TemporaryDirectory() as d,
            patch.object(live, "SAVE", Path(d) / "pref"),
        ):
            self.assertIsNone(favorite())
            live.SAVE.write_text(json.dumps(DEFAULT))
            self.assertEqual(favorite(), DEFAULT + IDLE_DEFAULT)
            profile = DEFAULT + [1, 25, 65, 210, 35, 180]
            live.SAVE.write_text(json.dumps(profile))
            self.assertEqual(favorite(), profile)
            live.SAVE.write_text(json.dumps(profile[:-1] + [37]))
            self.assertIsNone(favorite())

    def test_readback(self):
        class Port:
            def write(self, b):
                assert b.startswith(b"lab4 start ") and len(b) < 96
                raw = bytes.fromhex(b[11:].decode())
                assert len(raw) == 35 and raw[14:19] == bytes([25, 65, 210, 35, 9])
                self.run = int.from_bytes(raw[:4], "little")
                return len(b)

            def read_until(self, *_):
                msg = f"READY {self.run:08x} 0608090d090f 1 {self.echo}".encode()
                return msg + b" %08x\n" % zlib.crc32(msg)

        port = Port()
        port.echo = "1941d22309"
        self.assertEqual(
            start(port, DEFAULT, 0, 0, [1, 25, 65, 210, 35, 180]), port.run
        )
        port.echo = "1941d22308"
        with self.assertRaises(ValueError):
            start(port, DEFAULT, 0, 0, [1, 25, 65, 210, 35, 180])
