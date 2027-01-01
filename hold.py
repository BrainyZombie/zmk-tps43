"""Deliberately test E5 held-contact suppression in the foreground AppKit probe."""

import time
from pathlib import Path

from control import exchange, opened, require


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
        values = {k: int(v) for k, v in (i.split("=") for i in status.split())}
        if predicate(values):
            print(label, status, flush=True)
            return values
        time.sleep(0.03)
    raise TimeoutError(label)


def trial(port):
    ready = lambda s: s["sub"] and s["sec"] >= 2 and s["mtu"] >= 59
    observe(port, "ready", lambda s: ready(s) and not s["contacts"] and not s["armed"])
    require(exchange(port, "arm") == "ARM requested", "Arm failed")
    start = observe(port, "synced", lambda s: s["sync"])
    guide(
        "Place ONE finger on the TPS43 and hold it still.\nKeep it down until this window asks you to lift."
    )
    down = observe(
        port, "held", lambda s: s["contacts"] == 1 and s["sent"] > start["sent"] + 3, 60
    )
    guide("Keep holding the same finger down. Reconnecting…")
    require(exchange(port, "disarm") == "DISARM", "Disarm failed")
    lost = observe(port, "disconnected", lambda s: not s["sec"] and not s["sub"], 5)
    back = observe(port, "reconnected", ready, 20)
    require(
        back["contacts"] == 1
        and back["lift"] == down["lift"]
        and back["down"] == down["down"]
        and back["sent"] == lost["sent"],
        "Hold interrupted",
    )
    require(exchange(port, "arm") == "ARM requested", "Re-arm failed")
    guide(
        "Keep the finger DOWN. Slide it slightly without lifting.\nThe pointer should stay still for eight seconds. Wait for the lift instruction."
    )
    held = observe(port, "gated", lambda s: s["up"] - back["up"] >= 8000)
    require(
        held["armed"]
        and not held["sync"]
        and held["contacts"] == 1
        and held["sent"] == back["sent"]
        and held["lift"] == back["lift"],
        "Held input gate not verified",
    )
    guide("Lift the finger now. Wait for the next instruction.")
    up = observe(port, "released", lambda s: not s["contacts"] and s["sync"])
    guide(
        "Now touch again and move the pointer a little, then lift.\nThis fresh touch should move the pointer."
    )
    observe(port, "fresh", lambda s: s["contacts"] == 1 and s["sent"] > up["sent"] + 2)
    observe(port, "ended", lambda s: not s["contacts"] and s["mode"] >= 2)
    time.sleep(0.35)


if __name__ == "__main__":
    with opened() as (port, _):
        try:
            trial(port)
        finally:
            print(exchange(port, "disarm"), flush=True)
            guide(
                "Touch disarmed   ·   Return to chat with ⌘Tab.\nDid the pointer stay still until you lifted and touched again?"
            )
