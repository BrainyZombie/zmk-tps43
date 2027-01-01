"""Introduce the two pinned 6B peers over USB. Never open the Mac pairing gate."""

import os
import re
import subprocess
import sys

from control import exchange, opened, require
from image_config import IMAGE
from link_watch import fields


def identity(port):
    value = exchange(port, "identity")
    require(re.fullmatch("[0-9a-fA-F]{12}", value), "No static split identity")
    return value


def left():
    with opened() as (port, _):
        peer = sys.stdin.readline().strip()
        require(re.fullmatch("[0-9a-fA-F]{12}", peer), "Invalid peer")
        local = identity(port)
        require(peer != local, "Duplicate identity")
        require(exchange(port, "permit " + peer) == "PERMIT", "Left denied")
        return local


def join():
    require(IMAGE == "6BR", "Select 6BR")
    with opened() as (port, _):
        status = fields(exchange(port, "status"))
        require(
            not status["armed"] and not status["contacts"] and not status["pairing"],
            "Clear and disarm",
        )
        require(not fields(exchange(port, "keys"))["split_sec"], "Already connected")
        # Use pipes, never process arguments, files or terminal output for identities.
        peer = subprocess.run(
            [sys.executable, "-c", "import join;print(join.left())"],
            env={**os.environ, "TPS43_IMAGE": "6BL"},
            input=identity(port) + "\n",
            text=True,
            stdout=subprocess.PIPE,
            check=True,
        ).stdout.strip()
        require(re.fullmatch("[0-9a-fA-F]{12}", peer), "Invalid left response")
        require(exchange(port, "permit " + peer) == "PERMIT", "Right denied")
        print(
            "Split introduction requested. Check both security levels and key events."
        )


if __name__ == "__main__":
    join()
