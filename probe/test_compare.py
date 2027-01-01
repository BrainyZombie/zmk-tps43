"""Check that the join analyzer can see a one-frame break and changed IDs."""

import io
import unittest
from contextlib import redirect_stdout

from compare import Frame, analyze


class JoinTests(unittest.TestCase):
    def summary(self, middle, original=1):
        active = (4, 2, 1, 0.5)
        pair = {original: active, 3: (4, 3, 1, 0.5)}
        frames = [
            Frame(0, 10, 0, {1: active}),
            Frame(0.01, 11, 0, middle),
            Frame(0.02, 12, 25, pair),
            Frame(0.22, 13, 25, pair),
        ]
        buf = io.StringIO()
        with redirect_stdout(buf):
            analyze(frames, [])
        return buf.getvalue()

    def test_empty(self):
        s = self.summary({})
        self.assertIn("blank=1 inactive=1 original_active=False", s)

    def test_replaced(self):
        self.assertIn("original_active=False", self.summary({1: (4, 2, 1, 0.5)}, 2))

    def test_continuous(self):
        self.assertIn(
            "blank=0 inactive=0 original_active=True", self.summary({1: (4, 2, 1, 0.5)})
        )

    def test_release(self):
        self.assertIn(
            "blank=0 inactive=1 original_active=False",
            self.summary({1: (7, 2, 1, 0.0)}),
        )


if __name__ == "__main__":
    unittest.main()
