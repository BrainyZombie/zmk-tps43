import json
import unittest
from pathlib import Path

ROOT = Path("results/adaptive/4b3")


class TestBench(unittest.TestCase):
    def test_cycle_following(self):
        for index, lp2 in enumerate((160, 160, 150, 250)):
            d = json.loads((ROOT / f"idle/poll-{index}.json").read_text())
            totals = d["totals"]
            self.assertEqual(d["poll"]["lp2"], lp2)
            self.assertEqual(d["mode_rawCycle_counts"], {f"4/{lp2}": totals["samples"]})
            self.assertEqual(totals["valid"], totals["samples"])
            self.assertEqual(totals["retry_failed"] + totals["usb_lost"], 0)
            if index:
                self.assertAlmostEqual(
                    d["distributions"]["mode_4_interval_ms"]["median"], lp2, delta=1
                )
            else:
                self.assertGreater(
                    d["distributions"]["mode_4_interval_ms"]["rate_hz"], 100
                )

    def test_synthetic_hint_on_hardware(self):
        d = json.loads((ROOT / "fallback.json").read_text())
        t = d["totals"]
        self.assertEqual((t["manual_test"], t["switches"], t["epochs"]), (1, 2, 1))
        self.assertEqual(t["matched"], t["ble"])
        self.assertGreater(d["adaptive_packets"]["Mac delay"], 0)
        self.assertEqual(d["last_link"]["reason"], "All")
        self.assertEqual(t["ble_lost"] + t["usb_lost"], 0)
