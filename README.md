# zmk-tps43

Experiments 5, 6A and 6B connect the right Corne's IQS572 to an Apple-compatible HID
service on the same encrypted Bluetooth LE connection as ZMK. This is an
experimental personal compatibility build. See [current hardware status](HANDOFF.md)
before doing anything with a board.

## Experiment 6B · right central, left peripheral

Read [the handoff](HANDOFF.md) and [measurements](results/6b/README.md) first.
This branch builds only 6BR (default) and 6BL. Use the 6A branch at 15d2aec
for the historical build instructions below. Build serially, with the same
pinned setup and SDK as 6A. Stock comparison builds must never be installed.

```sh
source env.sh
for image in 6BR 6BL; do
  TPS43_IMAGE=$image ./build.sh && TPS43_IMAGE=$image ./test.sh || exit 1
done
./probe/build.sh
clang -O2 -Wall -Werror -F/System/Library/PrivateFrameworks -framework CoreFoundation -framework MultitouchSupport probe/contacts.c -o build/contacts
```

The 6B fragments override the standalone right config. The upstream physical
layout, column order, offset and keymap come from corne_right and corne_left.
Only the right runs the sensor, Apple services, HOG and USB HID. Both link
ZMK's single USB initializer and an independent dedicated CDC recovery thread.
The left enables USB_DEVICE_STACK directly. Both have separate on-device
four-page NVS at 0x80000. The right reuses the E5 store, identity and host
profile with one additional bond and connection for the left. The left has a
distinct static identity and avoids Pad, Combo, Rust and stock settings.
Keep the private pins, backups, logs and identities outside Git.

With explicit board authority and confirmation of physical setup, check both
USB pins independently. The left pin comes from the confirmed Combo board,
never the right pin. The original left application backup must match the
Combo digest in install.py. No automatic pin enrollment. Each install needs
both linked checks, exact port and boot session, target metadata, a verified
copy, a pinned return, warm restart and a direct UF2 reinstall. Follow the
Finder verification procedure below, using boot-session-left and
observed-info-left for 6BL. Both predecessor flags are for the first change only.

```sh
TPS43_IMAGE=5A5 python control.py status
TPS43_IMAGE=6BR python install.py --from-5a5
TPS43_IMAGE=6BL python install.py --from-combo
# Select one role at a time for subsequent checks
TPS43_IMAGE=6BL python control.py status
TPS43_IMAGE=6BR python link_watch.py --seconds 10
```

Use warm_check.py on the selected role for a coordinated restart and install.py
without a predecessor flag for same-image UF2 recovery. Never reset both
together. Keep both USB cables connected. Use software resets routinely.
Do not clear settings or press Lower+Ctrl. Only one Mac profile is allocated.
The unmodified stock keymap has no consumer bindings and its other profile
slots are unavailable. Disarm touch and release all keys before switching
keyboard preference with control.py usb or ble. ZMK can fall back to USB
if Bluetooth disconnects. Touch is BLE only. Matrix input is live independently
of touch arm. The split is neither a second Mac pairing nor a second USB keyboard.

On first bring-up run the host-only trial before introducing the peers.
With both halves pinned, clear and disarmed, run `python join.py` once. The
trusted USB client passes each static address privately to the other controller
for a 120 s pairing window. This does not authenticate Just Works against
an active attacker. The saved peer reconnects automatically. No host pairing
window is opened. Check `python control.py keys` on each half and use
`python link_watch.py --seconds 10` on the right. Host and split histories
have independent sequence numbers. Event 5 records a split security callback,
with reason 0 on success. A split link alone does not prove key subscription.

For coordinated trials use the focused AppKit probe, no other input devices,
both halves on USB and BLE selected. Use ⌘Tab to stop. Check disarm after
any interruption. The local key view labels recognized test keys during
[keys] prompts. Lower has no standalone HID report. Numbers suggest Lower plus a letter, and shifted numbers suggest Raise.
These are inferred from host output. AppKit cannot attribute input to a
particular device. Do not type private text into the probe.

