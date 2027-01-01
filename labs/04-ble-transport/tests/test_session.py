"""Exercise the reader with both installed and candidate CDC handshakes."""

import contextlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
import zlib
from pathlib import Path
from unittest.mock import patch

from test_host import frame

import live
from settings import DEFAULT_PROFILE


class MockPort:
    def __init__(self, version):
        self.lab_version = version
        self.requests = []

    def write(self, command):
        self.requests.append(command)
        return len(command)

    def read_until(self, *_):
        p = DEFAULT_PROFILE
        reply = (
            f"READY 00000036 {p.touch_bytes().hex()} {p.follow} {p.idle_bytes().hex()}"
        )
        if self.lab_version in ("TPS43/4B5", "TPS43/4B6"):
            reply += f" {p.speed}"
        data = reply.encode()
        return data + b" %08x\n" % zlib.crc32(data)


class SessionTests(unittest.TestCase):
    def test_full_and_preset_sessions(self):
        for version, verb in (
            ("TPS43/4B4", "start"),
            ("TPS43/4B5", "preset"),
            ("TPS43/4B6", "preset"),
        ):
            with self.subTest(version=version), tempfile.TemporaryDirectory() as root:
                port = MockPort(version)
                messages = io.StringIO()
                inputs = [("usb", 1000000, frame(1)), "tick", [3]]
                with (
                    patch("stream.secrets.randbelow", return_value=53),
                    patch("live.inputs", return_value=inputs),
                    patch("live.wait_ready"),
                    patch("live.Path", return_value=Path(root) / "trial.json"),
                    contextlib.redirect_stdout(messages),
                ):
                    config = live.session(port, DEFAULT_PROFILE, 0, 0)
                self.assertEqual(config, (DEFAULT_PROFILE, -1, 0))
                self.assertTrue(port.requests[0].startswith(f"lab4 {verb} ".encode()))
                rows = [json.loads(line) for line in messages.getvalue().splitlines()]
                self.assertEqual(rows[0]["profile"], DEFAULT_PROFILE.values())
                self.assertEqual(rows[1]["seq"], 1)
                summary = json.loads((Path(root) / "trial.json").read_text())
                self.assertEqual(summary["firmware"], version)
                self.assertEqual(
                    summary["idle_schedule"], DEFAULT_PROFILE.idle_record()
                )
                self.assertNotIn("points", summary)

    def test_recovery_client_has_no_dependency_on_tuning(self):
        subprocess.run(
            [
                sys.executable,
                "-c",
                "import sys; sys.modules['settings']=None; import capture",
            ],
            check=True,
        )

    def test_offline_heartbeat_and_stop(self):
        port = MockPort("TPS43/4B6")
        with patch("live.select.select", side_effect=[([], [], []), ([port], [], [])]):
            live.wait_ready(port)
        self.assertEqual(port.requests, [b"lab4 ping\n"])
        with (
            patch("live.sys.stdin") as stdin,
            patch("live.select.select", return_value=([stdin], [], [])),
        ):
            stdin.buffer.readline.return_value = b"[3]\n"
            with self.assertRaisesRegex(ValueError, "setup stopped"):
                live.wait_ready(port)
