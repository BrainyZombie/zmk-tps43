# Experiment 6B · physical Corne split · 1 January 2027

**Installed 6BR on the right and 6BL on the left.** Both are seated and
USB powered at the last check. The right is split central and the Mac BLE
peripheral. The left is a split peripheral with CDC only over USB. Touch is
disarmed, keyboards live, BLE selected. Both links encrypted. Use
`source env.sh` and `TPS43_IMAGE=6BR` (default) or `TPS43_IMAGE=6BL`.
[Final status](results/6b/end.txt) supersedes the earlier standalone notes.
Local branch experiment/6b-split from 15d2aec, firmware 9b2677b.
[Reproduction and controls](README.md#experiment-6b--right-central-left-peripheral)
and [evidence, recovery record and limitations](results/6b/README.md).

- Existing Mac pairing reconnected with all four BLE HID interfaces at one
  location. Mac 15 ms, latency 22, timeout 2 s, MTU 247. Split 7.5 ms,
  latency 30, timeout 4 s, MTU 23. The USB introduction did not open Mac
  pairing. Both warm restarts recovered both bonds. No broad settings reset.
- Keep the 5A5 touch settings and 6A9 host preferences. Matched host-only,
  idle split and busy split runs showed similar callback grouping near
  66/s. Gaps over 25 ms totaled 29, 27 and 29 respectively. No local
  touch drops or sequence gaps. These are short manual trials, not direct
  measures of RF events or absolute latency. Only the left was seated then.
- Both halves were seated for the later tests. Cross-half Shift+J, Lower+Y
  and Raise+Q worked. A J S K down/up on both USB and BLE. One Mac pairing
  delivered 20 balanced A/J pairs during two-finger scrolling. 13.092 ms
  worst local sample age on this separate trial. Consumer reports passed
  offline only. The stock keymap has no media keys. Avoid Lower+Ctrl (BT_CLR).
  The focused key map is available with `python keys_trial.py --view`.
- Staggered scrolling, pinch and spread, three partial Space reveals and a
  completed B to A switch were observed. Held contact stayed silent after
  a deliberate host disconnect until lift. During a left reboot the right
  released A at split timeout and retained its Mac session. The supervision
  timeout can leave a held key active for seconds. No active touch during
  that disconnect. The linked test separately checks split isolation,
  rejection of malformed and unencrypted packets and 21 queued releases.
- **Open hardware issues.** The user reports an unreliable right battery
  connection on a mechanically fixed pin. No battery tests. Keep USB power,
  no pressure or clamping. After the initial trials and around the change
  in physical setup, disarmed faults rose to 428 with two cancellations.
  The split independently timed out once and took 8.775 s to restore
  security after one failed connection. The host stayed up. No attribution
  to hardware, RF or software yet. Fault count stayed flat across both-half
  typing and scrolling. Capture per-error counts before diagnosing this.
  Do not claim long-term reliability or complete key coverage.

## Mandatory recovery for both halves and every future image

Including temporary probes and reduced builds, retain a dedicated independent
CDC thread for restart and direct UF2 entry without BLE, sensor, viewer,
keymap, matrix or host input. ZMK initializes USB exactly once. Verify linked
handlers (armed and disarmed where applicable), pinned USB identity, target
bootloader metadata, application bounds and safe settings storage before
installing. Test and record both paths on each authorized target. Use software
routinely. The right switch is unreliable. These two confirmed nRF52840-nicenano
controllers independently reported UF2 0.6.0 and S140 6.1.1. Both passed ACK,
250 ms, GPREGRET[0] 0x00/0x57 and SYS_REBOOT_WARM in linked emulation and
returned after both physical software recovery tests. No independent readback.

Keep MBR, S140, bootloader, original settings and bonds. The right reuses
E5 NVS at 0x80000–0x83fff. Left uses the same addresses on its own flash,
separate from previous Pad, Combo and Rust stores. Private pins and the
checked Combo rollback copy stay in .work. The older private left export
passed its saved checksum but is not a tested restore. Original right 5A5
and both 6A builds passed offline checks again. Do not assume a one-bond
rollback image will load the host key after split enrollment. No rollback
performed. The user explicitly authorized this left for 6B in this chat.
Carry recovery forward, never assume new hardware authority, never use
the spare or install a stock comparison. No next experiment started.

---

# Experiment 6A · right host BLE · 1 January 2027

**Keep 5A5 settings. Original 5A5 restored on the right, disarmed.**
For this checkout use `source env.sh` and `export TPS43_IMAGE=5A5` for
CDC control of that board. The default 6A9 client rejects older versions.
The original firmware commit is ddbc912. The instrumented builds use
62ee8c4 on experiment/6a-host-ble, branched from clean a5db25d.
No split, matrix, other controllers, new pairing or battery work.

## What changed and what the Mac chose

[Reproduce](README.md#experiment-6a--standalone-right-ble-host) and
[read the measurements and recovery log](results/6a/README.md).
Use 9–12 × 1.25 ms, preferred latency 0, supervision timeout 400 × 10 ms,
MTU 247, ATT and ACL TX counts 12. Same bond, HID layout, direct landings,
measured shape, centered 43 × 40 mm, 390 kHz, split factor 8, 6 ms target,
thresholds and Follow schedule. No application renegotiation or sensor changes.
All dependencies checked against sources.lock, SDK 0.17.0. Both links used
209368 flash bytes and 88156 RAM bytes. Resolved 6A9 config matches 5A5.
The only config difference for 6A6 is minimum 6 instead of 9.

- Before updates, 5A5 returned at 15 ms, encrypted MTU 247 on
  [two](results/6a/5a5-warm.txt) [restarts](results/6a/5a5-warm-repeat.txt).
  Its status lacks latency and timeout. Initially PALM was asserted for over
  six minutes while disarmed. It cleared before any reset. Cause unknown.
  One fault was already counted at first reconnect and did not increase.
- All seven recorded instrumented connections (four 6A9, three 6A6)
  started at 30 ms, latency 0, timeout 720 ms and MTU 23. The peer RX
  limit rose to 527 with effective MTU 247. By about 1.2 s after connection,
  the Mac selected 15 ms, latency 22 and timeout 2 s. Another parameter
  callback about 5 s after connection reported the same values, consistent
  with Zephyr's delayed update. The first two installs were observed past
  30 s uptime. Peripheral latency is permission to skip events.
  Actual skips, air traffic and touch-to-screen latency were not measured.
- No consistent improvement from 6–12. In equal 32 s active interiors,
  6A6 had 44 gaps over 25 ms, worst 59.980 ms. 6A9 had 46, worst
  45.133 ms. Both were around 65 groups/s at a 3 ms cutoff. Manual
  motion, Mac scheduling and few long gaps limit attribution. No queue
  replacements, late motion, overflow, submission errors or cancellations
  during the instrumented motion trials. Peak queue depth one, maximum
  sampled age 1.618 ms on 6A6 and 1.526 ms on 6A9. Keep the separate
  15 ms motion budget floor. A narrower interval or changed latency
  preference is a separate experiment if a repeatable deficit emerges.

The [restored original](results/6a/5a5-restored.txt) ran the same two
rounds **after** both instrumented trials because the user was available
for motion after installation. Initial 5A5 measurements were idle and
reconnect plus [prior USB motion](results/6a/5a5-prior-usb.txt).
The matched 5A5 reference gave 121.53 and 123.57 callbacks/s with one
finger and 96.75 and 94.80 with two. One [pair window](results/6a/5A5-first.txt)
had a transient contact change and was [repeated](results/6a/5A5-motion.txt).
No synthetic input or cable removal. No claim of a throughput gain
from instrumentation. Two rounds per build cannot control changes in
motion or RF conditions. [Final state](results/6a/final.txt).

## Focused hardware checks on 6A9

[Two staggered joins](results/6a/6A9-host.txt) kept the original contact
and produced 79 and 98 precise moving vertical scroll events. Adding the
second after about 0.92 s of pointing yielded zoom. AppKit recorded 158
positive and 154 negative magnification events across the trial. Two
callbacks each introduced two contacts and two callbacks each removed
two. Five short contacts yielded four click pairs. A separate
[isolated repeat](results/6a/6A9-taps.txt) gave five of five and pointer
movement. No drop or fault explains the missing pair. AppKit is not
source-specific. Do not infer a reliable recognition rate.

[Three contacts](results/6a/6A9-spaces-out.txt) and a
[completed switch from A to B](results/6a/6A9-spaces-events.txt)
were seen at corrected scale. Five contact lifetimes included changes
between two and three active fingers. The Space notification followed the
guard disarm as the first view disappeared. No reverse swipe claimed.

[Held reconnect](results/6a/6A9-hold.txt) was a deliberate disarm with
one finger present. Between disconnected and subscribed status samples
were 2.760 s. Submissions stayed at 9073 through the 8.025 s re-arm check,
advanced once on release and resumed on fresh touch. [Pointer samples,
no click](results/6a/6A9-hold-events.txt). See [link history](results/6a/6A9-hold-link.txt).
The callback timestamps describe stack notifications, not RF outage length.

## Offline limits and recovery for every next experiment

[6A9](results/6a/6A9-offline.txt), [6A6](results/6a/6A6-offline.txt)
and [5A5 rollback](results/6a/5A5-offline.txt) passed linked and host checks.
Both 6A UF2 payloads span 0x26000–0x591FF, last page through 0x59FFF.
5A5 ends at 0x58CFF. Keep 0x80000–0x83FFF experimental NVS isolated.
Preserve MBR, S140, bootloader, settings and bonds. Simulated 7.5 and
11.25 ms links retained the 15 ms floor. Linked tests covered delayed
updates, ring wrap, motion coalescing, late motion, transitions, 50 ms
stale cancellation, retries and overflow. These were injected conditions.

Every experimental image, **including probes and both future split roles**,
requires its own independent dedicated USB CDC recovery thread for warm
restart and direct UF2 entry without BLE, sensor, viewer, keymap, matrix
or input. Only ZMK enables USB, exactly once. Verify linked handlers armed
and disarmed, image identity, application bounds and target boot request
before installing. Test both on the confirmed board and record them.
Use software routinely. The right switch is unreliable. On this right
nRF52840-nicenano UF2 0.6.0 S140 6.1.1, ACK then 250 ms, GPREGRET[0]
0x00/0x57 then SYS_REBOOT_WARM. Verify separately for any other target.

6B has not started. Plan right as split central and host peripheral.
Separate inter-half pairing from the host profile. Budget two simultaneous
links, bonds, ATT/ACL buffers, controller time and RAM. Replace the
single-link history assumption with role-aware records. Compare host-only,
idle split and busy split with the same motion protocol. Confirm the
left target and obtain separate authorization before any left operation.
Keep the spare untouched. Use USB power with BLE selected. Do not rely on
pressure or disconnect USB for these tests.

---

# Experiment 5 · 5A5 installed on the right

**Historical state before 6A on 1 January 2027** — 5A5, disarmed after a battery trial, USB restored.
The existing encrypted bond reconnected with MTU 247 and a 15 ms interval.
[Native driver and keyboard](results/5a5/driver.txt) verified after reinstall.
Earlier references to armed practice below apply to 5A1 only.

Every experiment, including reduced probes, must retain both independent CDC
recovery commands without BLE, sensor, keymap, viewer or input. ZMK enables USB
once. Verify linked handlers and app bounds before installing. Test and record
both on the confirmed right for every image. Use software routinely because the
right switch is unreliable. Leave the left and spare untouched.

## Battery trial · unstable power connection

**Cable-free touch confirmed briefly. Power continuity failed.**
The user reports that the battery connection appears to depend on pressing
the touchpad. The precise fault is unknown. Do not press or clamp the
assembly to maintain battery contact. No firmware changes, resets by
command or new installations were made for this trial.

Before the formal trial, the Mac briefly showed all four E5 BLE interfaces
while the E5 USB device was absent. That observation alone does not prove
touch operation. In the [controlled trial](results/5a5/battery-first.txt)
5A5 was armed and synchronized over an encrypted 15 ms link with MTU 247.
The E5 USB device disappeared and the Mac lost E5 BLE HID. The same pinned
board answered after USB returned. Its uptime went from 45.732 s before
unplugging to 2.495 s after reconnecting. A restart is confirmed. We
cannot determine the exact point of interruption or electrical cause.
The disarm command succeeded and the bond reconnected.

In a [second trial with the first contact held](results/5a5/battery-held.txt),
the user confirmed the cell was clear of pressure. The pinned right was
armed while clear on USB, before the user placed the finger. No lift
was required through unplug and reconnect. Mac USB enumeration confirmed
E5 absent. The native TPS43 observer received 1066 consecutive contact
frames over 10.86 s. All retained the original active contact and 165
included a second one. AppKit logged movement and one click pair, with no
nonzero scroll. No other input source can be excluded from AppKit alone.

The last HID sample at 13.5 s differed from the starting interface set.
After USB return, the pinned board reported 7.378 s uptime at disarm
versus 162.209 s before the test. A restart occurred, but its cause
and the exact time of power loss are unknown. The same BLE bond was
connected again and touch was disarmed. No firmware changes. Defer
extended testing until the connection is stable without pressure.

There were no current or runtime measurements.
Battery reporting is disabled and the displayed percentage is synthetic.
After repair, use the focused battery trial in README.md.

[Held test timing](results/5a5/battery-cadence.txt) uses the interval
between consecutive delivered frames with the same active count (states
3 and 4). Counts exclude lift records. Device timestamps gave 101.59 Hz
for one and 81.73 Hz for two. Host receipt averaged 98.07 reports/s
overall. Using a 3 ms gap threshold, the Mac received 720 groups at
66.21 groups/s. This is consistent with the 15 ms BLE interval reported
before unplugging. The worst callback gap was 30.511 ms. These are
delivered reports, not unique scans or direct counts of I²C attempts.
No common clock or physical onset reference was available. Delay above
the fastest observed sample includes clock drift and host scheduling.
The observation ends with the last callback, excluding the interruption.
Recompute with `python probe/cadence.py <trial-directory>/contacts.log`
on this continuous, unwrapped trace.

## 5A5 · measured contacts at corrected spacing

Firmware commit ddbc912. Returns to the 5A2 single-report landing and
sender with the 5A4 centered 43 × 40 mm sample region. Removed the
synthetic state 1 report, interpolated time and two-stage submission
state. The sensor still supplies strength and area for shape and pressure
estimates. The resolved configuration is byte-identical to 5A4.
Use ./build.sh and ./test.sh as before. [Offline checks](results/5a5/offline.txt)
verified a single state 3 on landing, retries, cancellation before
submission, a one-scan tap, simultaneous lifts, ID continuity and geometry.

UF2 SHA-256 9ea7e849ecc449909c11b0d470a4756a0dc633e57f7210994aeebd45ceab4abe.
Link usage 208024 flash bytes and 87500 RAM bytes. Application payload
0x26000–0x58CFF, final page through 0x58FFF. Experimental NVS remains
0x80000–0x83FFF. Both UF2 sessions matched the same right location and
sole disk. Quick Look confirmed nRF52840-nicenano, UF2 0.6.0 and S140
6.1.1 both times. Finder showed −36 as each volume disappeared.
The same pinned hardware answered 5A5 after [installation](results/5a5/installed.txt),
[warm restart](results/5a5/warm.txt) and [direct UF2 and reinstall](results/5a5/uf2.txt).
Both linked recovery handlers passed before installation. No independent
flash readback. No other board operations.

The [first combined check](results/5a5/idle-trial.txt) timed out with
no observed contacts. The board remained synchronized and in deep idle
for the entire 113-second window, with 451 additional valid scans.
Touch disarmed automatically. This window provides no evidence for
or against the gesture behavior of 5A5.

### 5A5 combined hardware retry

The user had not started during the first window. The retry began in
deep idle on USB power with a subscribed encrypted BLE link. [All 16
contacts](results/5a5/combined.txt) began in state 3. No preliminary state
1 callback appeared. The first ID was reused after lift on the 16th
landing. Counts use contact lifetimes rather than distinct ID values.

- [Four staggered scroll intervals](results/5a5/contacts.txt) across two
  initial finger holds produced 91, 88, 112 and 42 precise nonzero
  vertical scroll events. The original ID stayed active at each join.
  The measured median separations were 21.8–24.1 mm. One interval
  also had one pointer sample.
- [Adding a finger after 1.07 s of pointing](results/5a5/staggered.txt)
  produced native zoom. The full trial included 102 magnification events,
  44 positive and 58 negative. The CDC analysis omits the first 80 ms of
  each two-finger window and counted 101 within the zoom interval.
- Five taps were requested. Eight short contacts were observed. Each
  produced one click pair, with none outside those eight intervals.
  The trace alone does not establish how many physical taps were intended.
- [Final status](results/5a5/trial.txt) confirmed 16 downs, 16 lifts,
  zero cancellations, zero faults, zero drops and touch disarmed.
  This supports keeping direct landings with corrected spacing and measured
  shape. Three-finger Spaces and battery-only use were not tested in this run.

## 5A4 · centered Corne sample

Firmware commit aa1f3c3. The only config differences from 5A3 are the
43 × 40 mm region settings in [the right sample](examples/corne/right.conf).
These use nominal module dimensions. The active area has not been
independently measured. The advertised 150 × 90 mm surface, contact
shape, states, orientation, cadence and keyboard behavior are unchanged.
The center remains (128, −55) in signed Apple coordinates. The module
defaults to the previous full range. Use the same ./build.sh and ./test.sh.

The [offline checks](results/5a4/offline.txt) include all 1025 positions
on each axis in both configurations. The linked ARM test verifies
corners and center across approach, down and lift. Both CDC handlers
passed in emulation with input armed and disarmed. UF2 SHA-256
f10b6af851a3b9cae99c94e845f033228522a1eb335033c8e644da2fc9a05fba.
Link usage 208264 flash and 87500 RAM bytes. Application payload
0x26000–0x58DFF, last affected page through 0x58FFF, experimental NVS
0x80000–0x83FFF. Both transfers used the sole bootloader disk at the
pinned right location. Finder Quick Look confirmed nRF52840-nicenano,
UF2 0.6.0 and S140 6.1.1 each time. Finder reported −36 at both volume
disappearances. [Initial version](results/5a4/installed.txt), [warm restart](results/5a4/warm.txt)
and [direct UF2 followed by the identical reinstall](results/5a4/uf2.txt)
all passed on the right. No independent readback. No other board operations.

### 5A4 real staggered scrolling

**All three staggered additions produced native scrolling** in a single
continuous first contact. The [sensor and AppKit comparison](results/5a4/staggered.txt)
shows 0.91–1.03 seconds with one contact immediately before each addition.
The first finger moved the cursor again after the second lifted.
[Mac callbacks](results/5a4/contacts.txt) show 47, 57 and 43 precise
nonzero vertical scroll events in the three pair windows. The CDC analysis
excludes the first 80 ms, yielding 46, 56 and 43. The first ID stayed active,
and the 1 → 3 → 4 onset and 2/3 type fields were unchanged. Median reported
separations were 18.1, 17.2 and 20.5 mm. On 5A3 all four late additions
at 77.4–84.9 mm kept pointing. These were live trials with different finger
motion, not a controlled measurement of a macOS threshold.

The [first trial](results/5a4/trial.txt) began in deep idle and ended in
Idle with four downs and four lifts, no cancellations, faults or drops.
The probe disarmed on focus loss. There was no independent touch-onset
reference to measure wake latency.

### 5A4 zoom trial

[Adding a second finger after 1.88 s of pointing](results/5a4/zoom-staggered.txt)
produced 168 native magnification events over the next 9.92 s, including
both directions. [Mac callbacks](results/5a4/zoom-contacts.txt) showed the
first contact remained active. The second finger lifted, returned after
about 0.30 s, and scrolling began without lifting the first. Another zoom
began from a near-simultaneous two-finger start. Several other contacts
produced scrolling, so the single late zoom establishes feasibility only.
[End status](results/5a4/zoom-trial.txt) showed zero drops, faults or cancels.

The probe also received a click pair around the end of a two-finger scroll.
A second contact ended, a new contact appeared at similar separation
and lasted about 7 ms from make to stop in report time while the first
stayed down. The click followed the end of scrolling by about 12 ms in
AppKit. This was a reported lift and new down, not a sensor CANCEL.
There was no separate isolated tap after the final zoom in this trace.

The user confirmed the click was intentional. A separate [isolated tap
check](results/5a4/taps.txt) recorded five light taps, each with one click
down/up pair, followed by a longer moving contact with no click. Touch
was disarmed at the end. Across all three 5A4 trials the board reported
zero sensor faults, cancellations or dropped reports. Neither subjective
pointer speed nor three-finger Spaces travel has been validated at this
smaller scale. USB supplied power. No cable-free trial was performed.

## 5A3 · state 1 before state 3

Firmware commit 453395e. Same pinned dependencies, stock Corne right,
contact measurements, coordinates and finger types as 5A2. The sender
splits a measured DOWN into an extra in-range report and a normal contact
report. Both use the same ID and measurement. State 1 is inferred from
the landing. There is no independent hover measurement. Its timestamp
is interpolated up to 8 ms before state 3, constrained by the preceding
report. The notifications are submitted separately without an added sleep.
Elapsed device time need not equal host arrival time.

The queue retains the transition until both notifications succeed.
Simultaneous lifts are included once in the first report. Disconnect,
disarm or cancellation invalidates a pending second stage. [Linked tests](results/5a3/offline.txt)
cover both CDC paths, retries, a one-scan tap, staggered arrival and
cancellation between stages. Host tests include mixed lift/down and
21-bit timestamp wrap. Run ./build.sh then ./test.sh after normal setup.

The verified application used 208248 flash bytes and 87500 RAM bytes.
UF2 SHA-256 5f0462551142e97bef1a2f50d7e043376729781a0a2ea425a51aca667ddfffb9.
Payload 0x26000–0x58DFF, last page through 0x58FFF. Experimental NVS
0x80000–0x83FFF. Both transfers used the sole matching bootloader at
the pinned right USB location. Quick Look confirmed nRF52840-nicenano,
UF2 0.6.0 and S140 6.1.1 both times. Finder reported −36 at the first
volume disappearance. The pinned CDC client confirmed [5A3](results/5a3/installed.txt).
[Warm restart](results/5a3/warm.txt) returned a fresh USB session and
reset uptime. [Direct UF2 and identical reinstall](results/5a3/uf2.txt)
also passed. No independent readback. No left or spare operations.

### Focused TPS43 test

All [13 measured contacts](results/5a3/onsets.txt) reached Mac callbacks
as 1 → 3 → 4 with identical size and axes at states 1 and 3. One interval
was 7 ms, the other twelve were 8 ms in report time. The last five were
30–81 ms taps from state 3 to first 7. Each produced one AppKit click pair.
[Trial counters](results/5a3/trial.txt) ended with 13 downs and lifts,
no faults, cancellations or drops and touch disarmed.

- [Four sustained additions](results/5a3/staggered.txt) after 0.60–1.45 s
  of single-finger motion produced pointer events and zero vertical
  scroll events. Those four intervals shared two long first contacts.
  [Native callbacks](results/5a3/contacts.txt) showed the first ID staying
  active with no blank frame or sequence gap.
- Starting both together produced 59 precise moving scroll events in the
  full pair window, 58 after excluding the first 80 ms. The two contacts
  reached state 3 just 9 ms apart in report time.
- Adding the preliminary state alone did not fix the transition. The
  failed additions had median virtual spacing of 77.4–84.9 mm versus
  16.4–35.1 mm on the [built-in pad](results/5a1/native-comparison.txt).
  A useful next control is to test a narrower virtual coordinate range
  without changing state or classification. That may affect pointer gain.
  No conclusion yet on the cause. Zoom, Spaces, link loss while held
  and battery use were not retested on 5A3.

## 5A2 changes and checks

Local firmware commit d5eb67f. Same pinned toolchain, upstream Corne, sensor
profile, spacing, IDs, contact phases, BLE services and end sequence as 5A1.
The only report change is the four shape/pressure bytes per live finger.
The CDC version identifies 5A2. Run ./build.sh and ./test.sh with the original
setup. [Offline checks](results/5a2/offline.txt) cover the actual linked
recovery commands, per-contact updates on HOLD, saturation and partial lifts.
UF2 SHA-256 5da861c8ddfae4c214ce830b53b1ef47f2f401b746fe8247e352f18a01354c4d.
Application 0x26000–0x58CFF, last page ends at 0x58FFF, experimental NVS
0x80000–0x83FFF. Flash used 208008 bytes, RAM 87500 bytes.

Both right hardware commands passed. [5A2 installation](results/5a2/installed.txt)
followed software entry from disarmed 5A1. [Warm restart](results/5a2/warm.txt)
returned a new USB session with the same pin, location, version and reset uptime.
[Direct UF2](results/5a2/uf2.txt) returned the sole matching volume. Checked
INFO_UF2.TXT in Finder Quick Look for nRF52840-nicenano, UF2 0.6.0 and S140
6.1.1 both times. Finder reported −36 on both copies as the disk disappeared.
The matched 5A2 replies and valid sensor scans confirmed both transfers.
No independent flash readback or changes to any other board.

The IQS572 area counts channels. Strength sums signal deltas and serves as
a relative pressure proxy. See [Azoteq sections 5.2.4–5.2.5](https://www.azoteq.com/images/stories/pdf/iqs5xx-b000_trackpad_datasheet.pdf#page=21).
[The encoder](src/apple/encoder.c) blends each channel with 600 strength units,
based on the earlier wired medians of four channels and 2268 strength.
The provisional caps are eight channels and 4800 strength. The blend
estimates major/minor axes (80–124 and 72–104) and size (8–28). Pressure
uses strength alone (25–49). These estimates do not measure absolute force
or physical ellipse dimensions. No new state, filtering or artificial ramp.
[Host replay](results/5a2/replay.txt) independently replayed 62 recorded
contact tracks through both encoders, preserving every other report byte.

## 5A2 physical results

- [Mac contact shapes](results/5a2/shape.txt) varied in real time. The
  three late fingers started at size 0.398 versus 0.918 fixed in 5A1.
  The callback fields do not independently validate physical pressure.
- [Board and probe](results/5a2/staggered.txt) showed one finger moving
  for 0.97, 1.45 and 1.54 seconds before a second was added. All three
  continued pointing and produced zero scroll events. [Mac callbacks](results/5a2/contacts.txt)
  showed both fingers active, no empty frame and no sequence gap.
  Frame 785 is the two-finger control. Both landed within one CDC sample
  and the probe recorded 67 precise nonzero scroll events after the
  initial 80 ms exclusion. A separate two-finger zoom produced 89
  magnification events in the same analysis window. [Trial](results/5a2/trial.txt)
  ended disarmed with zero faults, cancellations and drops.
- [Tap check](results/5a2/taps.txt) recorded four brief contacts and four
  click pairs, then three longer contacts with motion. Five taps were
  requested. A fifth brief contact cannot be confirmed. No drop or fault.

Real shape changes alone did not fix the one-to-two transition. A future
controlled comparison should isolate the second contact onset from spacing
and classification, preserving the original contact and both recovery paths.
No battery, matrix, split or new Spaces test was performed on 5A2.

# 5A1 hardware baseline and history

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
**Armed touch is active outside the probe.** Confirm live status before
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
or setting changed during this investigation. Free practice was armed during that trial.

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