```sh
python host_trial.py 6BR --condition host
# After join.py and both split security checks
python keys_trial.py
python host_trial.py 6BR --condition idle
python host_trial.py 6BR --condition busy
python probe/windows.py <trial-directory>
python probe/overlap.py <trial-directory>
```

Match the two rounds of 9 s prompts and keep the middle 8 s only. The
busy prompt asks for alternating A and S on the left. Save stdout, verify
remote edge deltas and check the focused events for overlap and releases.
The host-only condition requires an unconnected split. Do not erase the
bond to reproduce it. The pre-join trial also had scanning disabled.

For the live 42-key display, use `python keys_trial.py --view` with touch
disarmed. The focused practice view shows the last recognized key and held
keys without recording the test key labels. It infers layer use from number
reports. It cannot see Lower or Raise alone. The ordinary guided tests log
test key positions only in the probe. With both halves seated use
`python keys_trial.py --both` or `--routes` for just the routing retry.
For coordinated tests only, `python lost_link.py` deliberately restarts the
left during a held A. With the probe closed, open it with --args --spaces
before `python trial.py --split`. Review `python probe/gestures.py <directory>`
and the delayed Space notifications in build/events.log. Use `python hold.py`
with focus for held host cancellation, then verify disarm. For both halves
and real scrolling, run `python trial.py --seated` followed by
`python probe/seated.py <directory>`. These trials require a present user.
Keep the original app and private local backups. A rollback to 5A5 after
introducing a second bond has not been tested. Its smaller peer capacity
may prevent the host bond from loading. Never clear bonds as a shortcut.

## Experiment 6A · standalone right BLE host (historical at 15d2aec)

Read [HANDOFF.md](HANDOFF.md) for the installed version. Set
`export TPS43_IMAGE=6A9` (default, request 9–12) or `export TPS43_IMAGE=6A6`
(request 6–12) before building, testing or addressing that version.
Each has its own build/right-6A* directory. For the saved original only,
`export TPS43_IMAGE=5A5` selects build/right for verification and rollback.
The installer verifies the original digest. The 6A build script refuses
to overwrite it. Rebuild original sources at ddbc912 separately if needed.
With the ignored pinned dependencies and toolchain in place, run serially

```sh
source env.sh
for image in 6A9 6A6; do
  TPS43_IMAGE=$image ./build.sh && TPS43_IMAGE=$image ./test.sh || exit 1
done
diff -u build/right-6A9/zephyr/.config build/right-6A6/zephyr/.config
```

Only BT_PERIPHERAL_PREF_MIN_INT should differ. The 5 s Zephyr automatic
update remains enabled, including its upstream fallback behavior. No extra
requests. Run `python link_watch.py --seconds 25` disarmed for status and the
last 16 connection events. `python control.py metrics` reads the latest arm's
delivery counters. See the [field definitions](results/6a/README.md).
`python warm_check.py` deliberately restarts the selected pinned right and
watches its return. For an authorized switch from 6A6 to 6A9 use
`TPS43_IMAGE=6A9 python install.py --from-6a6`. To roll back from 6A9 use
`TPS43_IMAGE=5A5 python install.py --from-6a9`. Keep the same image selected
for any --resume. Follow the hardware rules below.

Only with the user present and ready, run `python host_trial.py 6A9` (or
6A6 or 5A5). It deliberately arms touch after focus, link and clear checks.
Follow two rounds of 9 s motions. ⌘Tab ends the trial. Confirm disarm.
Use --second-only after a completed first round if interrupted, or
--last-pair for just the final pair. Analyze
`python probe/windows.py <printed-directory>` for the middle 8 s per prompt.
A contacts.log file argument instead selects the shorter historical analysis.
Do not combine windows across lifts. The private framework and AppKit logs
stay local. Use `python trial.py --host` for gestures and `python trial.py --spaces`
with the two probe windows already set up. The switch can end the test on
loss of focus. Check the active Space event separately from a partial reveal.
Use `python probe/gestures.py <trial-directory>` on the captured trial. Check
build/events.log for delayed Space changes. Save host_trial.py stdout for the
before/after status and metrics. On 5A5, only status is available.

## Standalone offline build (historical)

Use Apple Silicon macOS with uv, Git, Ninja, CMake and Xcode command line tools.
From this repository's root run the following commands in order.

