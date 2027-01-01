"""Coordinated USB-powered, BLE-only motion trials. Never synthesize input."""

import argparse
import shutil
import subprocess
import time
from pathlib import Path

from control import exchange, opened, require
from hold import guide
from link_watch import fields, history
from recognition import inspect

BUILD = Path("build")


def status(port, log):
    stamp, window = (BUILD / "focus.txt").read_text().split()
    require(
        window in ("A", "B") and abs(time.time() - float(stamp)) < 0.45,
        "Probe not focused or pointer outside",
    )
    line = exchange(port, "status")
    now = time.monotonic()
    print(now, line, file=log, flush=True)
    s = {k: int(v) for k, v in (item.split("=") for item in line.split())}
    require(
        s["paired"]
        and s["sec"] >= 2
        and s["mtu"] == 247
        and s["sub"]
        and s["ble"]
        and s["age"] < 500
        and not s["err"],
        "Link or scan unhealthy",
    )
    return now, s


def sample_keys(port, condition):
    d = fields(exchange(port, "keys"))
    require(
        d["split_sec"] >= 2 if condition != "host" else not d["split_sec"],
        "Split state changed",
    )
    return d


def motion(port, proc, log, windows, first, pair_only, condition):
    for repeat in range(first, 3):
        for count, task in [
            (1, "ONE finger in small circles"),
            (2, "TWO fingers up and down together"),
        ]:
            if pair_only and count == 1:
                continue
            if condition:
                prior = sample_keys(port, condition)
            start = None
            deadline = time.monotonic() + 32
            last = ""
            while True:
                require(proc.poll() is None, "Observer ended")
                now, s = status(port, log)
                require(s["armed"] and s["sync"], "Lost synchronization")
                require(now < deadline, "Motion window timed out")
                if s["contacts"] != count:
                    start = None
                elif start is None:
                    start = now
                left = 9 if start is None else 9 - int(now - start)
                if left <= 0:
                    if condition:
                        after = sample_keys(port, condition)
                        print(
                            "window",
                            repeat,
                            count,
                            condition,
                            {
                                k: after[k] - prior[k]
                                for k in ("local", "remote", "drops", "failed")
                            },
                            flush=True,
                        )
                    print(repeat, count, start, now, file=windows, flush=True)
                    break
                msg = f"Round {repeat} of 2   ·   Move {task}\nKeep moving without lifting   ·   {left} seconds left"
                if condition == "busy":
                    msg += "\n[keys] Keep tapping A and S alternately on the left while moving."
                if last != msg:
                    guide(msg)
                    last = msg
                time.sleep(0.055)
            guide(
                ("[keys] Release keys. " if condition == "busy" else "")
                + "Lift all fingers now. Wait for the next instruction."
            )
            clear = None
            while True:
                now, s = status(port, log)
                require(s["armed"] and s["sync"] and now < deadline + 5, "Clear failed")
                clear = (clear or now) if not s["contacts"] else None
                if clear and now - clear > 1.2:
                    break
                time.sleep(0.055)


def run(version, first, pair_only, condition):
    require((version == "6BR") == bool(condition), "Specify --condition for 6BR only")
    inspect()
    directory = BUILD / time.strftime(f"host-{version}-%Y%m%d-%H%M%S")
    directory.mkdir()
    print(directory, flush=True)
    guide(
        f"{version}   ·   Center the pointer with the Mac trackpad. Keep TPS43 clear until prompted."
    )
    if (BUILD / "events.log").exists():
        shutil.copyfile(BUILD / "events.log", directory / "previous.log")
    subprocess.run(["open", str(BUILD / "TPS43 Probe.app")], check=True)
    time.sleep(5)
    with (
        opened(predecessor=version) as (port, _),
        (directory / "contacts.log").open("x") as contacts,
        (directory / "status.log").open("x") as log,
        (directory / "windows.log").open("x") as windows,
        subprocess.Popen(
            [str(BUILD / "contacts"), "170", "--tps43"],
            stdout=subprocess.DEVNULL,
            stderr=contacts,
        ) as proc,
    ):
        try:
            if condition:
                print("before", sample_keys(port, condition), flush=True)
                links = [history(port, cmd) for cmd in ("link", "half")]
            _, before = status(port, log)
            print("before", before, flush=True)
            require(
                not before["armed"] and not before["contacts"], "Disarm and clear first"
            )
            time.sleep(0.65)
            _, clear = status(port, log)
            require(
                proc.poll() is None
                and not clear["armed"]
                and not clear["contacts"]
                and clear["valid"] > before["valid"]
                and clear["faults"] == before["faults"],
                "Need fresh clear scans and a running observer",
            )
            if version != "5A5":
                print("before", exchange(port, "metrics"), flush=True)
            try:
                require(exchange(port, "arm") == "ARM requested", "Arm failed")
                for _ in range(50):
                    _, s = status(port, log)
                    if s["armed"] and s["sync"]:
                        break
                    time.sleep(0.04)
                else:
                    raise RuntimeError("No sync")
                motion(port, proc, log, windows, first, pair_only, condition)
            finally:
                require(exchange(port, "disarm") == "DISARM", "Check disarm manually")
                after = exchange(port, "status")
                require(after.startswith("armed=0 "), "Disarm unconfirmed")
                print("after", after, flush=True)
                if version != "5A5":
                    print("after", exchange(port, "metrics"), flush=True)
                if condition:
                    print("after", sample_keys(port, condition), flush=True)
                    require(
                        links == [history(port, cmd) for cmd in ("link", "half")],
                        "Connection history changed",
                    )
        finally:
            proc.terminate()
            guide("Motion test ended   ·   Lift all fingers and return with ⌘Tab.")
            shutil.copyfile(BUILD / "events.log", directory / "events.log")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("version", choices=("5A5", "6A9", "6A6", "6BR"))
    parser.add_argument("--second-only", action="store_true")
    parser.add_argument("--last-pair", action="store_true")
    parser.add_argument("--condition", choices=("host", "idle", "busy"))
    args = parser.parse_args()
    run(
        args.version,
        2 if args.second_only or args.last_pair else 1,
        args.last_pair,
        args.condition,
    )
