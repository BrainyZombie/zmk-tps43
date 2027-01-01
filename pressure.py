"""Single-stage click experiment. No synthetic input. Only --live uses USB."""

import argparse
import csv
import struct
import time
from collections import Counter, deque
from dataclasses import astuple, dataclass, fields
from pathlib import Path
from queue import Empty, SimpleQueue
from threading import Event, Thread

from control import exchange, opened, require
from control import fields as status
from image_config import LEFT, ROOT, VARIANT

RECORD = struct.Struct("<IIIHHHBB")
MASK = 0xFFFFFFFF
# Prompts are intended actions, not measured ground truth.
STEPS = [
    (3, "ready", "Get ready  ·  fingers off"),
    (7, "move", "Point normally  ·  include turns and pauses"),
    (2, "clear", "Lift all fingers"),
    (8, "single", "Aim for three single clicks  ·  keep contact between clicks"),
    (2, "clear", "Lift all fingers"),
    (8, "drag", "Aim for one drag  ·  release and keep moving"),
    (2, "clear", "Lift all fingers"),
    (8, "double", "Aim for two double-clicks  ·  keep contact between clicks"),
    (2, "clear", "Lift all fingers"),
    (6, "multi", "Scroll with two fingers  ·  no clicks intended"),
    (2, "finish", "Lift all fingers"),
]


def prompt(seconds, free=False):
    if free and seconds < 60:
        return "free", "Explore at your own pace", 60 - seconds
    for duration, label, text in STEPS:
        if seconds < duration:
            return label, text, duration - seconds
        seconds -= duration
    return "done", "Trial complete", 0


@dataclass(frozen=True)
class Sample:
    seq: int
    us: int
    ident: int
    x: int
    y: int
    strength: int
    area: int
    flags: int

    @property
    def count(self):
        return self.flags & 7

    def validate(self):
        require(self.count <= 4 and (self.flags >> 3 & 15) <= 12, "Bad sensor flags")
        if self.count == 1:
            require(
                self.ident and self.strength and self.x <= 1024 and self.y <= 1024,
                "Invalid single contact",
            )
        else:
            require(not any(astuple(self)[2:7]), "Unexpected contact data")
        return self


def decode(line):
    require(line.startswith("P"), f"Pressure poll failed ({line[:32]})")
    data = bytes.fromhex(line[1:])
    require(len(data) <= 8 * RECORD.size and len(data) % RECORD.size == 0, "Bad batch")
    return [Sample(*values).validate() for values in RECORD.iter_unpack(data)]


class Preview:
    """Relative signal heuristic. Only the chart uses the predicted button."""

    def __init__(self, rise):
        require(0 < rise < 1000, "Choose a positive rise below 1000%")
        self.rise = rise / 100
        self.prev = None
        self.blocked = True
        self.reset()

    def reset(self):
        self.landing = deque()
        self.travel = deque()
        self.base = self.gain = self.age = self.dwell = 0
        self.down = self.drag = False
        self.origin = self.last_click = None

    def step(self, s):
        old, self.prev = self.prev, s
        dt = (s.us - old.us) & MASK if old else 0
        lost = s.seq != ((old.seq + 1) & MASK if old else 0)
        changed = old and old.count == 1 and s.count == 1 and old.ident != s.ident
        stale = old and old.count == 1 and dt >= 50000
        if lost or changed or stale or s.flags >> 3 or s.count > 1:
            self.blocked = True
            self.reset()
            return "gap" if lost or stale else "cancel"
        if not s.count:
            event = "lift" if self.down else ""
            self.blocked = False
            self.reset()
            return event
        if self.blocked:
            return ""
        # Fast pointing changes fingertip geometry. Reacquire the local
        # baseline after travel, but never suppress motion under a held press.
        self.travel.append(s)
        while (s.us - self.travel[0].us) & MASK > 75000:
            self.travel.popleft()
        if not self.down and any(
            (s.x - p.x) ** 2 + (s.y - p.y) ** 2 > 30**2 for p in self.travel
        ):
            self.base = 0
            self.landing.clear()
            self.dwell = 0
            self.last_click = None
            return ""
        if not self.base:
            # An initial ramp can be much larger than an intended click. Only
            # arm after an actual plateau, regardless of landing duration.
            while self.landing and (s.us - self.landing[0].us) & MASK > 120000:
                self.landing.popleft()
            self.landing.append(s)
            if (s.us - self.landing[0].us) & MASK >= 90000:
                values = [p.strength for p in self.landing]
                if max(values) <= min(values) * 1.045:
                    self.base = sum(values) / len(values)
                    self.landing.clear()
            return ""
        self.age += dt
        self.gain = s.strength / self.base - 1
        if self.down:
            x, y = self.origin
            if not self.drag and (s.x - x) ** 2 + (s.y - y) ** 2 > 32**2:
                self.drag = True
                self.last_click = None
                return "drag"
            crossed = self.gain <= self.rise * 0.45
        else:
            crossed = self.gain >= self.rise
            if self.gain < self.rise * 0.45:
                # Follow a relaxed finger faster than a rising signal.
                tau = 90000 if self.gain < 0 else 500000
                self.base += (s.strength - self.base) * min(dt / tau, 0.3)
        if not crossed:
            self.dwell = 0
            return ""
        if not self.dwell:
            self.dwell = self.age
        if self.age - self.dwell < 14000:
            return ""
        self.dwell = 0
        if not self.down:
            self.origin = (s.x, s.y)
            self.down = True
            self.pressed = s.us
            return "down"
        self.down = False
        if self.drag or (s.us - self.pressed) & MASK > 450000:
            self.drag = False
            self.last_click = None
            return "up"
        if self.last_click:
            t, x, y = self.last_click
            if (s.us - t) & MASK <= 400000 and (s.x - x) ** 2 + (s.y - y) ** 2 <= 32**2:
                self.last_click = None
                return "double"
        self.last_click = s.us, s.x, s.y
        return "click"


