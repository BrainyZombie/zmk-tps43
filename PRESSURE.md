# TPS43 single-stage click calibration

The previous right press1 firmware adds a diagnostic to mac2.
The installed daily right has no capture interface. Normal USB and
BLE touch reports are unchanged. The preview runs locally on the Mac. It
never sends button events, key events or gestures. The sensor measures
capacitive strength and channel count. Any relationship to intentional
presses must be checked with the user's own movements.

## Decision after free practice

**Keep pressure clicks off.** The user found that changing the contact
patch dominated the small change from an intended press. Three local trials
captured 4,337, 962 and 6,315 records with continuous sequence numbers.
They were exploratory and have no independently labeled press times.
The first two used the initial preview. The last used a stable baseline.
Normal USB touch was verified armed and synced afterward with zero
faults, drops and key failures.

In the last trial the channel count changed from 2 to 3 around 28.325 s
while strength changed only from 2014 to 2016 in 9 ms. Dividing strength
by area would introduce a spurious step from 1007 to 672. At other times
the channel count remained at 3 while median strength changed from 2239
(2.85–3.15 s) to 2751 (4–4.5 s). Channel count is too coarse to measure the
actual footprint. No calibrated force can be recovered from these trials.

The live preview predicted 17 downs in the last trial. An offline revision
blocked new downs during fast travel and predicted four, including three
sustained intervals with release during one continuous contact. There is no
evidence these correspond to intended presses. Neither the original counts
nor their reduction demonstrate click accuracy. Double-click detection has
only synthetic coverage. Further work on a dependable held primary click
should consider an independent button signal. The preview remains available
for research. No button state has been added to HID.

## Free practice and guided trial

Keep USB connected and the right on the USB route. Close any recovery
client before starting. Open [Click Calibration.command](Click%20Calibration.command)
or run `source env.sh` then `python pressure.py --live` here.
Use `python pressure.py --live --free` to explore with no cues for up to
60 seconds. Space stops early. The large button label indicates whether
the estimate is still settling or has reached a stable baseline. The window
waits for Start or Space. No serial port is held while waiting.

Start with fingers off. The client checks the pinned right, requires a
clear, armed and synced USB connection, then disarms touch. The keyboard
continues working. Follow the cues for 50 seconds with a comfortable
touch. Stop with Space or close the window. Leave the pad clear at the
end. The client requests USB rearm and checks sync before declaring success.
If USB is interrupted or the viewer is killed, close the viewer, check
`python control.py status`, and use `python control.py arm-usb` on the
selected, ready USB route if necessary. Never use a clamp or manipulate
the battery. Keep both halves powered.

| Cue | Intended action | Desired preview |
| --- | --- | --- |
| Point | Ordinary motion, turns and pauses | No downs |
| Single | Three individual click intentions during continuous contact | Three downs and releases |
| Drag | One drag, then resume ordinary pointing without lifting | One down, movement while down, one up |
| Double | Two pairs without lifting between clicks | Four downs and releases, two pairs |
| Scroll | Two fingers | No downs |

The private CSV is under `build/press1/trials/`. It contains relative
device clock samples, sensor values, prompts, the provisional baseline and
preview events. Prompts indicate intent windows and may lag the sample by
a display refresh. No keyboard reports or hardware identifiers are recorded.
Replay the same trial with `python pressure.py --replay <trial.csv> --rise 15`
and compare with other percentages. Use separate trials for tuning and
validation. Reject settings that trigger during motion, disrupt multitouch
or drop drags. A short trial cannot establish a safe false-click rate.

The current preview waits for a stable 90–120 ms window within 4.5%
of its minimum before accepting an increase. It tracks
slow baseline changes near rest, freezes the baseline during a press, and
uses a 15% rise for down and 6.75% for release with 14 ms persistence.
Area is recorded for analysis. While up, travel beyond 30 coordinate units
in 75 ms requires a new stable baseline. This can miss an intentional click
during motion. Once down, movement beyond 32 coordinate units marks
a drag. Two short releases within 400 ms and 32 units count as a pair.
These are illustrative thresholds, independent of macOS settings. A lift
ends the contact. Extra contacts, invalid readings, ID changes, missed
samples and stale active data block detection until a clean empty frame.
A future HID implementation must preserve button transitions on both
transports, release on cancellation, and check macOS tap-to-click for
duplicate activation before enabling clicks in daily use.

## First exploration

The first 50 seconds produced 4,337 consecutive samples, including
3,969 single-contact frames. The user explored freely, so the cue names
cannot serve as labels. The original 100 ms settling rule predicted ten
downs, eight in the first 250 ms of a contact. Replaying with the stable
window gave six downs and none in that early interval. These are predictions,
not a measured error rate. One continuous contact rose from about 2,560
to 3,612 and returned below 2,000 while moving. This supports testing
release while touching. It does not establish how much force was applied.
The original CSV keeps the first predictions. Replay recomputes the current
rule from raw values.

## Capture protocol

`e5 pressure-start` resets a 32-record RAM buffer only after explicit
disarm. `e5 pressure` returns P followed by up to eight hex-encoded 20-byte
little-endian records and the normal CRC. Each poll renews a 128-sample
budget. There is no unsolicited traffic. Arm/disarm clears the budget.
Each record has 32-bit sequence, microsecond timestamp modulo 2³² and
contact ID, 16-bit X, Y and strength, then 8-bit area and flags. Flags
carry active count in bits 0–2, tracker error in 3–6 and gap in 7.
Only a single valid active contact contributes ID and measurements.
Overflow drops the oldest records and is visible in the sequence.

## Right installation and recovery · 2 January 2027

The experimental right defaults to press1. Daily builds reject this probe. The previous mac2 UF2 matched the
[handoff](HANDOFF.md) hash before installation. Its files remain separate.
The probe uses 266876 bytes of flash and 113080 bytes of RAM. UF2 SHA-256
`f5c61750f38e0f7f8d1b0cff31fd2fa25f6b2b47ed53065d604bfc6198e3837f`.
The verified image spans 0x26000–0x672ff and preserves NVS 0x80000–0x83fff.
The offline suite passed, including both linked recovery commands while
armed and disarmed and during a diagnostic session. Existing KSCAN warning.

The pinned right entered UF2 from mac2, returned as press1, then acknowledged
RESTART and returned in a new session at the same USB location with uptime
13833 → 4128 ms. It also acknowledged UF2 from press1 after the idle probe
and returned as press1 after reinstall. Both transfers matched the sole
mount, pinned location and expected boot metadata. Finder reported −36 on
disappearance both times. CRC, version and status verified each return
without independent flash readback. The armed capture gate refused sampling.
Seven contiguous idle records arrived before reinstall. Five idle records
through the viewer capture path after reinstall were followed by verified
USB rearm, sync, split and host security 2, no faults, drops or key failures.
No left or spare changes.

Every future experimental firmware on both roles, including probes and reduced images,
must preserve the independent dedicated USB CDC thread and initialize ZMK
USB once. Preserve warm restart and direct UF2 without BLE, sensor, matrix,
keymap, viewer or host input. Verify both linked paths, role, private pin,
location, boot metadata and application/settings bounds before installs.
For the confirmed nice!nano UF2 0.6.0, S140 6.1.1 targets, require complete
CRC ACK, 250 ms, GPREGRET[0] 0x00 or 0x57 respectively and warm reboot.
Test and record both commands at the next authorized resets on each board.
Use software routinely. The physical right switch is unreliable. Carry this
requirement into subsequent experiments and handoffs.