```sh
./setup.sh
./baseline.sh
./build.sh
./test.sh
./probe/build.sh
```

[The baseline](BASELINE.md) uses both upstream shields and the upstream keymap.
Only the right target from build.sh contains the required independent recovery
path. Never flash either stock comparison. No build or test command opens a
serial port or sends input. Sources and SDK archives live under ignored .work.
Do not run builds concurrently in this checkout. build.sh applies zmk.patch to
the clean pinned dependency during the build and reverses it on exit. Use
build.sh for all rebuilds, since direct Ninja invocations miss the patch.

The module entry point is zephyr/module.yml. The stock config is under
examples/corne/config. right.conf disables split for standalone host operation.
right.overlay disables scanning, keeps the stock right transform, adds CDC
and TWIM0, and isolates the flash regions. Stock ZMK keyboard and consumer
endpoints stay linked for USB and Bluetooth. The two conditional changes in
zmk.patch move report IDs to 0x31 and 0x32, and gate new pairing. The intended
split central is the right half in a later phase.

## Data path

- src/sensor runs a dedicated worker with no host dependency. TWIM0 on P0.17
  and P0.20 starts at 100 kHz. Identity and limits guard volatile configuration
  at 0x74. Each addressed 57-byte read includes a seven-byte identity check.
  All five slots are scanned. Up to four may be active. No RDY line is assumed.
- examples/corne/sensor.conf selects 390 kHz, 6 ms active target, split 8,
  IIR 09, touch/release 13/9, palm 15. Follow mode budgets from poll start.
  Idle at 50 ms lasts 60 s, LP1 at 150 ms lasts 240 s, then LP2 uses 250 ms.
  Targets do not establish achieved rates or unique scans.
- The tracker carries slot identity, monotonically allocated IDs, coordinates,
  pressure proxy, area and explicit phases. Valid absence emits LIFT.
  Palm, excess, reset, outage and 50 ms stale expiry cancel held contacts.
  Five consecutive faults trigger guarded reconfiguration and backoff. The
  one-shot sensor reset for verified legacy mode is independent of USB reset.
  Physical finger identities across merges remain ambiguous.
- src/transport.c separates polling from Bluetooth. The sender runs one
  notification per system work item. In this Zephyr revision ATT allocation
  on that queue uses K_NO_WAIT. Congestion replaces only adjacent unsent
  motion. Transitions and post-gap samples are barriers. Queue loss or stale
  transitions invalidate the output session. A retained connection reference
  and generation isolate reconnects and callbacks. Submitted data cannot be
  recalled. Local completion does not prove delivery to macOS.
- Arming requests the ZMK BLE endpoint. Output requires an encrypted subscribed
  active profile, MTU at least 59 and a new valid empty scan. The encoder maps
  1024 × 1024 through the 180° orientation into a centered contact region.
  The module defaults to the full advertised 150 × 90 mm surface.
  The Corne sample sets CONFIG_TPS43_APPLE_WIDTH_MM=43 and
  CONFIG_TPS43_APPLE_HEIGHT_MM=40 in [right.conf](examples/corne/right.conf).
  These nominal dimensions preserve the host identity and feature record.
  They reduce X and Y travel to 43/150 and 40/90 of the previous range.
  A 21-bit millisecond clock drives one to five
  nine-byte records after an 11-byte header. IDs are allocated independently
  of slot numbers. A new contact starts directly in state 3. Subsequent
  active samples use state 4, and lifts use state 7. The encoder uses
  measured area and strength for per-contact shape and pressure estimates.
  A final lift starts the repeated and cleared lift records
  at +10 ms and idle headers from +20 through roughly 242 ms. A retouch
  interrupts the idle tail. No button bit or keyboard gesture is synthesized.
- Cancellation while exposed tears down the BLE link instead of completing
  a possible tap. This also interrupts the keyboard on that connection.
  Endpoint loss, disarm and unrecoverable delivery errors use the same
  conservative recovery. Confirm on macOS that cancellation never clicks.
  After reconnect, held fingers remain suppressed until a new empty scan.

## Controls and recovery

