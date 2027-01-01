# How the Corne gained native macOS multitouch

The [firmware at the repository root](../README.md) runs on the keyboard.
The four labs below preserve the tests that led to it. Each lab describes
the hardware and software at the time of that test. For the installed
pair, see the [current handoff](../HANDOFF.md).

| Experiment | What it established | Evidence |
| --- | --- | --- |
| [1. Rust USB and BLE](../labs/01-usb-multitouch/README.md) | Synthetic contacts produced native gestures. A keyboard and trackpad could share one BLE pairing. | [USB and BLE trials](../labs/01-usb-multitouch/HANDOFF.md) |
| [2. ZMK multitouch](../labs/02-zmk-multitouch/README.md) | A ZMK key press and release reached macOS during a synthetic scroll over one encrypted connection. | [AppKit measurements](../labs/02-zmk-multitouch/results/measurements.txt) |
| [3. TPS43 capture](../labs/03-tps43-capture/README.md) | Polling the IQS572 without RDY yielded 117 valid one-finger reads per second in the fast trial. | [Timing by contact count](../labs/03-tps43-capture/results/fast-comparison.txt) |
| [4. BLE transport](../labs/04-ble-transport/README.md) | Comparing the same real contacts over USB and BLE isolated delivery timing from gesture recognition. | [Transport measurements](../labs/04-ble-transport/results/measurements.txt) |

The integrated firmware followed these tests. See the [host BLE study](../results/6a/README.md),
[split keyboard trials](../results/6b/README.md), [pressure measurements](../PRESSURE.md)
and [daily build options](../DAILY.md). The [earlier design discussion](../labs/02-zmk-multitouch/ARCHITECTURE.md)
includes ideas that were never implemented.

## Offline checks

After [setting up the root build environment](../README.md#build-and-test),
run these commands from the repository root.

```sh
source env.sh
./labs/check.sh
```

This checks the ZMK protocol against its recorded frame hash, exercises
both contact trackers, checks the axis calculations and BLE host logic,
and regenerates the BLE summary from the published aggregates. No board
is needed. Lab 1 has separate Rust dependencies and library tests. Its
[build script](../labs/01-usb-multitouch/build.sh) fetches the pinned
upstream source. The optional Lab 2 Rust comparison also uses the
patched dependency created by Lab 1's BLE build.

## Archive scope

Lab 1 came from an unversioned working directory. Labs 2–4 retain their
individual commits with the original repository and revision in each
`Imported-from` trailer. Paths and authorship were normalized for publication.
Each lab retains its license and dependency pins. Historical references to
installed images and pairing states apply only to the original experiments.

Compiled firmware, vendor checkouts, device exports, raw traces and local
logs stay outside Git. The historical lab scripts that replay those files
or check image hashes need the original local artifacts. Only summary
measurements and checksums are included. Keep new captures local.

## Recovery for future experiments

Treat the historical images as source references. Some predate the
[software recovery requirement](../labs/03-tps43-capture/BLUETOOTH.md#required-recovery-in-every-experiment).
Every new experimental image on either half, including probes and reduced
builds, must support both warm restart and direct UF2 entry through a
dedicated USB CDC path independent of BLE, sensor, keymap, matrix, viewer
and host input. Use software for routine resets. The right switch is
intermittent. A sensor reset is a separate operation.

Before installation, verify both linked commands, board identity,
application bounds and the target bootloader request. On the confirmed
nice!nano UF2 0.6.0 target, complete the CRC acknowledgement, wait 250 ms,
set GPREGRET[0] to 0x00 for restart or 0x57 for UF2, then warm reboot.
Test and record both paths at the next authorized resets. Carry these
requirements into future briefs and handoffs. The physical-reset-only
daily configuration is for provisioned production boards.
