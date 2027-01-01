# Experiment 5 · 5A1 installed on the right

## Hardware · 1 January 2027

The hardware pin matched 4B4 before software UF2 entry. While the Mac was
locked, loginwindow ejected the drive repeatedly. After unlock, the same
bootloader session mounted. The install and the later 5A1 UF2 reinstall
both passed the port, volume, INFO_UF2.TXT and image checks. Finder gave
−36 at volume disappearance both times. The pinned 5A1 CDC endpoint
returned with valid sensor scans after each copy. See [installation](results/5a1/installation.txt)
and [warm restart](results/5a1/warm.txt). No flash readback, left or spare operations.

The user paired Corne TPS43 E5 on macOS 27.2.1. The [native driver](results/5a1/driver.txt)
and keyboard share one BLE location. The [encrypted HID link](results/5a1/paired.txt)
negotiated ATT MTU 247 and interval 12 × 1.25 ms = 15 ms. A warm restart
restored [all four interfaces](results/5a1/reconnected-driver.txt) before the serial
client reopened, with [touch subscribed and disarmed](results/5a1/reconnected.txt).
System Settings showed tap to click, pinch and rotation enabled,
three-finger horizontal Spaces swipes and natural scrolling off. No
settings were changed. The displayed battery percentage is synthetic.

## Offline evidence

- Local baseline 6aa9174 built both stock shields first. [Baseline](BASELINE.md)
  and [sources.lock](sources.lock) record the clean upstream resolution.
- 5A1 implementation 38171f5. See [build commands](README.md) and
  [offline results](results/offline.txt). macOS arm64, Python 3.12.15, CMake
  4.4.3, west 1.5.0, SDK 0.17.0, DTC 1.7.2. Upstream ZMK main
  603bc3c75759ae59ead26d7e772f91157833a2e8 with the scoped local patch.
  Zephyr 10ba6d0cb38bc3d258775d27982f707599320085.
  Target nice_nano@2.0.0/nrf52840/zmk, corne_right, upstream corne.keymap.
  The build warns about deprecated KSCAN and an empty scanner library with
  the physical scanner disabled. The exact physical PCB revision is unconfirmed.
- Repeated local builds produced identical build/right/zephyr/zmk.uf2 bytes.
  SHA-256 9c126265a3d383e30c4942aca472a1dfaa3f9a7aa1ce91bd210c0c8513873deb.
  Link usage 207944 bytes flash, 87500 bytes RAM. Actual UF2 0x26000–0x58CFF,
  final affected page ends at 0x58FFF. Runtime NVS 0x80000–0x83FFF lies
  within the original application area previously documented empty by the
  capture lab. Original settings and bonds at 0xEC000–0xF3FFF, S140/MBR
  below 0x26000 and bootloader from 0xF4000 are excluded. No UF2 settings
  payload. The check covers the linked flash area table, ELF, binary, UF2,
  USB descriptor, sensor profile, BLE references and permissions.
- Both linked recovery handlers passed in Cortex-M emulation with armed=0
  and armed=1. Replies with CRC preceded 250 ms and GPREGRET index 0
  writes of 0x00 for restart and 0x57 for bootloader, then SYS_REBOOT_WARM.
  Both were subsequently verified on the right.
  Simulated I²C and BLE tests include stale cancellation, recovery,
  malformed identity, transient failures, MTU, partial lifts, held-contact
  gating, endpoint loss, end sequence and overflow. Host sanitizer tests
  passed. The AppKit probe compiled.

## Subsequent tests

All experimental images and reduced probes must keep independent USB CDC
restart and direct UF2 entry. ZMK owns USB initialization. Keep recovery
available without BLE, sensor, viewer, matrix, keymap or input. Verify the
linked handlers and application bounds before each install, then test both
paths on the confirmed right and record the results. Use software routinely.
The right switch is unreliable. Never operate on the left or spare.
See [controls and checks](README.md).


## Real contact trial

The test window was foreground with the pointer inside. Arming first selected
BLE and sent a fresh all-up report. Before arming, the board had already
counted three downs and three lifts with zero submissions. At the end of
the first trial the board reported 118 downs, 118 lifts, zero cancellations,
faults or dropped frames and 6911 submitted notifications. A further idle
notification was counted by the time disarm completed. Subsequent touches
increased the sensor totals while submissions held at 6912.

