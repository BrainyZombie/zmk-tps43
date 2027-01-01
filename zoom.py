"""Prompt six separate physical zoom attempts. No input synthesis or global logging."""

import time
from pathlib import Path

from control import exchange, opened, require
from hold import guide, observe


def attempt(port, index):
    spread = index % 2 == 1
    direction = "Spread apart" if spread else "Pinch together"
    initial = (
        "Start about one fingertip width apart."
        if spread
        else "Start near opposite sides of the pad."
    )
    baseline = observe(
        port, "begin", lambda s: s["armed"] and s["sync"] and not s["contacts"], 5
    )
    start = time.monotonic()
    guide(
        f"{index} of 6   ·   {direction}\n{initial} Start moving as soon as you touch.\nUse two fingers, move steadily for about one second, then lift both. Wait for the next prompt."
    )
    first = None
    two = None
    counts = []
    reads = 0
    last = None
    while time.monotonic() - start < 45:
        stamp, window = Path("build/focus.txt").read_text().split()
        require(
            abs(time.time() - float(stamp)) < 0.5 and window in ("A", "B"),
            "Probe lost focus",
        )
        s = {
            k: int(v)
            for k, v in (x.split("=") for x in exchange(port, "status").split())
        }
        now = time.monotonic()
        require(s["armed"] and s["sync"], "Touch link interrupted")
        n = s["contacts"]
        if n:
            first = first or now
            last = now
            if n >= 2:
                two = two or now
                reads += 1
        if first and (not counts or counts[-1] != n):
            counts.append(n)
        if last and now - last > 0.45:
            break
        time.sleep(0.012)
    else:
        raise TimeoutError("Incomplete attempt")
    events = [
        line.split()
        for line in Path("build/events.log").read_text().splitlines()
        if float(line.split()[0]) >= start
    ]
    # An attempt with an unobserved lift or extra contact cannot be scored.
    isolated = (
        s["down"] - baseline["down"] == 2
        and s["lift"] - baseline["lift"] == 2
        and s["cancel"] == baseline["cancel"]
        and 0 not in counts[:-1]
        and two is not None
    )
    changes = [e for e in events if e[2] == "magnify" and abs(float(e[3])) > 0]
    recognized = [e for e in changes if (float(e[3]) > 0) == spread]
    delay = (
        round((float(recognized[0][0]) - two) * 1000) if two and recognized else None
    )
    print(
        index,
        direction,
        "isolated",
        isolated,
        "counts",
        counts,
        "two polls",
        reads,
        "contact ms",
        round((last - first) * 1000),
        "first matching zoom from sampled two ms",
        delay,
        "matching events",
        len(recognized),
        "all magnify",
        len(changes),
        "net",
        round(sum(float(e[3]) for e in changes), 4),
        "rotation events",
        sum(e[2] == "rotate" for e in events),
        "scroll nonzero",
        sum(e[2] == "scroll" and float(e[3]) != 0 for e in events),
        flush=True,
    )
    result = "Zoom registered" if recognized else "No matching zoom"
    if not isolated:
        result = "Mixed contacts, no score"
    guide(f"{index} of 6   ·   {result}\nKeep both fingers off for the next prompt.")
    time.sleep(1.4)
    clear = observe(port, "clear", lambda x: not x["contacts"] and x["mode"] >= 2, 10)
    if clear["down"] != s["down"]:
        print("Extra contacts between prompts, exclude adjacent windows", flush=True)


if __name__ == "__main__":
    with opened() as (port, _):
        observe(
            port,
            "ready",
            lambda s: (
                s["sub"] and s["sec"] >= 2 and not s["contacts"] and not s["armed"]
            ),
        )
        try:
            require(exchange(port, "arm") == "ARM requested", "Arm failed")
            observe(port, "synced", lambda s: s["sync"])
            for i in range(1, 7):
                attempt(port, i)
        finally:
            print(exchange(port, "disarm"), flush=True)
            print(exchange(port, "status"), flush=True)
            guide(
                "Touch disarmed   ·   Return to chat with ⌘Tab.\nPlease leave USB connected until we check battery readiness."
            )
