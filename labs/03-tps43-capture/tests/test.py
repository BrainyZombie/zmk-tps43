import unittest
from pathlib import Path

from analyze import parse, summarize
from verify import Z, blocks


class TestCapture(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.wire = Path("build/simulated.wire").read_bytes()
        cls.info, cls.frames, cls.stop = parse(cls.wire)
        cls.report = summarize(cls.info, cls.frames, cls.stop)

    def test_partial_lifts(self):
        self.assertEqual([e["slot"] for e in self.frames[88]["events"]], [0, 2, 4])
        self.assertEqual(
            [(e["id"], e["phase"]) for e in self.frames[89]["events"]],
            [(1, "lift"), (2, "hold"), (3, "move")],
        )
        self.assertEqual([e["id"] for e in self.frames[90]["events"]], [2, 3])
        self.assertEqual(self.report["partial_lifts"][0]["survivors"], [2, 3])
        self.assertTrue(self.report["partial_lifts"][0]["first_lifted"])
        self.assertEqual(len(self.frames[169]["events"]), 5)
        self.assertGreater(self.frames[169]["events"][0]["id"], 3)

    def test_errors(self):
        self.assertEqual(
            self.report["states"],
            {"ok": 745, "read": 1, "close": 1, "count": 1, "alignment": 1, "excess": 1},
        )
        self.assertEqual(self.report["skipped_deadlines"], 1)
        self.assertEqual(self.report["rr_missed"], 1)
        self.assertEqual(self.report["retries"], 1)
        self.assertTrue(all(not f["events"] for f in self.frames if not f["valid"]))
        self.assertTrue(self.frames[87]["gap"])
        self.assertIsNone(self.report["sensor_drops"])
        self.assertIsNone(self.report["duplicate_sensor_cycles"])

    def test_transport_damage(self):
        lines = self.wire.splitlines(keepends=True)
        for broken in (
            self.wire[:-1],
            self.wire.replace(b"S 0 ", b"S 9 ", 1),
            b"".join(lines[:3] + lines[4:]),
            b"".join(lines[:4] + lines[3:]),
            b"".join(lines[:3] + [lines[4], lines[3]] + lines[5:]),
        ):
            with self.assertRaises(ValueError):
                parse(broken)

    def test_image_damage(self):
        image = (Z / "zephyr.uf2").read_bytes()
        for index in (0, 8, 12, 16, 20, 24, 28, 508, len(image) - 1):
            b = bytearray(image)
            b[index] ^= 1
            with self.assertRaises(ValueError):
                blocks(b)


if __name__ == "__main__":
    unittest.main()
