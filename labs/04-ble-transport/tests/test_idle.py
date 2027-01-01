import json
import tempfile
import unittest
import zlib
from dataclasses import replace
from pathlib import Path

from live import selection
from settings import DEFAULT_PROFILE, Profile, favorite
from stream import start


class ProfileTests(unittest.TestCase):
    def test_timing_encoding(self):
        profile = Profile(390, 6, 8, 9, 13, 9, 15, 1, 50, 150, 250, 60, 240)
        self.assertEqual(profile.idle_bytes(), bytes([50, 150, 250, 60, 12]))
        self.assertEqual(selection([2, 3] + profile.values()), (profile, 2, 3))
        for n, x in enumerate([2, 9, 81, 255, 0, 21]):
            values = profile.idle()
            values[n] = x
            self.assertIsNone(selection([2, 3] + profile.touch() + values))

    def test_preference_migration(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "pref"
            self.assertIsNone(favorite(path))
            path.write_text(json.dumps(DEFAULT_PROFILE.touch()))
            self.assertEqual(favorite(path), DEFAULT_PROFILE)
            profile = replace(DEFAULT_PROFILE, idle_seconds=35, lp1_seconds=180)
            path.write_text(json.dumps(profile.values()))
            self.assertEqual(favorite(path), profile)
            profile.save(path)
            self.assertEqual(json.loads(path.read_text())["lp1_seconds"], 180)
            self.assertEqual(favorite(path), profile)
            path.write_text(json.dumps(profile.values()[:-1] + [37]))
            self.assertIsNone(favorite(path))

    def test_thresholds(self):
        profile = replace(DEFAULT_PROFILE, touch_set=13, touch_clear=11)
        self.assertEqual(profile.touch_bytes()[3:5], bytes([13, 11]))
        for bad in (0, 13, 14, True):
            with self.assertRaises(ValueError):
                replace(profile, touch_clear=bad)

    def test_readback(self):
        class Port:
            lab_version = "TPS43/4B4"

            def write(self, b):
                self.cmd, binary = b[5:].split(b" ")
                self.raw = bytes.fromhex(binary.decode())
                self.run = int.from_bytes(self.raw[:4], "little")
                return len(b)

            def read_until(self, *_):
                msg = f"READY {self.run:08x} {self.echo}".encode()
                return msg + b" %08x\n" % zlib.crc32(msg)

        p = Port()
        p.echo = "0608090d0b0f 1 1941d22309"
        custom = Profile(390, 6, 8, 9, 13, 11, 15, 1, 25, 65, 210, 35, 180)
        run, token = start(p, custom, 0, 0)
        self.assertEqual((run, p.cmd, len(p.raw)), (p.run, b"start", 35))
        self.assertEqual(p.raw[6:19], custom.encode())
        self.assertEqual(p.raw[19:], token)
        p.echo = "0608090d0b0f 1 1941d22308"
        with self.assertRaises(ValueError):
            start(p, custom, 0, 0)
        p.lab_version = "TPS43/4B5"
        cfg = DEFAULT_PROFILE
        p.echo = f"{cfg.touch_bytes().hex()} {cfg.follow} {cfg.idle_bytes().hex()} {cfg.speed}"
        run, token = start(p, cfg, 0, 0)
        self.assertEqual((p.cmd, len(p.raw), p.raw[6:]), (b"preset", 22, token))
        p.echo = p.echo[:-1] + "7"
        with self.assertRaises(ValueError):
            start(p, cfg, 0, 0)
