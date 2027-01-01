"""Deliberately arm the right Corne during one focused test. No synthetic input."""

import argparse
import shutil
import subprocess
import time
from pathlib import Path

from control import VERSION, exchange, opened, require
from hold import guide, observe

BUILD = Path("build")
DURATION = 120
SCROLL = """1   Move one finger for a second. Keep it down, add another and scroll vertically. Repeat 3 times.
2   Lift both, start with two and scroll. Try pinch, spread and a light tap."""
ZOOM = """1   Move one finger for a second. Keep it down, add the second, then pinch and spread.
2   Lift both. Repeat twice. Then try starting with both and finish with a light tap."""


COMBINED = """1   Move one finger for a second, keep it down, then add another and scroll. Repeat 3 times.
2   Lift both. Move one finger, add another, then pinch and spread.
3   Lift both. Tap lightly five times, pausing a second between taps."""
SPACES = """Three fingers together   ·   Swipe horizontally toward the other Space.
If the window switches, lift. Otherwise try the opposite direction.
Stop after one switch or three tries."""
HOST = """1   Move one finger, keep it down, add a second and scroll up and down. Repeat twice.
2   Lift both. Move one finger, add another, then pinch and spread.
3   Land two together, scroll briefly, lift both together. Repeat twice.
4   Tap lightly five times with a second between taps."""
TAPS = """Tap once lightly. Lift completely. Wait a second. Repeat for five taps total.
Then move the cursor once."""


def compare(path, steps):
    require((BUILD / "contacts").is_file(), "Build the contact observer first")
    guide(f"{VERSION}   ·   Keep the pad clear until the instructions appear.")
    subprocess.run(["open", str(BUILD / "TPS43 Probe.app")], check=True)
    time.sleep(3)
    with (
        opened() as (port, _),
        (path / "contacts.log").open("x") as out,
        (path / "status.log").open("x") as log,
    ):
        observe(
            port,
            "ready",
            lambda s: (
                s["sub"]
                and s["sec"] >= 2
                and s["mtu"] >= 59
                and s["age"] < 500
                and not s["err"]
                and not s["armed"]
                and not s["contacts"]
            ),
        )
        with subprocess.Popen(
            [str(BUILD / "contacts"), str(DURATION), "--tps43"],
            stdout=subprocess.DEVNULL,
            stderr=out,
        ) as proc:
            try:
                time.sleep(0.4)
                require(proc.poll() is None, "Check the external trackpad identity")
                observe(
                    port,
                    "clear",
                    lambda s: (
                        not s["contacts"]
                        and not s["err"]
                        and s["age"] < 500
                        and s["sub"]
                        and s["sec"] >= 2
                    ),
                )
                require(exchange(port, "arm") == "ARM requested", "Arm failed")
                observe(port, "armed", lambda s: s["armed"] and s["sync"], 5)
                guide(
                    f"{VERSION} armed   ·   TPS43 only   ·   Keep the pointer inside the grid\n{steps}\nReturn to chat with ⌘Tab when finished."
                )
                end = time.monotonic() + DURATION - 7
                while time.monotonic() < end and proc.poll() is None:
                    stamp, label = (BUILD / "focus.txt").read_text().split()
                    if label not in ("A", "B") or abs(time.time() - float(stamp)) > 0.6:
                        break
                    status = exchange(port, "status")
                    print(time.monotonic(), status, file=log, flush=True)
                    if "armed=1 sync=1" not in status:
                        break
                    time.sleep(0.025)
            finally:
                proc.terminate()
                require(exchange(port, "disarm") == "DISARM", "Check disarm manually")
                guide("Touch disarmed   ·   Return to chat with ⌘Tab.")
                time.sleep(0.3)
                print(exchange(port, "status"), flush=True)
                shutil.copyfile(BUILD / "events.log", path / "events.log")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    for flag, steps in (
        ("--zoom", ZOOM),
        ("--taps", TAPS),
        ("--combined", COMBINED),
        ("--host", HOST),
        ("--spaces", SPACES),
    ):
        mode.add_argument(flag, dest="steps", action="store_const", const=steps)
    parser.set_defaults(steps=SCROLL)
    args = parser.parse_args()
    path = BUILD / time.strftime("trial-%Y%m%d-%H%M%S")
    path.mkdir()
    print(path, flush=True)
    compare(path, args.steps)
