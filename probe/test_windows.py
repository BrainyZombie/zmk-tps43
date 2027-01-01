"""Matched-window analysis on synthetic callback data only."""

import unittest

from windows import summarize


class Windows(unittest.TestCase):
    def setUp(self):
        # Two callbacks per 16 ms group, including 21-bit timestamp wrap.
        self.lines = [
            f"{0.5 + (i // 2) * 0.016 + (i % 2) * 0.0001:.6f} TPS43 {i} "
            f"{((i * 8 - 4000) % (1 << 21)) / 1000:.3f} 1 0 1/4"
            for i in range(1000)
        ]

    def test_groups(self):
        result = summarize(self.lines, 0, 1)
        for item in (
            "seq_gaps=0",
            "device_hz=125.00",
            "groups_hz=62.50",
            "p99_ms=15.900",
        ):
            self.assertIn(item, result)

    def test_identity(self):
        self.lines[400] = self.lines[400].replace("1/4", "2/4")
        with self.assertRaises(ValueError):
            summarize(self.lines, 0, 1)

    def test_gap(self):
        del self.lines[400:406]
        result = summarize(self.lines, 0, 1)
        self.assertIn("seq_gaps=1", result)
        self.assertIn("gt40ms=1", result)


if __name__ == "__main__":
    unittest.main()
