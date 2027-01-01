# macOS daily firmware

**Daily images installed on both halves.** The right entered UF2 by
physical double reset once. Repair and continued reliability of its
intermittent switch are unconfirmed. See the [installation record](HANDOFF.md).
The default daily images rely on physical reset. Prove physical UF2 entry
on each intended board before installing a release without recovery. Keep the
recovery-equipped builds for bring-up. Never use a recovery-free image as a
probe, reduced experiment or developer build.

## Build offline

Follow the [prerequisites](README.md#build-and-test). Run the wrappers
serially because they temporarily patch the same pinned checkouts. In a
fresh shell from this directory, with no other TPS43 overrides, run

```sh
source env.sh
(
  export TPS43_PROFILE=daily
  for image in 6BR 6BL; do
    TPS43_IMAGE=$image ./build.sh && TPS43_IMAGE=$image ./test.sh || exit 1
  done
)
```

Set the following **inside the subshell** for other production variants,
using the same flags for the build, tests and any later pinned client.

- `export TPS43_RECOVERY=1` restores the dedicated CDC on either role.
  It accepts only `version`, `restart` and `bootloader` through
  `python control.py`. These commands use the private pin and CRC.
  No status, disarm, pairing, permit, capture or route commands are present.
  The experimental warm-check script requires status and cannot be used here.
- `export TPS43_STUDIO=0` removes the right Studio port, RPC worker and
  editing support. The left already has no Studio. Saved remaps, layer order
  and the behavior ID table still load. Studio unlock bindings, including
  stock Lower+D, are inert. Rebuild with Studio enabled to edit again.
  Without either CDC the right enumerates only the three HID interfaces.
- Omit `TPS43_PROFILE` or set it to `experiment` to select the experimental
  defaults, right press1 and left mac2. Select `TPS43_PRESSURE=0` for right mac2 or
  `TPS43_PRESSURE=1` for right press1. Every experiment requires recovery
  and its normal role interfaces. Daily rejects pressure and only supports
  previously provisioned peers. For first enrollment use the
  [experimental pairing workflow](README.md#operation-and-troubleshooting).
  Never clear working bonds.

Outputs are under `build/cleanup/<variant>/<role>/zephyr/`. The application
file is `zmk.uf2`. Use `python image_config.py` with the same flags to
print the exact build directory, shield and input fragments. The release
has no automatic installer. `install.py` and its resume path explicitly
reject daily builds, including daily with recovery. The experimental
installer depends on disarm, status and a pinned return.

## Offline measurements

Measured on 2 January 2027. Flash and RAM are linker allocations in bytes. Endpoint counts exclude EP0.
Interface and port counts come from the linked descriptor fixup in the ARM
simulator. The installed daily right also matched the interface and port
counts on macOS.

| Role | Variant | Flash | RAM | Interfaces | IN / OUT | CDC ports |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 6BR | press1 (previous) | 266876 | 113080 | 7 | 7 / 2 | 2 |
| 6BR | mac2 | 266276 | 112432 | 7 | 7 / 2 | 2 |
| 6BR | daily (installed) | 248248 | 105440 | 5 | 5 / 1 | 1 |
| 6BR | daily-recovery | 249920 | 112152 | 7 | 7 / 2 | 2 |
| 6BR | daily-no-studio | 230304 | 96800 | 3 | 3 / 0 | 0 |
| 6BR | daily-no-studio-recovery | 233936 | 104784 | 5 | 5 / 1 | 1 |
| 6BL | mac2 (previous) | 187904 | 66080 | 2 | 2 / 1 | 1 |
| 6BL | daily (installed) | 160460 | 52616 | 0 | 0 / 0 | 0 |
| 6BL | daily-recovery | 174972 | 65960 | 2 | 2 / 1 | 1 |

The default pair saves 46,072 bytes of flash and 21,104 bytes of RAM
across the two controllers. Each has its own memory. The six production
UF2s start at 0x26000. Check the role and variant before comparing hashes.

| Role | Variant | Last byte | UF2 SHA-256 |
| --- | --- | --- | --- |
| 6BR | daily | 0x629ff | `4c505b817f83ef7875d7184ca3de3b6d83868a824e30165308b7330ac472c265` |
| 6BL | daily | 0x4d2ff | `e44d92402cf552ef7e2f8220c545c8f65dd2f468bbb2058a7cd6bea00864742e` |
| 6BR | daily-recovery | 0x630ff | `db3a213cac5983d641f08cae301341a82fe8831f16a32a4ccc40a3d7061faadc` |
| 6BL | daily-recovery | 0x50bff | `fef6ac9f3fd87fc574a08bc8da09059d646885325b40125fc76017eeea422772` |
| 6BR | daily-no-studio | 0x5e3ff | `d27004f989427064b36f8392ee1306d3529639ae5264f3ba56232fce1000b729` |
| 6BR | daily-no-studio-recovery | 0x5f1ff | `a5f88eefe2588ef3240a565bcae027a69e9ae840b7bd7d738f3b97f23a8be47d` |

## What runs

The right keeps USB Apple management and touch at interfaces 0 and 1.
With recovery off, keyboard and consumer share HID 2 and Studio uses CDC
3/4. With recovery on, recovery occupies 2/3, HID 4 carries keyboard and
consumer, and optional Studio uses 5/6. This order keeps a Studio-only
port out of the older recovery client's search. The left has either CDC
0/1 or no application USB stack. There is no left host HID. Bootloader
USB is independent. Studio receives interrupts and blocks waiting for RPC.
It keeps the USB-only unlock, timeout, disconnect lock and bounded writes.

Both daily halves omit the unused one-second ZMK activity timer and its key
listener. Sleep, battery monitoring, lighting, displays, WPM, console, shell
and logging are off. Daily drops the boot banner and verbose fault and
Bluetooth assertion text. Assertions and the existing Bluetooth settings
key formatter stay enabled. Only recovery builds retain the Zephyr
`sys_reboot` failed-reset fallback print, with no console. The default
daily images have no recovery worker, 4096-byte stack, CDC FIFOs or
30 ms DTR / 8 ms receive polling for that function.

The press1-only RAM recorder and per-scan observation work, status
formatting, touch statistics, drop and retry counters, pairing window
workers and split security telemetry are absent. Link encryption checks,
retry and release behavior, session invalidation and clear-scan gates
remain. The right keeps its sensor thread, active and idle cadence, touch
sender including its 250 ms readiness check, completion callbacks, retries
and lift tail. No queue, stack or allocator bounds were guessed smaller.
The calibration UI, probes, replay, test runners and simulated input are
host programs. None starts in firmware.

The static BLE service list is unchanged. Both roles have GATT, GAP and
Device Information. The right adds Battery, the three Apple HID services
(management, touch, actuator) and ZMK keyboard/consumer HID. The left adds
the split service. No BLE Studio or diagnostic service is present. Keep
the Apple feature reports, including synthetic battery and inert actuator,
for compatibility. Pressure clicks and Windows support remain deferred.

## Recovery, rollback and physical checks

Obtain fresh permission for each board and operation. Work on one confirmed
half at a time. Preserve private exports and known-good UF2s. Before any
install verify the exact UF2, ELF and binary with the matching test wrapper.
Confirm the role, private pin, physical board and USB location while still
running the known firmware. Release keys and clear the pad. Disarm the
experimental right for maintenance. Use software routinely where available.
For production without recovery, confirm the repaired switch actually
enters the bootloader with two quick resets over USB data. Do this while
a proven recovery-equipped application can still be restored. Do not
assume a solder repair, reset-pin configuration or USB cable works.

At each authorized transfer require a single NICENANO mount tied to the
same USB location and verify INFO_UF2.TXT for nRF52840-nicenano, UF2
0.6.0, S140 6.1.1. Stop on ambiguity. Use only the matching verified
application UF2, within 0x26000–0x6dfff. Preserve MBR, SoftDevice,
bootloader, NVS 0x80000–0x83fff, settings and bonds. No erase or settings
reset. A disconnected volume or Finder error does not confirm success.
With no recovery, there is no CDC version check. Confirm right USB identity,
driver binding and real input, and left split reconnection and real keys.
The left has no application USB identity in this mode.

To restore software recovery, build and verify the same role with
`TPS43_RECOVERY=1` or the appropriate experiment. A flag cannot change
running firmware. From a recovery-free release, physical double reset and
a board-specific authorized UF2 transfer are required. Reconfirm the pinned
version and test both commands after return. For full rollback, the original
experiment branch at `e58da56` and the press1 and mac2 images remain
separate. Compare hashes against [PRESSURE.md](PRESSURE.md) and
[HANDOFF.md](HANDOFF.md) before use.

Every experimental image on both roles, including temporary probes and
reduced builds, must keep the independent dedicated CDC thread for
`RESTART` and `UF2` without BLE, sensor, matrix, keymap, viewer or input.
ZMK enables USB exactly once. Verify both linked paths before installation,
armed and disarmed where applicable. Require the complete CRC ACK, 250 ms,
GPREGRET[0] 0x00 or 0x57 respectively and SYS_REBOOT_WARM on the confirmed
targets. Test and record both commands at the next authorized resets on
each board. Sensor reset is separate. Carry these rules into every
experiment and handoff.

The installed right passed the USB driver and port check. The user confirmed
real left-hand keystrokes through the right after the left update. Still verify
gestures and typing on both routes, consumer releases, repeated split and
Mac reconnects, saved remaps over a reboot,
Studio editing and relock, replug, suspend/resume and held-contact
cancellation without false clicks. Battery life and endurance are unmeasured.
