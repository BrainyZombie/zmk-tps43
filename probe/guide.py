"""Shared foreground guard for optional Mac trials."""

import time
from pathlib import Path

from control import exchange, fields, require


def guide(message):
    Path("build/guide.txt").write_text(message)


def observe(port, label, predicate, timeout=15):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        t, window = Path("build/focus.txt").read_text().split()
        require(
            abs(time.time() - float(t)) < 0.5 and window in ("A", "B"),
            "Probe lost focus",
        )
        status = exchange(port, "status")
        values = fields(status)
        if predicate(values):
            print(label, status, flush=True)
            return values
        time.sleep(0.03)
    raise TimeoutError(label)
