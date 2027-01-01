# Corne TPS43 · macOS

The right half runs ZMK, the TPS43 and the Mac connection. The left half
sends keys over the encrypted split. Its only optional USB function is recovery. A single
Mac pairing carries keyboard, consumer reports and native Apple multitouch.
No companion app or serial command is required for daily use.

**Daily firmware installed on both halves on 2 January 2027.** The
right has one Studio port. The left has no application USB interface.
Both require physical double reset for updates. The [click calibration trial](PRESSURE.md)
applies to the earlier press1 image. See the [handoff](HANDOFF.md)
for USB trials, recovery and Studio checks. The [earlier gesture and typing trials](results/6b/README.md)
belong to `corne-6b-verified`.

**[Daily production build and rollback](DAILY.md)** · Select
`TPS43_PROFILE=daily` for provisioned boards. This profile keeps Studio
on the right and omits recovery on both halves by default. Repair and
prove physical reset and UF2 access before installing it. Set
`TPS43_RECOVERY=1` to restore both commands. Every experiment still
requires independent CDC recovery.

## Firmware and experiments

Build and test the current keyboard from this directory. The
[experiment index](docs/experiments.md) links the four earlier labs,
their measurements and offline checks. The archived builds are separate
from the daily firmware.

## Everyday use

- Connecting the **right** USB data cable selects USB keyboard, consumer
  and native multitouch. Touch waits for a successful Mac feature read
  and a new valid clear scan. The left half still uses the wireless split. A
  charge-only connection does not select USB keyboard mode.
- Without USB HID, ZMK uses the connected BLE profile. Touch starts after
  encryption, subscription, a sufficient MTU and a new, valid all-clear scan.
  Lift any fingers resting on the pad at startup or reconnect. Typing never
  suppresses touch. A missing sensor does not block typing.
- Release other keys and lift fingers before switching. Hold the left **Lower**
  thumb key and tap **A** for USB, **S** for BLE or **D** to unlock Studio
  while using USB. These replace the stock Bluetooth selectors. The next
  USB data connection or reboot with USB configured selects USB again.
  A temporary BLE outage can fall back to USB until BLE returns.
- The [default layout](examples/corne/macos.keymap) keeps the stock 42-key
  typing, numbers, arrows and symbols. Lower+Ctrl now sends Ctrl. There is
  no touch toggle. An exposed contact cancelled by a fault or route change
  can still interrupt the shared Mac BLE link.

### ZMK Studio

Use the right half in USB mode. In daily firmware with recovery off,
keyboard HID is on 2 and Studio is the sole serial port on 3/4.
On the previous press1 right, recovery uses 2/3, keyboard HID 4 and Studio 5/6.
Choose the Studio port in ZMK Studio and press Lower+D when asked to unlock.
Keep a reachable Studio unlock binding when editing. Save to persist changes
on the right. Studio relocks when leaving USB or after ten idle minutes.
Close Studio before maintenance. The Mac received a locked response over
the Studio port with recovery active. Editing in the app and retaining
a saved change across a physical reboot remain to be tested.

Only the six-column layout is exposed for editing. The original split
layout index is unchanged. The three layers can be remapped, including
media, tap/hold and output bindings. Studio over BLE is disabled to preserve
the Mac service layout. The firmware has no assignable touch behavior yet.

## Build and test

