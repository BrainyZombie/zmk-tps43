"""Read the pinned right's connection events and current negotiated values over CDC."""

import argparse
import time

from control import exchange, opened, require
from image_config import IMAGE


def fields(line):
    return {
        key: int(value) for key, value in (pair.split("=") for pair in line.split())
    }


def history(port, command="link"):
    # Read newest first and retry if a callback shifted the ring during the read.
    for _ in range(4):
        rows = []
        for back in range(16):
            event = fields(exchange(port, f"{command} {back:x}"))
            if not event["seq"]:
                break
            rows.append(event)
        if fields(exchange(port, f"{command} 0"))["seq"] == (
            rows[0]["seq"] if rows else 0
        ):
            return list(reversed(rows))
    raise RuntimeError("Connection history changing too fast")


def decoded(events):
    # Zephyr calls att_mtu_updated with the peer's receive limit (TX), including
    # a 23-byte initialization before .connected. One UATT bearer, local RX 247.
    for i, raw in enumerate(events):
        e = raw.copy()
        if e["kind"] == 3:
            e["peer_rx"] = e["mtu"]
            e["mtu"] = min(247, e["peer_rx"])
            if i + 1 < len(events) and events[i + 1]["kind"] == 1:
                e["session"] = events[i + 1]["session"]
        yield e


def watch(seconds):
    with opened() as (port, _):
        start = time.monotonic()
        last = None
        while True:
            s = fields(exchange(port, "status"))
            require(not s["armed"], "Disarm before standalone monitoring")
            state = {k: s[k] for k in ("sec", "sub", "ble", "interval", "mtu")}
            if IMAGE != "5A5":
                d = fields(exchange(port, "metrics"))
                state.update({k: d[k] for k in ("latency", "timeout", "budget")})
            done = time.monotonic() - start >= seconds
            if state != last or done:
                print(
                    "sample",
                    s["up"],
                    *[f"{k}={v}" for k, v in state.items()],
                    flush=True,
                )
                last = state
            if done:
                break
            time.sleep(0.25)
        if IMAGE != "5A5":
            for event in decoded(history(port)):
                print("event", *[f"{k}={v}" for k, v in event.items()])
        if IMAGE == "6BR":
            print("keys", exchange(port, "keys"))
            for event in decoded(history(port, "half")):
                print("split", *[f"{k}={v}" for k, v in event.items()])
        print("final", exchange(port, "status"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seconds", type=int, default=25)
    watch(parser.parse_args().seconds)
