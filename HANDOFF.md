# Corne TPS43 · daily production pair · 2 January 2027

## Left production installation

After the right installation, the user separately confirmed connecting
and resetting the left. The board was already in UF2. Its bootloader
serial matched the private left pin directly. The sole NICENANO mount,
USB location and boot session were checked together, including
nRF52840-nicenano, UF2 0.6.0 and S140 6.1.1. No live mac2 version
query or software reset was attempted on this already reset board.

The 6BL daily image from `685f210` passed its offline wrapper. The mac2
rollback matched the recorded hash and the rebuilt mac2 linked RESTART
and UF2 checks passed. The selected daily UF2 SHA-256 was
`e44d92402cf552ef7e2f8220c545c8f65dd2f468bbb2058a7cd6bea00864742e`.
The verified application spans 0x26000–0x4d2ff with NVS at
0x80000–0x83fff. One exclusive file write accepted all 321024 bytes
and filesystem sync returned. NICENANO disappeared. The initial USB
inventory parser rejected an empty response. Three follow-up registry
checks returned no USB devices, consistent with the left daily image
having no application USB stack. No retry or independent flash readback.

The user confirmed that real left-hand keys worked with both halves
powered and the right connected to the Mac. This confirms split key
delivery. Link security was not measured live. No right or spare
firmware operation during this step. Neither production image has
recovery CDC. Any subsequent firmware transfer requires fresh board-specific
authorization and physical bootloader access.

## Right production installation

The right now runs the 6BR daily build from `685f210` with Studio enabled
and no software recovery. The left was still on mac2 at the time of
this right-only operation.