Every experiment, including every temporary or reduced image, must keep both
USB CDC recovery commands in an independent thread. ZMK alone enables USB.
The console remains available without pairing, sensor, viewer, matrix, keymap
operation or host input. Use software for routine updates. The right switch is
unreliable. The previous standalone scope covered only the right. Left access requires separate user authorization. Never use the spare.

Run `source env.sh` from this directory. The client checks USB product,
VID/PID, interfaces, one exclusive CDC port, the existing right hardware hash,
and a version reply with CRC. The ignored .work/right.sha256 was copied
locally from the verified Experiment 4 pin. Never replace it with a value
learned from an unconfirmed board. Keep the USB host trusted.

| Command | Effect |
| --- | --- |
| `python control.py status` | Counters and link state. Interval units are 1.25 ms and age is milliseconds since the last valid scan. |
| `python control.py restart` | Acknowledge, wait 250 ms, GPREGRET[0] = 0x00, warm reboot. |
| `python control.py bootloader` | Acknowledge, wait 250 ms, GPREGRET[0] = 0x57, warm reboot to UF2. |
| `python control.py pair` | Request a 120 s window on an empty experimental profile. |
| `python control.py arm` | Explicitly request real finger output and prefer BLE. Check sync=1 before testing. |
| `python control.py disarm` | Stop touch and invalidate queued output. A reboot also disarms. |
| `python recognition.py` | Verify the native Apple driver and HID interfaces at one BLE location. |

For authorized installs run ./test.sh against the exact candidate, then use
`python install.py --from-5a5` from disarmed 5A5. Use the exact predecessor
flag for a different image. No flag expects the selected candidate already running. For earlier disarmed images, use
the matching flag (`--from-5a4`, `--from-5a3`, `--from-5a2`, `--from-5a1`
or `--from-4b4`). The installer enters UF2 by CDC,
checks the sole bootloader and its associated disk on the same USB port,
checks INFO_UF2.TXT, compares the verified bytes and copies only zmk.uf2.
Use `--resume` only after an interrupted mount in the same USB session.
A standalone bootloader command does not create an installer session.
If macOS blocks terminal access to removable volumes, use Finder Quick Look
on INFO_UF2.TXT on the checked volume. Save the local boot session marker
from .work/boot-session as the first line of ignored .work/observed-info
and the observed metadata below it. Run install.py --resume to verify
those fields, session, disk and build, then use Finder to copy only the
verified UF2 if prompted. Check the same pinned CDC version and status
before trusting the transfer. A Finder error on disappearance alone does
not establish success. Never mass erase, transfer private exports or write
the original settings.
Test both commands on real hardware after each install and record both results.

## Provenance

