"""With the user ready, release a held left A via a deliberate LEFT restart."""

import os
import subprocess
import sys
import time
from pathlib import Path

from control import exchange, opened, require
from hold import guide
from keys_trial import check
from link_watch import fields, history


def trial(port):
    host = history(port)
    before = check(port, "ble")
    resets = fields(exchange(port, "status"))["resets"]
    events = Path("build/events.log")
    start = len(events.read_text())
    guide(
        "[keys] Hold A on the LEFT until asked to lift. No other keys.\nThe left will restart. Keep holding for the release check."
    )
    timeout = time.monotonic() + 35
    while time.monotonic() < timeout:
        state = check(port, "ble")
        rows = events.read_text()[start:]
        if (
            state["remote"] == before["remote"] + 1
            and "key-down A " in rows
            and "key-up" not in rows
        ):
            break
        time.sleep(0.04)
    else:
        raise TimeoutError("Need one held left A")
    print("pre-reset", state, flush=True)
    with subprocess.Popen(
        [sys.executable, "-c", "from warm_check import restart;restart()"],
        env={**os.environ, "TPS43_IMAGE": "6BL"},
    ) as proc:
        deadline = time.monotonic() + 18
        while time.monotonic() < deadline:
            s = fields(exchange(port, "keys"))
            if "key-up A " in events.read_text()[start:]:
                print("release observed", s, flush=True)
                guide("[keys] Release A now. Wait for reconnection.")
                break
            time.sleep(0.05)
        else:
            raise TimeoutError("No release")
        require(proc.wait(timeout=20) == 0, "Left warm check failed")
    time.sleep(6)
    after = check(port, "ble")
    print("after", after, "split history", history(port, "half"), flush=True)
    require(
        history(port) == host and fields(exchange(port, "status"))["resets"] == resets,
        "Host changed",
    )
    guide("[keys] Tap S once after reconnect, then release.")
    timeout = time.monotonic() + 16
    while time.monotonic() < timeout:
        check(port, "ble")
        if "key-up S " in events.read_text()[start:]:
            print("Fresh S release, unchanged host history and touch reset count.")
            return
        time.sleep(0.1)
    raise TimeoutError("Missing fresh key")


if __name__ == "__main__":
    from image_config import IMAGE

    require(IMAGE == "6BR", "Use 6BR")
    guide("Keep keys and touch clear. Wait for the prompt.")
    subprocess.run(["open", "build/TPS43 Probe.app"], check=True)
    time.sleep(4)
    try:
        with opened() as (port, _):
            trial(port)
    finally:
        guide("Release all keys. Test ended. Return with ⌘Tab.")
