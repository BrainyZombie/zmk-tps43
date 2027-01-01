"""Coordinated USB-powered, BLE-only motion trials. Never synthesize input."""

import argparse
import shutil
import subprocess
import time
from pathlib import Path

from control import exchange, fields, opened, require
from image_config import IMAGE, VERSION
from .guide import guide
from .recognition import inspect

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
    s = fields(line)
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


def motion(port, proc, log, windows, condition):
    for repeat in range(1, 3):
        for count, task in [
            (1, "ONE finger in small circles"),
            (2, "TWO fingers up and down together"),
        ]:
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
                    after = sample_keys(port, condition)
                    print(
                        "window",
                        repeat,
                        count,
                        condition,
                        {k: after[k] - prior[k] for k in ("drops", "failed")},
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


def run(condition):
    require(IMAGE == "6BR", "Select 6BR")
    inspect()
    directory = BUILD / time.strftime(f"motion-{IMAGE}-%Y%m%d-%H%M%S")
    directory.mkdir()
    print(directory, flush=True)
    guide(
        f"{VERSION}   ·   Center the pointer with the Mac trackpad. Keep TPS43 clear until prompted."
    )
    if (BUILD / "events.log").exists():
        shutil.copyfile(BUILD / "events.log", directory / "previous.log")
    subprocess.run(["open", str(BUILD / "TPS43 Probe.app")], check=True)
    time.sleep(5)
    with (
        opened() as (port, _),
        (directory / "contacts.log").open("x") as contacts,
        (directory / "status.log").open("x") as log,
        (directory / "windows.log").open("x") as windows,
        subprocess.Popen(
            [str(BUILD / "mac2/contacts"), "170", "--tps43"],
            stdout=subprocess.DEVNULL,
            stderr=contacts,
        ) as proc,
    ):
        try:
            print("before", sample_keys(port, condition), flush=True)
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
            try:
                require(exchange(port, "arm") == "ARM requested", "Arm failed")
                for _ in range(50):
                    _, s = status(port, log)
                    if s["armed"] and s["sync"]:
                        break
                    time.sleep(0.04)
                else:
                    raise RuntimeError("No sync")
                motion(port, proc, log, windows, condition)
            finally:
                require(exchange(port, "disarm") == "DISARM", "Check disarm manually")
                after = exchange(port, "status")
                require(after.startswith("armed=0 "), "Disarm unconfirmed")
                print("after", after, flush=True)
                print("after", sample_keys(port, condition), flush=True)
        finally:
            proc.terminate()
            guide("Motion test ended   ·   Lift all fingers and return with ⌘Tab.")
            shutil.copyfile(BUILD / "events.log", directory / "events.log")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--condition", choices=("host", "idle", "busy"), required=True)
    run(parser.parse_args().condition)
