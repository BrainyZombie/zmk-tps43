"""Deliberately arm the right Corne during one focused test. No synthetic input."""

import argparse
import shutil
import subprocess
import time
from pathlib import Path

from control import exchange, fields, opened, require
from image_config import IMAGE, VERSION
from .guide import guide, observe

BUILD = Path("build")
DURATION = 120
SEATED = """[keys] Use two fingers on the TPS43 to scroll up and down for 10 seconds.
Tap LEFT A and RIGHT J alternately while scrolling. Release all keys and lift both fingers."""
SPLIT = """1   Move one finger, keep it down, add a second and scroll up and down. Lift. Repeat.
2   Move one finger, add another, pinch and spread. Lift. Repeat.
3   With three fingers, slowly reveal the next Space partway. Reverse before lifting.
4   With three fingers, swipe all the way across to switch Spaces. Lift and stop."""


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
        if steps == SEATED:
            before = fields(exchange(port, "keys"))
            require(before["split_sec"] >= 2, "Split unavailable")
            print("before", before, flush=True)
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
                end = time.monotonic() + (38 if steps == SEATED else DURATION - 7)
                started = None
                while time.monotonic() < end and proc.poll() is None:
                    stamp, label = (BUILD / "focus.txt").read_text().split()
                    if label not in ("A", "B") or abs(time.time() - float(stamp)) > 0.6:
                        break
                    status = exchange(port, "status")
                    print(time.monotonic(), status, file=log, flush=True)
                    if "armed=1 sync=1" not in status:
                        break
                    if steps == SEATED:
                        state = fields(status)
                        if (
                            state["err"]
                            or state["age"] > 500
                            or not state["ble"]
                            or state["sec"] < 2
                        ):
                            break
                        if state["contacts"] == 2 and started is None:
                            started = time.monotonic()
                        if (
                            started
                            and time.monotonic() - started > 9
                            and not state["contacts"]
                        ):
                            break
                    time.sleep(0.025)
            finally:
                proc.terminate()
                require(exchange(port, "disarm") == "DISARM", "Check disarm manually")
                guide("Touch disarmed   ·   Return to chat with ⌘Tab.")
                time.sleep(0.3)
                print(exchange(port, "status"), flush=True)
                shutil.copyfile(BUILD / "events.log", path / "events.log")
                if steps == SEATED:
                    print("after", exchange(port, "keys"), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--split", dest="steps", action="store_const", const=SPLIT)
    mode.add_argument("--seated", dest="steps", action="store_const", const=SEATED)
    args = parser.parse_args()
    require(IMAGE == "6BR", "Select 6BR")
    path = BUILD / time.strftime("trial-%Y%m%d-%H%M%S")
    path.mkdir()
    print(path, flush=True)
    compare(path, args.steps)
