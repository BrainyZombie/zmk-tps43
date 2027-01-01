"""Typed settings shared by the CDC client, viewer and offline checks.

Only the web bridge and legacy preference files use positional lists. The sensor
uses 20-second LP1 units and a speed selector. Keep these conversions here.
"""

import json
from dataclasses import asdict, dataclass
from pathlib import Path

from wire import require

ROOT = Path(__file__).resolve().parent
PREFERENCES = ROOT / ".local/preferred-profile.json"
PROFILE_CONF = ROOT / "firmware/tps43.conf"
BUS_KHZ = (100, 250, 390)


@dataclass(frozen=True)
class Profile:
    bus_khz: int
    active_ms: int
    split: int
    filter: int
    touch_set: int
    touch_clear: int
    palm: int
    follow: int
    idle_ms: int
    lp1_ms: int
    lp2_ms: int
    idle_seconds: int
    lp1_seconds: int

    def __post_init__(self):
        require(all(type(i) is int for i in self.values()), "Expected integer settings")
        require(
            self.bus_khz in BUS_KHZ and 5 <= self.active_ms <= 20,
            "Invalid acquisition settings",
        )
        require(
            0 <= self.split <= 12 and 8 <= self.filter <= 11, "Invalid split or filter"
        )
        require(
            8 <= self.touch_set <= 32 and 1 <= self.touch_clear < self.touch_set,
            "Release threshold must be below touch threshold",
        )
        require(8 <= self.palm <= 64, "Invalid palm threshold")
        require(
            self.follow in (0, 1)
            and all(
                10 <= ms <= 250 and ms % 5 == 0
                for ms in (self.idle_ms, self.lp1_ms, self.lp2_ms)
            )
            and 1 <= self.idle_seconds <= 240
            and 20 <= self.lp1_seconds <= 1200
            and self.lp1_seconds % 20 == 0,
            "Invalid idle schedule",
        )

    def touch(self):
        return [
            self.bus_khz,
            self.active_ms,
            self.split,
            self.filter,
            self.touch_set,
            self.touch_clear,
            self.palm,
        ]

    def idle(self):
        return [
            self.follow,
            self.idle_ms,
            self.lp1_ms,
            self.lp2_ms,
            self.idle_seconds,
            self.lp1_seconds,
        ]

    def values(self):
        return self.touch() + self.idle()

    @property
    def speed(self):
        return BUS_KHZ.index(self.bus_khz)

    def touch_bytes(self):
        return bytes(self.touch()[1:])

    def idle_bytes(self):
        return bytes(
            [
                self.idle_ms,
                self.lp1_ms,
                self.lp2_ms,
                self.idle_seconds,
                self.lp1_seconds // 20,
            ]
        )

    def encode(self):
        return bytes([self.speed, self.follow]) + self.touch_bytes() + self.idle_bytes()

    def idle_record(self):
        return dict(
            zip(
                ("follow", "idle_ms", "lp1_ms", "lp2_ms", "idle_s", "lp1_s"),
                self.idle(),
                strict=True,
            )
        )

    @classmethod
    def from_values(cls, values):
        require(
            isinstance(values, list) and len(values) == 13, "Expected 13 profile values"
        )
        return cls(*values)

    @classmethod
    def from_conf(cls, path=PROFILE_CONF):
        # This small fragment is deliberately limited to explicit profile fields.
        # The ARM test compares the result with Zephyr's actual linked defaults.
        fields = {}
        for line in path.read_text().splitlines():
            if line.startswith("CONFIG_TPS43_"):
                name, value = line.removeprefix("CONFIG_TPS43_").split("=", 1)
                fields[name.lower()] = (
                    int(value == "y") if value in ("y", "n") else int(value)
                )
        return cls(**fields)

    def save(self, path=PREFERENCES):
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(asdict(self), indent=2) + "\n")
        tmp.replace(path)


DEFAULT_PROFILE = Profile.from_conf()


def favorite(path=PREFERENCES):
    try:
        saved = json.loads(path.read_text())
        if isinstance(saved, dict):
            return Profile(**saved)
        if isinstance(saved, list) and len(saved) == 7:
            saved += DEFAULT_PROFILE.idle()
        return Profile.from_values(saved)
    except (ValueError, TypeError, OSError):
        return None
