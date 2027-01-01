# Proposed Experiment 4 · Real TPS43 over Bluetooth

> **Archived experiment.** This record describes the original bench setup. See the [experiment index](../../docs/experiments.md) for omitted files and recovery requirements. Use the [current firmware](../../README.md) for the keyboard.

## Starting point

The right nRF52840 is running capture v6. Its USB CDC viewer, sensor tests and recovery commands work. The left remains on the synthetic Experiment 2 build. Do not flash the left or spare. Use a separate workspace and retain this lab for a wired baseline. Close TPS43 Live before accessing the serial port. See [recovery and software bootloader entry](README.md#software-reset-and-recovery).

Use the current right-side settings for both USB and BLE measurements. The user chose finger split 8 and palm threshold 15. The active viewer also had touch set/clear multipliers 13/9, 390 kHz I²C, a 6 ms requested active cycle, light dynamic IIR filtering (09), 1024 × 1024 and the default display rotation of 180°. This profile was saved locally for subsequent viewer launches. The [fast measurements](FAST.md) used different thresholds and split 5. Re-measure with this profile. Preserve the identity check and explicit address, and keep the OS-neutral tracker separate from BLE encoding.

The last viewer session counted 488 invalid samples and zero observed sequence gaps at the time of saving. The existing counter combines intentional suppression (such as palm rejection) with faults. Record counts by cause before attributing invalid samples to the radio or treating them as lifts.

## Required recovery in every experiment

The user requires every future experimental image to keep **both software restart and software entry to UF2**. The right reset button works intermittently. Use the software path for ordinary resets and updates. Carry this requirement into every subsequent test brief, even for a minimal build.

1. Keep a small USB CDC control path independent of sensor initialization, BLE pairing, the matrix and the optional viewer. Keep the two recovery commands available when diagnostics are removed. A stream must have a way to stop and return to command handling. No remote BLE reset is required.
2. For the installed v6 firmware close TPS43 Live, run `source env.sh` in this directory and use `python capture.py status` to verify the target. Use `python capture.py restart` for a warm restart or `python capture.py bootloader` to enter NICENANO before an authorized update. `sensor-reset` only resets the IQS572. Future images need a matching host command that checks the new USB identity. The present capture client deliberately refuses HID.
3. [The command handler](firmware/src/main.c#L229) acknowledges the exact command, waits 250 ms, sets volatile GPREGRET index 0 to 0x00 for normal restart or 0x57 for UF2 and calls sys_reboot(SYS_REBOOT_WARM). This mapping is verified for the right nice!nano UF2 0.6.0 bootloader. Confirm the target before reusing it elsewhere. Keep CONFIG_REBOOT enabled and avoid flash or settings writes for this operation.
4. Before flashing each candidate, test the actual linked handlers, including the response, retained value and reboot call. [The ARM test](tests/arm.py#L230) demonstrates how. Check the application-only flash boundaries separately. At authorized hardware checks, verify normal re-enumeration and UF2 entry. Record which image was tested. A crashed app or failed USB still needs physical recovery.

## Integration boundary under discussion

Treat [the architecture record](../02-zmk-multitouch/ARCHITECTURE.md) at 5617c77 as provisional. The current right-side sensor and slot tracker are reusable candidates. The proposed core/platform/lab separation has **not** been implemented. Discuss the boundary with the user before a broad refactor. Keep Experiment 3 intact as a wired reference. Leave the 228,000-byte capture array, old ASCII stream, alternative addressing tests and viewer-specific formatting out of the integrated path. Keep optional tuning and diagnostics separate from essential USB recovery.

The current tracker follows the sensor's slot assignments. It does not reconstruct physical identity after merging or reordering. Carry monotonic time, sequence, validity and explicit lifts into a transport-neutral interface. Define bounded release on stale input and handle disconnects before enabling real host input. The compact viewer packets omit explicit lifts and truncate IDs and time. Use the underlying tracker events for the encoder.

## Proposed test order

1. Use the same acquisition path for a fresh wired baseline and active BLE. Keep counters in RAM and avoid frame-by-frame text logs. Measure valid reads, sensor cycle, missed targets, cadence percentiles, transitions and invalid reasons for one, two and three fingers.
2. Start with a non-input BLE test characteristic and a Mac receiver. Carry monotonic sequence numbers and acquisition timestamps. Record enqueue time, completion, host arrival, connection parameters and queue depth. Compare concurrent sensor activity with radio disabled and enabled. Count coalesced or late motion separately from actual losses. Preserve down and lift transitions. Verify an all-up state after reconnect.
3. Estimate clock offset and drift with repeated exchanges and report uncertainty, or use a shared time base. Never subtract unrelated device and host clocks. Measure USB and BLE arrival of matching samples if useful. That differential includes USB transport cost. Host inter-arrival times alone do not measure latency.
4. Then validate real native Mac multitouch with the [Experiment 2 BLE implementation](../02-zmk-multitouch/HANDOFF.md). Its 15 ms connection interval was measured on the left with synthetic input. Measure the actual negotiated interval on the right. Verify gestures and keyboard overlap separately from transport. Use a deliberate arm/disarm control for real host input. Preserve original settings, SoftDevice and bootloader.

Keep the future keyboard shortcut for macOS/Windows keyboard mappings and trackpad output in scope for integration. Windows Precision Touchpad over BLE remains unproven. No Bluetooth test or report delivery is implied by this note.