[AppKit counts](results/5a1/gestures.txt) cover pointer motion, 16 mouse
down/up pairs, precise scrolling in both directions, magnification and
rotation in both directions. Pointer events are sampled as a running total.
AppKit observes all input delivered to the focused view and cannot identify
the physical source by itself. [CDC snapshots](results/5a1/partial.txt)
show two contacts at 123492 ms, one at 124978 ms and zero at 126216 ms,
plus 2→1→2 around 151486 ms. The counters cannot distinguish a physical
merge from a brief lift. No contact coordinates, device identifiers or bonds
are in these records.

The user said the first test felt mostly nice and that zoom was a bit
hard to trigger. Positive and negative magnification were observed, which
does not establish how many attempts succeeded. Tuning was held constant.

## Spaces and held contacts

[Initial Spaces sequence](results/5a1/spaces.txt) starts with window B
entering full screen. Exclude the setup change at 28483.58919. A appeared
without becoming active and disappeared twice, from 28510.66089 to
28512.71095 and from 28514.21093 to 28516.13556. Those 2.050 and 1.925 s
reveals had no active Space notification. macOS then switched from B
to A at 28517.81122 and back to B at 28518.71201. Additional activity
after that first round trip is outside the excerpt. CDC sampled three
contacts and recorded 154 downs and 154 lifts through the end of this
trial, with zero sensor faults, cancellations or dropped frames.

In two focused trials, hold.py explicitly disarmed the pad while a
finger was present, forcing a real disconnect. The user held the finger
through the encrypted reconnection and re-arm. No input submissions
advanced while gated. The first all-up measurement allowed one new empty
report, followed by pointer motion on fresh contact. No click events were
observed in the probe during either hold trial.

| Trial | Time between disconnected and subscribed samples | Re-armed hold check | Submitted count until release |
| --- | --- | --- | --- |
| [First](results/5a1/hold.txt) | 881 ms | 4.019 s | 8882 |
| [Repeat](results/5a1/hold-repeat.txt) | 2884 ms | 8.033 s | 9530 |

These are sampled firmware times and include polling uncertainty. Each
reconnection initially showed a 30 ms interval, settled to 15 ms, and
kept MTU 247. The first hold used a four-second check. The current
hold.py uses eight seconds. This tests deliberate teardown, not a physical
sensor failure. No real stale or palm CANCEL was generated. Linked tests
exercise those paths with mocked time and peripherals.

The board was seen at mode 4 after reconnect before finger input, then
mode 0 with contact and mode 2 after release. The sensor can retain an
idle stage across a controller reset. No wake latency can be inferred.
USB supplied power throughout. Battery operation was skipped because power
availability is unconfirmed. Test the matrix, split central, keyboard overlap,
Windows, OS shortcut and USB touch separately in later phases.

## Zoom and free practice

[Zoom trial](results/5a1/zoom.txt) used six alternating prompts. The probe
saw 11 magnification beginnings and 10 endings during this part of the
session. Four windows had some matching direction events and two had no
magnification. Extra contacts occurred between prompts, multiple windows
had both signs, and disarm overlapped another contact. These are not six
isolated attempts. Do not infer a hit rate or onset latency. Three drops
were counted with zero reported sensor faults. The link reconnected after
disarm interrupted contact. The current zoom.py adds checks for mixed
contacts and waits for clear between prompts. Those additions have only
been checked offline. The user reported it felt a little better, with
no change to the firmware or settings.

At the user's request the foreground probe was reopened for untimed free
practice. At uptime 569837 ms, armed=1, sync=1, MTU 247, interval 12,
security 2, 199 downs and lifts, 11515 submissions and three drops.
**Touch remains active outside the probe.** Confirm live status before
further work. Disarm before battery work or updates. No cable-free test yet.

## Adding a finger during pointer motion · 5A1

The user reports that the built-in trackpad can switch from pointer motion
to a two-finger gesture, whereas the TPS43 often continues pointing. We
reproduced this for vertical scrolling. The earlier zoom experiment did
not isolate a staggered pinch.