The exact right [daily UF2](DAILY.md#offline-measurements) passed the offline
test wrapper and matched SHA-256
`4c505b817f83ef7875d7184ca3de3b6d83868a824e30165308b7330ac472c265`.
It spans 0x26000–0x629ff and retains NVS 0x80000–0x83fff. Both right
rollback hashes matched. The [press1](PRESSURE.md) predecessor passed
linked recovery checks armed and disarmed. Its pinned CRC version, USB
location, clear scans and disarm were confirmed before the transfer.

The user confirmed a physical right double reset. One NICENANO volume
matched that location, nRF52840-nicenano, UF2 0.6.0 and S140 6.1.1.
One Finder copy returned −36 on disappearance. The same right serial pin
returned in a new session at the same location with the expected five
interfaces. Management bound on 0, AppleMultitouchTrackpadHIDEventDriver
and AppleMultitouchDevice on 1, keyboard HID on 2 and the sole CDC
function on 3/4 for Studio. No recovery CDC. No independent flash readback,
Studio RPC or live input test. No pairing, settings changes or bond erase.

This confirms one successful physical entry. Switch repair and ongoing
reliability are unconfirmed. The right now needs physical double reset to
restore a [recovery-enabled build](DAILY.md#recovery-rollback-and-physical-checks).
Do not use experimental commands on its Studio port. Recheck typing on
both halves, split and Mac reconnection, native gestures and route changes,
consumer reports, Studio editing, suspend and cancellation. Keep pressure
clicks off. Carry the mandatory experimental recovery checklist below forward.

## Offline builds

All nine variants passed the serial offline wrappers. The rebuilt right
press1 and both mac2 UF2 hashes match the installed-image records below
and in [PRESSURE.md](PRESSURE.md). See the [resource and hash table](DAILY.md#offline-measurements)
for the six production variants. Linked checks covered runtime USB
descriptor assignment and endpoint tables, both software commands wherever
present, the synthetic bond key format, saved remaps with and without
Studio, USB and BLE touch, keyboard and split behavior. Existing KSCAN
deprecation warning. Hardware results below belong to earlier images.

## Previous mac2 installation

Both halves previously ran mac2 from 344a66e. The right finished on USB with
touch armed and synced, zero contacts, faults, drops and key failures, Mac
and split security 2. No pairing, settings edits or bond erase. For the
previous right version only, select `TPS43_PRESSURE=0`.
Keep both powered. Obtain fresh board-specific permission for further tests.

## Hardware evidence

Both mac1 rollback hashes still matched. The right acknowledged UF2 from
mac1. Both right mac2 recovery commands then passed. Warm restart returned
on the same pinned port with a new session and uptime 35206 → 4087 ms.
Direct UF2 and reinstall returned mac2 at the same location. Each transfer
matched the sole mount, board, bootloader and SoftDevice below. Finder
reported −36 on disappearance in both cases. Pinned CRC and version replies
confirmed return. No independent readback. Studio on 5/6 answered locked
while recovery on 2/3 answered version.

The left was updated separately after the gesture and typing trials below.
It passed the offline suite and both linked recovery checks before installation.
The mac1 left acknowledged UF2. The mac2 left then acknowledged a warm
restart with a new USB session and uptime 15578 → 3410 ms. The split was
encrypted again by 5239 ms. Direct UF2 from mac2 and reinstall also passed.
Each copy matched the sole mount, pinned location and boot metadata below.
Finder reported −36 on disappearance both times. Both returns were verified
by the left pin, CRC and mac2 version. The right stayed running. Both sides
reported split security 2 with zero drops and failures at the final check.
Physical typing was not repeated after the left update.

The USB driver on interface 1 published AppleMultitouchTrackpadHIDEventDriver
and AppleMultitouchDevice. Both USB and BLE devices were present in the
native observer, separated by IORegistry transport. Real TPS43 trials used
the focused AppKit probe. No input was generated by software.

- USB gestures yielded 1909 native callbacks, zero BLE callbacks and zero
  BLE touch submissions. The window recorded pointer motion, one tap pair,
  258 precise non-momentum scroll events, 45 magnifications and 128 rotation
  events. Two late joins after 0.73 and 0.56 s of sampled single contact
  produced 143 and 88 nonzero scroll updates in the measured pair windows.
  A partial three-finger swipe revealed the neighbor for 2.95 s and reversed.
  A full swipe committed, with the Space notification about 0.20 s after
  the last focused status sample.
- USB typing yielded 548 precise scroll events and 15 A and 13 J down/up
  pairs. BLE with the cable attached yielded 354 and 6 A and 2 J pairs.
  Both halves had presses and releases during moving scroll on both routes.
  Each observer saw zero callbacks on the inactive route and its firmware
  counter stayed fixed. Lower+S then Lower+A switched as intended. Each
  typing window included a click pair. The user reported no issues.
- Physical replug, suspend, consumer keys, held-contact cancellation and
  false clicks during cancellation remain unverified on hardware. These
  paths have offline coverage. No battery or endurance trial. Keep private
  evidence in ignored build/mac2 and .work/mac2-install.

## Previous mac2 offline builds

Pinned serial build and test passed on both roles, including linked ARM
recovery, USB runtime descriptor assignment, handshake and transport,
suspend release, split, sensor and Studio tests. Existing KSCAN warning.

| Role | Flash | RAM | Last UF2 byte | SHA-256 |
| --- | ---: | ---: | ---: | --- |
| 6BR-mac2 | 266276 | 112432 | 0x670ff | `8760bc1827f866a666368a0eacbd5a513f74684c36c7850710e3b3b7e3c76f07` |
| 6BL-mac2 | 187904 | 66080 | 0x53dff | `78754aafa920b460de8501319c4e200d61ad504e5a3825c09aa0974d1b720f49` |

See [operation and compatibility notes](README.md). The previous mac1
installation record is preserved in Git at 6b2026d.

## Mandatory recovery for both halves and every future experiment

Carry this into every experiment brief and handoff, including temporary
probes and reduced builds. Keep a dedicated independent USB CDC thread
for warm restart and direct UF2 without BLE, a working sensor, viewer,
keymap, matrix or host input. ZMK initializes USB exactly once. Use software
routinely. The right switch is unreliable. Sensor reset is separate.

For each confirmed nRF52840-nicenano with UF2 0.6.0 and S140 6.1.1, verify
the complete CRC-protected `RESTART` or `UF2` ACK, 250 ms delay,
GPREGRET[0] 0x00 or 0x57 respectively, then SYS_REBOOT_WARM. Reconfirm
both linked paths before any install, armed and disarmed where applicable,
plus the exact role, private hardware pin, USB location, boot metadata and
application range 0x26000–0x6dfff. Preserve each board's separate experimental
NVS at 0x80000–0x83fff. Never erase settings or bonds or modify MBR, S140
or bootloader. Keep private exports and rollback copies intact. Older
single-bond builds may fail to restore the host after split enrollment.