COLUMNS = [f.name for f in fields(Sample)]


def replay(path):
    with path.open(newline="") as stream:
        for row in csv.DictReader(stream):
            yield row["trial"], Sample(*(int(row[k]) for k in COLUMNS)).validate()


def summarize(rows, rise):
    detector = Preview(rise)
    totals = {}
    for label, sample in rows:
        event = detector.step(sample)
        counts = totals.setdefault(label, Counter())
        counts["samples"] += 1
        if event:
            counts[event] += 1
    return totals


def capture(stop, send, rise, free=False):
    """Keep serial I/O off the UI thread. Restore only a previously armed USB route."""
    require(
        not LEFT and VARIANT == "press1", "Select TPS43_PRESSURE=1 and TPS43_IMAGE=6BR"
    )
    with opened() as (port, _):
        before = status(exchange(port, "status"))
        require(
            before["usb"]
            and before["feature"]
            and before["sync"]
            and before["armed"]
            and not before["contacts"]
            and not before["err"]
            and before["age"] < 500,
            "Need a clear, synced, armed USB touch surface",
        )
        if stop.is_set():
            return
        folder = ROOT / "build/press1/trials"
        folder.mkdir(exist_ok=True, parents=True, mode=0o700)
        path = folder / time.strftime("trial-%Y%m%d-%H%M%S.csv")
        with path.open("x", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(["trial", *COLUMNS, "rise_pct", "base", "event"])
            detector = Preview(rise)
            try:
                require(exchange(port, "disarm") == "DISARM", "Disarm failed")
                require(exchange(port, "pressure-start") == "P", "Capture refused")
                started = None
                last = time.monotonic()
                while not stop.is_set():
                    batch = decode(exchange(port, "pressure"))
                    now = time.monotonic()
                    require(now - last < 0.6, "Sensor or host stalled")
                    if not batch:
                        stop.wait(0.006)
                        continue
                    last = now
                    if started is None:
                        started = batch[0].us
                    for s in batch:
                        elapsed = ((s.us - started) & MASK) / 1e6
                        label, title, left = prompt(elapsed, free)
                        if label == "done":
                            return path
                        event = detector.step(s)
                        writer.writerow(
                            [label, *astuple(s), rise, round(detector.base, 1), event]
                        )
                        send(
                            (
                                elapsed,
                                title,
                                left,
                                s,
                                detector.base,
                                detector.down,
                                detector.drag,
                                detector.blocked,
                                event,
                            )
                        )
                    stream.flush()
                return path
            finally:
                require(
                    exchange(port, "arm-usb") == "ARM requested",
                    "USB touch restore refused. Check USB and arm-usb.",
                )
                deadline = time.monotonic() + 3
                while time.monotonic() < deadline:
                    state = status(exchange(port, "status"))
                    if state["armed"] and state["sync"] and state["usb"]:
                        break
                    time.sleep(0.08)
                else:
                    raise RuntimeError(
                        "USB rearm not confirmed. Lift fingers and check status."
                    )


def viewer(rise, free=False):
    import tkinter as tk

    root = tk.Tk()
    root.title("TPS43  ·  Free practice" if free else "TPS43  ·  Click calibration")
    root.minsize(900, 580)
    root.geometry("900x580")
    bg, ink, muted = "#101922", "#f0f6f8", "#9cabbc"
    mint, gold, sky = "#58e0b7", "#ffca74", "#7dbfff"
    root.configure(bg=bg)
    messages = SimpleQueue()
    stop = Event()
    history = deque()
    running = closing = False
    counts = Counter()
    latest = ""
    counts_by_task = {}

    def label(parent, text, size, color=ink, **kwargs):
        w = tk.Label(
            parent,
            text=text,
            font=("Helvetica Neue", size),
            fg=color,
            bg=bg,
            anchor="w",
            justify="left",
        )
        w.pack(**kwargs)
        return w

    body = tk.Frame(root, bg=bg)
    body.pack(fill="both", expand=True, padx=32, pady=26)
    label(
        body,
        "TPS43    /    SINGLE-STAGE CLICK                                      PREVIEW ONLY",
        13,
        mint,
        fill="x",
    )
    title = label(
        body,
        "Explore at your own pace" if free else "Measure your normal touch first",
        27,
        fill="x",
        pady=(12, 3),
    )
    detail = label(
        body,
        "Up to 60 seconds   ·   Space starts and stops. Watch the button state and use a comfortable touch."
        if free
        else "50 seconds   ·   Point, click, drag, double-click and scroll. Use a comfortable touch.",
        15,
        muted,
        fill="x",
    )
    chart = tk.Canvas(body, bg="#162432", height=240, highlightthickness=0)
    chart.pack(fill="both", expand=True, pady=(22, 10))
    metric = label(
        body, "Raw strength    —          Area    —          Button    —", 17, fill="x"
    )
    summary = label(
        body,
        "Predictions stay in this window. No mouse clicks will be sent.",
        14,
        muted,
        fill="x",
        pady=(5, 14),
    )
    controls = tk.Frame(body, bg=bg)
    controls.pack(fill="x")
    button = tk.Button(
        controls, text="Start trial   ␣", font=("Helvetica Neue", 16), width=16
    )
    button.pack(side="left")
    hint = label(
        controls,
        "Start with fingers off the pad. Touch pauses only during capture.",
        14,
        muted,
        side="left",
        padx=16,
    )

    def draw():
        chart.delete("all")
        w, h = chart.winfo_width(), chart.winfo_height()
        if w < 100:
            return
        end = max(6, history[-1][0] if history else 0)
        top = max(
            [3000]
            + [max(s.strength, base * (1 + rise / 100)) for _, s, base, _ in history]
        )
        top = int(top / 500 + 1) * 500

        def note(x, y, text, color, anchor="w"):
            chart.create_text(
                x, y, text=text, fill=color, anchor=anchor, font=("Menlo", 12)
            )

        note(16, 19, "● Strength", mint)
        note(148, 19, f"– Down  +{rise:g}%", gold)
        note(297, 19, f"– Up  +{rise * 0.45:g}%", sky)
        note(w - 16, 19, "6 seconds", muted, "e")

        def y(v):
            return h - 25 - (h - 68) * v / top

        for v in (0, top // 2, top):
            chart.create_line(60, y(v), w - 15, y(v), fill="#2a3b4d")
            note(50, y(v), str(v), muted, "e")
        if not history:
            note(w / 2, h / 2 + 28, "Waiting for a trial", muted, "center")
        curves = [[], [], []]

        def flush():
            for coords, color in zip(curves, (mint, gold, sky)):
                if len(coords) >= 4:
                    chart.create_line(
                        *coords, fill=color, width=2 if color == mint else 1
                    )
                coords.clear()

        for t, s, base, down in history:
            if s.count != 1 or s.flags >> 3:
                flush()
                continue
            x = w - 15 - (end - t) * (w - 75) / 6
            if down:
                chart.create_line(x - 1, h - 13, x + 1, h - 13, width=5, fill=gold)
            curves[0].extend((x, y(s.strength)))
            if base:
                curves[1].extend((x, y(base * (1 + rise / 100))))
                curves[2].extend((x, y(base * (1 + rise * 0.0045))))
        flush()

    def worker():
        try:
            path = capture(stop, messages.put, rise, free)
            messages.put(("end", path))
        except Exception as exc:  # noqa: BLE001 - report worker failures to the UI
            messages.put(("error", str(exc)))

    def toggle(*_):
        nonlocal running, latest
        if running:
            stop.set()
            button.configure(state="disabled")
            hint.configure(text="Restoring USB touch…")
            return
        stop.clear()
        history.clear()
        counts.clear()
        counts_by_task.clear()
        latest = ""
        running = True
        title.configure(text="Checking the right controller…")
        detail.configure(text="Keep fingers off the surface until capture starts.")
        button.configure(text="Stop trial")
        hint.configure(text="Space stops early and restores USB touch.")
        Thread(target=worker).start()

    def close():
        nonlocal closing
        if running:
            closing = True
            toggle()
        else:
            root.destroy()

    def update():
        nonlocal running, latest
        dirty = False
        while True:
            try:
                item = messages.get_nowait()
            except Empty:
                break
            if item[0] in ("end", "error"):
                running = False
                if closing:
                    root.destroy()
                    return
                ok = item[0] == "end"
                title.configure(
                    text=("Trial stopped" if stop.is_set() else "Trial complete")
                    if ok
                    else "Trial interrupted"
                )
                detail.configure(
                    text=(
                        f"USB touch restored   ·   Saved {item[1].name}"
                        if item[1]
                        else "Stopped"
                    )
                    if ok
                    else item[1],
                    wraplength=760,
                )
                button.configure(text="Start again", state="normal")
                hint.configure(text="Space starts a fresh trial.")
                if ok:
                    metric.configure(
                        text="Predicted downs   ·   "
                        + "     ".join(f"{k}  {v}" for k, v in counts_by_task.items()),
                        fg=ink,
                    )
                continue
            t, text, left, s, base, down, drag, blocked, event = item
            history.append((t, s, base, down))
            while history[0][0] < t - 6:
                history.popleft()
            task = prompt(t, free)[0]
            if task in ("free", "move", "single", "drag", "double", "multi"):
                counts_by_task[task] = counts_by_task.get(task, 0) + int(
                    event == "down"
                )
            if event:
                counts[event] += 1
                latest = event
            dirty = True
        if dirty:
            draw()
            if running:
                state = (
                    "LIFT TO RESET"
                    if blocked
                    else "DRAG"
                    if drag
                    else "DOWN"
                    if down
                    else "SETTLING"
                    if s.count and not base
                    else "UP"
                )
                title.configure(
                    text=f"Button   {state}" if free else text,
                    fg=gold if free and down else ink,
                )
                detail.configure(
                    text=(
                        f"{left:.1f} s left     ·     Space to finish     ·     Last event  {latest or '—'}"
                        if free
                        else f"{left:.1f} s left in this step     ·     {t:.1f} / 50 s     ·     Last event  {latest or '—'}"
                    )
                )
                metric.configure(
                    text=f"Strength   {s.strength}        Area   {s.area}        Contacts   {s.count}        {state}",
                    fg=gold if down else ink,
                )
                summary.configure(
                    text="     ".join(
                        f"{k.title()}  {counts[k]}"
                        for k in ("down", "click", "drag", "double", "cancel", "gap")
                    )
                )
        root.after(33, update)

    chart.bind("<Configure>", lambda _: draw())
    root.bind("<space>", lambda _: (toggle(), "break")[1])
    root.protocol("WM_DELETE_WINDOW", close)
    button.configure(command=toggle)
    update()
    root.mainloop()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--live", action="store_true", help="Wait for Space to start")
    source.add_argument("--replay", type=Path, help="Summarize a saved trial offline")
    parser.add_argument(
        "--rise", type=float, default=15, help="Provisional signal rise in percent"
    )
    parser.add_argument(
        "--free", action="store_true", help="Explore without timed prompts"
    )
    args = parser.parse_args()
    Preview(args.rise)
    if args.live:
        viewer(args.rise, args.free)
    else:
        for task, totals in summarize(replay(args.replay), args.rise).items():
            print(task, dict(totals))