- [First comparison](results/5a1/staggered.txt). After 3.16, 0.90 and
  0.99 seconds of one-finger tracking, the board saw two contacts for
  3.22, 2.17 and 2.11 seconds respectively. The probe continued receiving
  pointer motion and no nonzero vertical scroll in those intervals.
  The drop counter did not change during them. Two simultaneous starts
  produced 115 and 74 precise vertical scroll events. One interval with
  a single one-finger sample had neither result and is inconclusive.
- [Closer pair](results/5a1/close.txt). A temporary, local, read-only
  MultitouchSupport observer used the external family 129 device with
  the reported 150 × 90 mm dimensions. In the 2.42 s interval it observed
  an active finger plus a new one, then two active contacts with distinct
  stable IDs, finger types 2 and 3 and the same hand. Median apparent
  spacing was about 60 mm and the probe still received pointer motion.
  In the next trial both contacts started together, with about 65 mm
  median spacing, and the probe received 99 scroll events. These are
  virtual distances. This weakens a spacing-only explanation. It does not
  establish which macOS recognition heuristic is responsible.
- The close trials included 37 and 61 software drops respectively.
  The link also lost security and subscription after motion and returned
  to encrypted, subscribed and synchronized state. This merits separate
  investigation. A local submission does not establish delivery.
- tests/live.c reproduces a moving contact followed by a new finger in
  the encoder. The new down is protected from coalescing. The original
  ID continues, the new contact gets a distinct ID and both stay active.
  This checks the transmitted format, not how macOS classifies the gesture.
  The current slot-based type assignment also maps hardware slot 4 to
  type 6 (palm). The failing observed pair used types 2 and 3.
  Do not infer that fixing slot 4 alone resolves the transition.

To repeat, keep the app focused and the pointer inside. Run
`python probe/staggered.py build/new-trial.log --seconds 60` from the
repository root in the activated environment. It only reads status and the
probe's own events. The comparison excludes sync loss, samples with gaps
over 100 ms and view changes, and ignores the first 80 ms of scrolling
and first 250 ms of pointer samples to reduce boundary effects. The probe
samples pointer totals every 250 ms. Local logs remain ignored. No image
or setting changed during this investigation. Free practice remains armed.

## Built-in trackpad comparison · 5A1

[Host-side results](results/5a1/native-comparison.txt) from a two-minute
coordinated test on macOS 27.2.1. The probe received ordinary AppKit
events while a separate local process observed MultitouchSupport callbacks
for the built-in pad and the sole matching external device. This is a
private, version-dependent framework. The data are downstream of the
drivers, not raw hardware packets. No firmware, BLE identity or settings
changed. The comparison logger exited and free practice remained armed.

The analyzer selects pairs with stable active IDs for at least 180 ms
and one active contact within the preceding 150 ms. It counts empty
callbacks, active-state loss, changes of ID and callback sequence gaps
from that single contact through the pair. It treats states 3 and 4 as
active. One uninterrupted first finger can participate in several pair
intervals. The seven MacBook intervals come from two longer contact
sequences. All three TPS43 intervals share one continuous first contact.
These are descriptive observations, not independent success-rate trials.

- Seven built-in intervals scrolled, all without blank callbacks, sequence
  gaps, loss or replacement of the first active contact. The new contact
  appeared in state 1 before state 3, sometimes through state 2. In two
  windows only the arriving contact briefly stopped and restarted.
- The three staggered TPS43 intervals also kept the initial contact
  throughout with no gap or blank callback. All three moved the pointer
  without scrolling. The new contact went directly to state 3 then 4.
  A subsequent simultaneous two-finger start on the TPS43 scrolled.
- The reported first/new type fields settled at 3/2 on the built-in pad
  and 2/3 on TPS43. The incoming size varied on the built-in pad and was
  fixed at 0.918 on TPS43. Median separations per pair were 16.4–35.1 mm
  and 66.7–73.1 mm respectively, derived from normalized distances and
  reported dimensions (124.8 × 76.8 and 150 × 90 mm). Even the wider
  built-in attempt did not match TPS43 virtual spacing. The comparison
  cannot isolate a cause. Do not synthesize a blank frame. A useful
  next control is to match apparent spacing and landing order before
  varying the second contact's onset alone. Pinch remains untested in
  this comparison.
