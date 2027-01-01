"""Acquisition handshake. Recovery deliberately has no profile dependency."""

import secrets
import struct
import time

from capture import send
from settings import DEFAULT_PROFILE, Profile
from wire import checked, require


def start(port, profile: Profile, mode: int, policy: int, *, wait_ready=None):
    """Start the matching build. Return a session token only after verified readback."""
    require(mode in range(3) and policy in range(4), "Invalid transport or policy")
    run = secrets.randbelow(0xFFFFFFFF) + 1
    token = secrets.token_bytes(16)
    prefix = struct.pack("<IBB", run, mode, policy)
    current = port.lab_version in ("TPS43/4B5", "TPS43/4B6")
    if current and profile == DEFAULT_PROFILE:
        command = "preset " + (prefix + token).hex()
    else:
        command = "start " + (prefix + profile.encode() + token).hex()
    expected = [
        "READY",
        f"{run:08x}",
        profile.touch_bytes().hex(),
        str(profile.follow),
        profile.idle_bytes().hex(),
    ]
    if current:
        expected.append(str(profile.speed))
    for _ in range(12):
        send(port, command)
        if wait_ready is not None and port.lab_version == "TPS43/4B6":
            wait_ready(port)
        reply = checked(port.read_until(b"\n", 128))
        if reply != ["ERR", "busy"]:
            break
        time.sleep(0.12)
    require(reply == expected, "Setup failed · " + " ".join(reply))
    return run, token
