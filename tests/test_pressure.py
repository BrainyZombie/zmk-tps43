"""Use synthetic records and a fake port. Never opens hardware or emits input."""

import tempfile
import unittest
from pathlib import Path
from threading import Event
from unittest.mock import patch

import pressure as p


class Clicks(unittest.TestCase):
    def setUp(self):
        self.d = p.Preview(15)
        self.seq, self.us = 0, p.MASK - 125000
        self.feed(0)
        self.feed(2000, 15)

    def feed(self, strength, times=1, x=512, ident=1, flags=None):
        events = []
        for _ in range(times):
            s = p.Sample(
                self.seq,
                self.us,
                ident if strength else 0,
                x if strength else 0,
                0,
                strength,
                4 if strength else 0,
                int(bool(strength)) if flags is None else flags,
            )
            self.seq += 1
            self.us = (self.us + 8000) & p.MASK
            if event := self.d.step(s):
                events.append(event)
        return events

    def test_slow_landing_and_real_plateau(self):
        self.feed(0)
        for i in range(90):
            self.assertEqual(self.feed(700 + 25 * i), [])
        self.assertFalse(self.d.base)
        self.assertEqual(self.feed(2950, 25), [])
        self.assertTrue(self.d.base)
        self.assertEqual(self.feed(3550, 5), ["down"])
        self.assertEqual(self.feed(3000, 5), ["click"])
        self.assertEqual(p.prompt(55, True)[0], "free")
        self.assertEqual(p.prompt(60, True)[0], "done")

    def test_fast_movement_does_not_start_drag(self):
        for x in range(540, 890, 10):
            self.assertEqual(self.feed(2700, x=x), [])
        self.assertEqual(self.feed(2100, 32, x=880), [])
        self.assertEqual(self.feed(2600, 4, x=880), ["down"])
        self.assertEqual(self.feed(2450, 4, x=500), ["drag"])
        self.assertEqual(self.feed(2100, 4, x=440), ["up"])

    def test_double_without_lift(self):
        self.assertEqual(self.feed(2600, 2), [])
        self.assertEqual(self.feed(2000, 3), [])
        for event in ("click", "double"):
            self.assertEqual(self.feed(2600, 4), ["down"])
            self.assertEqual(self.feed(2000, 4), [event])
        self.assertFalse(self.d.down)

    def test_drag_hysteresis_and_release(self):
        self.assertEqual(self.feed(2600, 6), ["down"])
        self.assertEqual(self.feed(2200, 80, x=800), ["drag"])
        self.assertTrue(self.d.down)
        self.assertEqual(self.feed(2000, 5, x=800), ["up"])
        self.assertEqual(self.feed(2000, 4, x=800), [])
        self.assertEqual(self.feed(2600, 4, x=800), ["down"])
        self.assertEqual(self.feed(0), ["lift"])

    def test_block_until_clear(self):
        for flags in (2, 5 << 3, 128):
            self.assertEqual(self.feed(2600, 5), ["down"])
            self.assertEqual(self.feed(0, flags=flags), ["cancel"])
            self.assertFalse(self.d.down)
            self.assertEqual(self.feed(2000, 20) + self.feed(3200, 20), [])
            self.feed(0)
            self.feed(2000, 15)
        self.feed(2600, 5)
        self.seq += 1
        self.assertEqual(self.feed(2600), ["gap"])
        self.assertTrue(self.d.blocked)
        self.feed(0)
        self.feed(2000, 20)
        self.assertEqual(self.feed(2800, ident=3), ["cancel"])
        self.us += 50001
        self.assertEqual(self.feed(2800, ident=3), ["gap"])

    def test_decode(self):
        self.assertEqual(p.decode("P"), [])
        raw = p.RECORD.pack(3, 5000, 9, 3, 5, 65535, 4, 1)
        self.assertEqual(p.decode("P" + raw.hex())[0].strength, 65535)
        for bad in ("EXPIRED", "P12", "P" + raw.hex() * 9, "P" + raw[:-1].hex() + "00"):
            with self.assertRaises(ValueError):
                p.decode(bad)


class Recording(unittest.TestCase):
    def test_capture_restore_and_replay(self):
        ready = "usb=1 feature=1 sync=1 armed=1 contacts=0 err=0 age=1"
        records = b"".join(
            p.RECORD.pack(i, us, 0, 0, 0, 0, 0, 0)
            for i, us in enumerate((0, 3000000, 50000000))
        )
        for batch in ("P" + records.hex(), "EXPIRED"):
            with (
                tempfile.TemporaryDirectory() as tmp,
                patch.object(p, "ROOT", Path(tmp)),
                patch.object(p, "opened") as port,
                patch.object(p, "exchange") as ex,
                patch.object(p, "VARIANT", "press1"),
            ):
                port.return_value.__enter__.return_value = (None, 1)
                ex.side_effect = [ready, "DISARM", "P", batch, "ARM requested", ready]
                if batch == "EXPIRED":
                    with self.assertRaisesRegex(ValueError, "EXPIRED"):
                        p.capture(Event(), lambda _: None, 15)
                else:
                    recorded = []
                    path = p.capture(Event(), recorded.append, 15)
                    self.assertEqual(len(recorded), 2)
                    self.assertEqual(
                        list(p.summarize(p.replay(path), 15)), ["ready", "move"]
                    )
                self.assertEqual(
                    [a.args[1] for a in ex.call_args_list],
                    [
                        "status",
                        "disarm",
                        "pressure-start",
                        "pressure",
                        "arm-usb",
                        "status",
                    ],
                )
