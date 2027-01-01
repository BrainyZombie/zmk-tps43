"""Install only the verified application for the selected side. Requires a live, pinned CDC predecessor."""

import argparse
import hashlib
import plistlib
import subprocess
import sys
import time
from pathlib import Path

from control import exchange, inventory, opened, require, walk
from image_config import LEFT
from verify import Z, verify

SESSION = (
    Path(__file__).resolve().parent
    / ".work"
    / ("boot-session-left" if LEFT else "boot-session")
)

VOLUME = Path("/Volumes/NICENANO")


def bootloader():
    return [
        d
        for d in inventory()
        if (d.get("idVendor"), d.get("idProduct")) == (0x239A, 0xB3)
    ]


def check_volume(location):
    matches = bootloader()
    require(
        len(matches) == 1 and matches[0]["locationID"] == location,
        "Bootloader count or port mismatch",
    )
    require(
        [p.name for p in VOLUME.parent.glob("NICENANO*")] == ["NICENANO"]
        and VOLUME.is_mount(),
        "Expected one mounted NICENANO",
    )
    vol = plistlib.loads(
        subprocess.check_output(["diskutil", "info", "-plist", str(VOLUME)])
    )
    media = {n["BSD Name"] for n in walk(matches[0]) if "BSD Name" in n}
    require(vol["DeviceIdentifier"] in media, "Mount not on confirmed USB device")
    try:
        info = (VOLUME / "INFO_UF2.TXT").read_text()
    except PermissionError:
        # Only accept a transcription of Finder Quick Look for this very session.
        observation = SESSION.with_name(
            "observed-info-left" if LEFT else "observed-info"
        )
        require(
            observation.exists(),
            "Read INFO_UF2.TXT in Finder Quick Look for this session",
        )
        observed, info = observation.read_text().split("\n", 1)
        require(
            observed == str(matches[0]["IORegistryEntryID"]) == SESSION.read_text(),
            "Stale Quick Look observation",
        )
    for field in (
        "UF2 Bootloader 0.6.0 ",
        "Board-ID: nRF52840-nicenano",
        "SoftDevice: S140 version 6.1.1",
    ):
        require(field in info, "Bootloader identity mismatch")
    print("Sole matched mount, nRF52840-nicenano UF2 0.6.0 S140 6.1.1", flush=True)


def unlocked():
    root = plistlib.loads(subprocess.check_output(["ioreg", "-n", "Root", "-d1", "-a"]))
    return any(
        user.get("kCGSSessionOnConsoleKey") and not user.get("CGSSessionScreenIsLocked")
        for user in root["IOConsoleUsers"]
    )


def checked_build():
    image = verify()
    subprocess.run([sys.executable, "tests/arm.py"], check=True)
    return image


def resume():
    require(unlocked(), "Unlock macOS first")
    image = checked_build()
    matches = bootloader()
    require(
        len(matches) == 1
        and str(matches[0]["IORegistryEntryID"]) == SESSION.read_text(),
        "Bootloader session changed",
    )
    location = matches[0]["locationID"]
    check_volume(location)
    copy(image, location)


def run(previous, predecessor=None):
    require(unlocked(), "Unlock macOS before entering UF2")
    require(
        not bootloader() and not list(VOLUME.parent.glob("NICENANO*")),
        "An existing boot volume is present",
    )
    image = checked_build()
    if predecessor == "combo":
        require(
            LEFT
            and hashlib.sha256(
                SESSION.with_name("left-combo.uf2").read_bytes()
            ).hexdigest()
            == "942f3a690b0c332d1fd448d9f36d76dab590faaa25f4a10d7ba678012ef604c0",
            "Check left rollback",
        )
    with opened(previous, predecessor=predecessor) as (port, location):
        if not previous and not LEFT:
            require("armed=0 " in exchange(port, "status"), "Disarm first")
        require(
            exchange(port, "bootloader")
            == ("bootloader" if predecessor == "combo" else "UF2"),
            "Bootloader acknowledgement failed",
        )
    print("UF2 acknowledged", flush=True)
    for _ in range(50):
        devices = bootloader()
        if devices:
            require(
                len(devices) == 1 and devices[0]["locationID"] == location,
                "Unexpected UF2 device",
            )
            SESSION.with_name(
                "observed-info-left" if LEFT else "observed-info"
            ).unlink(missing_ok=True)
            SESSION.write_text(str(devices[0]["IORegistryEntryID"]))
            break
        time.sleep(0.2)
    else:
        raise RuntimeError("Bootloader did not appear")
    for _ in range(50):
        if VOLUME.is_mount():
            break
        time.sleep(0.25)
    check_volume(location)
    require(image == verify(), "Candidate changed")
    copy(image, location)


def copy(image, location):
    path = Z / "zmk.uf2"
    check_volume(location)
    matches = bootloader()
    require(
        len(matches) == 1
        and str(matches[0]["IORegistryEntryID"]) == SESSION.read_text(),
        "Bootloader session changed",
    )
    require(path.read_bytes() == image, "Image mismatch")
    if SESSION.with_name("observed-info-left" if LEFT else "observed-info").exists():
        print(
            "Direct access restricted. Copy only the verified file in Finder and verify the pinned CDC reply."
        )
        print(path)
        return
    result = subprocess.run(
        [
            "osascript",
            "-e",
            """on run argv
        set appFile to POSIX file (item 1 of argv) as alias
        tell application "Finder" to duplicate appFile to disk "NICENANO"
    end run""",
            str(path),
        ],
        check=False,
        capture_output=True,
        timeout=30,
    )
    if result.returncode:
        print(
            "Finder returned an error, checking re-enumeration. -36:",
            b"-36" in result.stderr,
            flush=True,
        )
    for _ in range(50):
        if not bootloader():
            try:
                with opened() as (port, after):
                    require(location == after, "New port location")
                    print(
                        "Confirmed application on same pinned hardware",
                        exchange(port, "status"),
                    )
                    SESSION.with_name(
                        "observed-info-left" if LEFT else "observed-info"
                    ).unlink(missing_ok=True)
                    SESSION.unlink(missing_ok=True)
                    return
            except (OSError, ValueError):
                pass
        time.sleep(0.25)
    raise RuntimeError(
        "Transfer unconfirmed. Inspect USB before taking further action."
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    for version in ("combo", "6BR", "5A1", "5A2", "5A3", "5A4", "5A5", "6A9", "6A6"):
        mode.add_argument(
            f"--from-{version.lower()}",
            dest="predecessor",
            action="store_const",
            const=version,
        )
    mode.add_argument("--from-4b4", action="store_true")
    mode.add_argument(
        "--resume",
        action="store_true",
        help="only the same uninterrupted bootloader session",
    )
    args = parser.parse_args()
    if args.resume:
        resume()
    else:
        run(args.from_4b4, args.predecessor)