Use Apple Silicon macOS with Xcode command line tools, uv, Git, CMake and
Ninja. On a fresh clone, `./setup.sh` downloads the [pinned sources](sources.lock),
Python dependencies and checked SDK archives into ignored `.work/`. Once
provisioned, build serially from this directory, offline. For production
use the [daily instructions](DAILY.md#build-offline). The commands below
rebuild the earlier experimental pair. On an existing 6B
checkout, run `source env.sh` and `uv pip install -r requirements.txt` once
to add the pinned protobuf compiler and Python runtime.

```sh
source env.sh
(
  export TPS43_PROFILE=experiment
  for image in 6BR 6BL; do
    TPS43_IMAGE=$image ./build.sh && TPS43_IMAGE=$image ./test.sh || exit 1
  done
)
```

The defaults are `experiment` and 6BR. Output goes to
`build/cleanup/press1/6BR/zephyr/` or `build/cleanup/mac2/6BL/zephyr/`, separate
from the tagged and rollback files. Always rebuild with `./build.sh`. It
checks dependency revisions, applies `zmk.patch` and `zephyr.patch` to the
pinned checkouts and reverses them on exit. Direct Ninja misses the patch. The optional
[stock comparisons](BASELINE.md) lack recovery and must never be installed.

`examples/corne/6b.conf` and `6b.dtsi` hold shared settings. The role
fragments and overlays select the two shields and enable the sensor only
on the right. ZMK assigns keyboard and consumer reports 0x31 and 0x32 to
avoid the touch IDs. The patch also gates pairing, reserves queue space for
releases and retries transient notification errors. The build links no
host probes or test code. The [optional Mac tools](probe/README.md) include
a key viewer, focused trials and offline analysis.

## Operation and troubleshooting

The commands in this section are for the experimental profile.
The installed daily right has no recovery port. Its sole port is for Studio.
Hardware work requires separate authorization for the particular board.
Keep both on USB power. Use a trusted Mac, the existing private pin for
each side and the exact role. The client checks product, VID/PID, serial
hash, interface classes, the recovery interface, exclusive port access,
location, CRC and firmware version. Never enroll an unknown device or
substitute the other side's pin.

`TPS43_IMAGE=6BR` and `TPS43_IMAGE=6BL` select press1 and mac2 respectively.
Set `TPS43_PRESSURE=0` for the right mac2 predecessor only.
Use `--mac1` only for a mac1 predecessor.
Use `--baseline` only for a board still on the older tagged 6B firmware.
For example, `TPS43_IMAGE=6BR python control.py --baseline status` expects
`TPS43/6BR`. Without the flag it expects `TPS43/6BR-press1`.

| `python control.py` command | Effect |
| --- | --- |
| `status` | Right touch and host state, or left split state. Uptime and scan age are milliseconds. |
| `keys` | Split security, queue drops and notification failures including retries. |
| `arm` | Right only. Clear the diagnostic inhibit and request BLE. Wait for `sync=1` after a valid clear scan. |
| `arm-usb` | Clear the inhibit on an already selected USB route with a successful feature read. |
| `disarm` | Right only. Inhibit touch until arm or restart. An exposed contact can disconnect the shared host link. |
| `usb` or `ble` | Select keyboard preference on the disarmed right. Release all keys first. |
| `pair` | Request 120 seconds of host pairing on an empty right profile. |
| `restart` or `bootloader` | Independent warm restart or direct UF2 on the selected side. See recovery below. |

- On USB check `usb=1 feature=1 armed=1 sync=1`. The `usb_tx` and `ble_tx`
  counters count accepted touch submissions, including idle packets.
  On BLE check `paired=1`, `sec>=2`, `sub=1`, `mtu>=59`,
  `ble=1`, advancing `valid`, fresh `age` and `err=0`. Lift all fingers
  after arm or reconnect. `interval` uses 1.25 ms units. `faults` includes
  palm rejection. `dropped` includes superseded and late samples.
- A saved peer reconnects automatically. For an authorized first introduction
  of two unpaired, pinned halves only, clear and disarm, then run `python join.py`
  once. It exchanges static addresses privately via USB for a 120 s split
  window. The host pairing gate stays closed. Just Works cannot authenticate
  an active attacker. Check `split_sec>=2` on both sides and test real keys.
- Only one Mac profile is allocated. On the older tagged and clean 6B
  images, **Lower+Ctrl clears the host bond**. Do not use it on those images.
  Never erase working bonds to repeat a trial.
- During authorized diagnostic trials, explicitly disarm before selecting BLE
  over CDC. The inhibit survives route changes until arm or restart. For USB trials
  select `usb` while disarmed and use `arm-usb`.

## Recovery and authorized experimental installation

Every experiment on **both roles**, including temporary probes and reduced
builds, must retain a dedicated USB CDC thread independent of BLE, sensor,
viewer, keymap, matrix and input. ZMK enables USB once. Use software routinely.
The right switch is unreliable and is a fallback only if firmware or USB fails.
On the confirmed nRF52840-nicenano targets with UF2 0.6.0 and S140 6.1.1,
send the CRC-protected `RESTART` or `UF2` ACK, wait 250 ms, write GPREGRET[0]
to 0x00 or 0x57 respectively, then call `sys_reboot(SYS_REBOOT_WARM)`.
The IQS sensor reset is separate.

1. Obtain current board-specific permission. Verify the exact candidate with
   `./test.sh` for each role. Confirm both linked commands, armed and disarmed
   where applicable, USB identity, controller pin, app and partition bounds.
   Keep MBR, SoftDevice, bootloader, settings, bonds and backups intact.
2. Select one role at a time with `export TPS43_IMAGE=6BR` or `6BL`.
   Confirm a clear, disarmed right, release all keys and unlock macOS.
   `python install.py --from-6b` requires the tagged predecessor on that side.
   Use `python install.py --from-mac1` for the mac1 predecessor.
   Use `--from-mac2` for an installed mac2 predecessor.
   `python install.py` alone requires the selected version for a reinstall.
   It rechecks the image and both handlers, requests CDC UF2 entry and checks
   the sole associated boot volume at the same location and its metadata.
3. Use `--resume` only for that uninterrupted installer session. A standalone
   bootloader command creates no session. If macOS restricts access, read
   `INFO_UF2.TXT` via Finder Quick Look. Put the exact session marker from
   `.work/boot-session` on line one of `.work/observed-info`, followed by
   the observed metadata. Append `-left` to both filenames for 6BL. Recheck
   with `python install.py --resume` and copy only the verified UF2 via
   Finder if prompted. Never copy exports or erase flash.
4. Confirm pinned return, new CDC version and status on the same port.
   A Finder −36 error on disappearance proves nothing by itself. At the
   next authorized installs, test and record both paths on each confirmed
   board with `python warm_check.py` after 10 seconds of uptime and a direct
   UF2 reinstall. Recheck return and both bonds. Never reset both together.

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
- Touch follows the selected ZMK endpoint. BLE requires an encrypted subscribed
  active profile, MTU at least 59 and a new valid empty scan. The encoder maps
  1024 × 1024 through the 180° orientation into a centered contact region.
  The module defaults to the full advertised 150 × 90 mm surface.
  The Corne sample sets CONFIG_TPS43_APPLE_WIDTH_MM=43 and
  CONFIG_TPS43_APPLE_HEIGHT_MM=40 in [6b-right.conf](examples/corne/6b-right.conf).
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
- On BLE, cancellation while exposed tears down the BLE link to avoid completing
  a possible tap. This also interrupts the keyboard on that connection.
  Endpoint loss, disarm and unrecoverable delivery errors use the same
  conservative recovery. Confirm on macOS that cancellation never clicks.
  After reconnect, held fingers remain suppressed until a new empty scan.

## Wired implementation

The press1 right uses all seven non-control IN endpoints. The installed
daily right with Studio uses five. Without either CDC the three HID functions use three. The installed Mac
AppleUSBTopCase driver matches management on interface 0 and multitouch on 1.
The Rust USB experiment's actuator had no physical output and is omitted on
USB. BLE retains its three Apple services. Management answers the synthetic
battery poll and rejects writes. The 110-byte USB map, ID-prefixed feature
responses and 1 ms interrupt polling follow the Corne Rust USB experiment
and ELAN reference. USB adds report ID 2 to the shared encoder payload.
The maximum 57-byte packet fits one 64-byte interrupt transfer. The 72-byte
device record uses EP0. Zephyr's CDC patch corrects the call management
data interface for both relocated functions.

USB cancellation clears state, type and shape before an idle header without
sending a normal lift. Same-host clears can wait for resume. A new session
discards old clears and requires a fresh handshake. The linked tests exercise
this logic. False-click rejection during an active cancellation still needs
hardware validation.

## Provenance

GPL-3.0-only. Sensor code, CDC patterns, tests and verification adapt
[tps43-ble-lab](labs/04-ble-transport/README.md) at 6c92d7f, derived from
[tps43-capture-lab](labs/03-tps43-capture/README.md) at 398eb13. The BLE maps, feature values, GATT behavior,
identity pattern, probe and verifier adapt [zmk-multitouch-lab](labs/02-zmk-multitouch/README.md) at 5617c77,
its [Rust reference](labs/01-usb-multitouch/README.md) and
[ELAN-Magic-Trackpad](https://github.com/coelacant1/ELAN-Magic-Trackpad/tree/1852a569828aa1f690b21d7665c845a558c07474).
ZMK patch context retains upstream MIT terms. Zephyr and modules retain
their own licenses. See sources.lock for exact upstream revisions. USB
05ac/0265 on the right and Apple-compatible BLE identification are personal
compatibility experiments. Revisit identifiers before distribution.
Management battery data is synthetic and actuator writes have no effect.
