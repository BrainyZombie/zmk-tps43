"""Estimate two-to-one transitions using only short-lived sensor state."""

from collections import deque
from math import hypot
from statistics import median


class Separation:
    def __init__(self):
        self.samples = {"X": [], "Y": []}
        self.reset()

    def reset(self):
        self.axis = None
        self.far = 0
        self.tail = deque(maxlen=3)
        self.single = 0
        self.reopened = []
        self.last = None
        self.state = "Start with two fingers spread apart"

    def summary(self):
        return dict(
            state=self.state,
            **{
                key: {
                    "n": len(values),
                    "median": round(median(values), 1) if values else None,
                    "last": values[-1] if values else None,
                }
                for key, values in self.samples.items()
            },
        )

    def update(self, row):
        t = row["us"]
        if (
            row["error"]
            or row["lost"]
            or (self.last is not None and ((t - self.last) & 0xFFFFFFFF) > 75000)
        ):
            self.reset()
            return
        self.last = t
        points = row["points"]
        if len(points) == 1 and self.axis:
            if self.reopened:
                self.reopened = []
            if len(self.tail) != 3 or self.far < 40 or self.far - median(self.tail) < 4:
                self.reset()
                return
            self.single += 1
            self.state = "Separate again without lifting"
            if self.single > 350:
                self.reset()
            return
        if len(points) != 2:
            self.reset()
            return
        a, b = points
        dx, dy = abs(a[3] - b[3]), abs(a[4] - b[4])
        axis = "X" if dx > 2.5 * dy else "Y" if dy > 2.5 * dx else None
        if not axis:
            self.reset()
            self.state = "Align the dots on one axis"
            return
        dist = 100 * hypot(dx, dy) / 1024
        if axis != self.axis:
            self.reset()
            self.axis = axis
        if self.single >= 3:
            self.reopened.append(dist)
            if len(self.reopened) < 4:
                self.state = "Hold both fingers down"
                return
            self.samples[axis].append(round(median(self.tail), 1))
            self.samples[axis] = self.samples[axis][-20:]
            self.reset()
            self.axis = axis
        self.single = 0
        self.far = max(self.far, dist)
        self.tail.append(dist)
        self.state = (
            "Spread a little farther"
            if self.far < 40
            else "Slowly bring the dots together"
        )