GPL-3.0-only. Sensor code, CDC patterns, tests and verification adapt
tps43-ble-lab 6c92d7f407bcff5adafc9aaa2d46a5b41a04a791, derived from
tps43-capture-lab 398eb13. The BLE maps, feature values, GATT behavior,
identity pattern, probe and verifier adapt zmk-multitouch-lab
5617c7754f01d44aebae0642c1b18929a4abf711, its Rust reference and
[ELAN-Magic-Trackpad](https://github.com/coelacant1/ELAN-Magic-Trackpad/tree/1852a569828aa1f690b21d7665c845a558c07474).
ZMK patch context retains upstream MIT terms. Zephyr and modules retain
their own licenses. See sources.lock for exact upstream revisions. USB
1209/0006 and Apple-compatible BLE identification are personal test values.
Management battery data is synthetic and actuator writes have no effect.

## Focused hardware tests

The AppKit probe is an optional event receiver. Open build/TPS43 Probe.app
for one window or launch it with --args --spaces for a desktop window A and
full-screen B. It displays local instructions from build/guide.txt and records
only its own events in build/events.log. Save the log before relaunching.
Run `python probe/summary.py` for aggregate results. Exclude transitions
during full-screen setup from Spaces results. Test without other pointing
devices in use.

With the user ready, the probe focused, touch disarmed, sensor clear and
the encrypted subscription active, `python hold.py` deliberately arms,
disconnects while touched, waits for reconnection, and re-arms to check
held-contact suppression. Follow the instructions in the window. The test
requests disarm on exit. Verify status after any interruption.

With the same prerequisites, `python zoom.py` prompts six alternating
spread and pinch trials. Only use it during a coordinated test. Lift
both fingers and wait for the next prompt. Extra contacts or mixed
direction events complicate scoring. The time difference between sampled
CDC contacts and matching AppKit events includes the user's motion,
host scheduling and polling. It is not transport latency.

### Comparing the MacBook trackpad and TPS43

Only run during a coordinated trial with the local probe in front. The
optional observer uses the private macOS MultitouchSupport ABI described
in the sibling Rust reference's ble-elan tools/padtest/src/macos/ffi.rs.
It checks for one built-in and one external family 129 device of the
expected size. Run recognition.py first to check the E5 driver. Keep
other external trackpads disconnected. The observer logs all callbacks
for these pads during the requested interval, including empty callbacks,
transient contact IDs, states, shape and separation. It skips absolute
coordinates and device identifiers. Keep recordings in ignored build.
Use a new filename for a new trial. A reconnection needs a fresh observer.

```sh
clang -O2 -Wall -Werror -F/System/Library/PrivateFrameworks -framework CoreFoundation -framework MultitouchSupport probe/contacts.c -o build/contacts
python recognition.py
build/contacts 120 >/dev/null 2>build/compare-mt.log
python probe/compare.py build/compare-mt.log build/events.log
python probe/test_compare.py
```

For a TPS43-only capture, append `--tps43` after the duration and before
redirection. This excludes the built-in trackpad. The optional offline
`python tests/shape_replay.py` checks the 5A2 mapping against the
5A1 encoder using the sibling capture lab’s recorded contact samples.
It does not access hardware.

For a coordinated right-board test with touch initially disarmed,
`python trial.py` opens the sample window and arms touch after the focus,
sensor, link and version checks. Use `python trial.py --zoom` for the
second-finger pinch prompt or `python trial.py --taps` for five isolated
taps. Use `python trial.py --combined` for the 5A5 scroll, zoom and tap
check. All require the built contact observer and
AppKit probe. Only TPS43 callbacks are recorded. Focus loss, loss of
synchronization, expiry or normal exit requests disarm. Verify status
after interruptions. While the trial owns CDC, exit with ⌘Tab before
using control.py. The printed ignored trial directory contains contacts.log
and status.log. Before relaunching the probe, run
`python probe/compare.py <trial-dir>/contacts.log build/events.log` and
`python probe/staggered.py <trial-dir>/status.log`.

For the separate two-device comparison above the probe must already be running and touch deliberately armed. Move one
finger and add the other while keeping the first down. Move both vertically.
Lift and repeat on each device separately. Check the window focus log before
interpreting results. AppKit has no source attribution here. The observer
runs for up to 180 seconds and does not arm, disarm or reset the board.

## Battery continuity test

Wait until the right board has stable battery power without pressing on the
assembly. Coordinate with the user. Start on USB with touch disarmed. With
the probe and contact observer built, run `python battery.py` from the repo
root after sourcing env.sh. The script verifies the pinned CDC endpoint and
the native BLE driver, arms in the focused probe and closes CDC. Follow
the prompts for unplugging, testing and reconnecting. Keep USB available.
**While USB is absent the host cannot disarm via CDC, even on focus loss.**
Reconnect promptly and check `python control.py status` for armed=0 if the
test is interrupted. A firmware restart also clears the arm state.

Check that E5 USB was absent, the BLE driver was present, the TPS43
observer recorded contacts, and AppKit recorded the expected events in
the same window. Compare the pre/post uptime with elapsed time. An uptime
reset invalidates continuity. The helper records observations only. It
does not measure charge, current or battery life.

For a held-contact continuity check use `python battery_hold.py` with the
same prerequisites. When the pad starts clear, the helper arms it over
USB and waits for synchronization before prompting. If a finger is already
present, it leaves input disarmed and checks power and BLE only. It never
requires lifting a contact during the unplug or reconnect. It observes the
native HID session for up to 15 seconds without USB, then prompts for USB
return. Confirm the pinned CDC status after the test. A reboot invalidates
counter deltas. Do not rely on force against a loose connection.
