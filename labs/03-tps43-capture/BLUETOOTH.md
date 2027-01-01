# Proposed Experiment 4 · Real TPS43 over Bluetooth

> **Archived experiment.** This record describes the original bench setup. See the [experiment index](../../docs/experiments.md) for omitted files and recovery requirements. Use the [current firmware](../../README.md) for the keyboard.

## Starting point

The right nRF52840 is running capture v6. Its USB CDC viewer, sensor tests and recovery commands work. The left remains on the synthetic Experiment 2 build. Do not flash the left or spare. Use a separate workspace and retain this lab for a wired baseline. Close TPS43 Live before accessing the serial port. See [recovery and software bootloader entry](README.md#software-reset-and-recovery).

Use the current right-side settings for both USB and BLE measurements. The user chose finger split 8 and palm threshold 15. The active viewer also had touch set/clear multipliers 13/9, 390 kHz I²C, a 6 ms requested active cycle, light dynamic IIR filtering (09), 1024 × 1024 and the default display rotation of 180°. This profile was saved locally for subsequent viewer launches. The [fast measurements](FAST.md) used different thresholds and split 5. Re-measure with this profile. Preserve the identity check and explicit address, and keep the OS-neutral tracker separate from BLE encoding.

The last viewer session counted 488 invalid samples and zero observed sequence gaps at the time of saving. The existing counter combines intentional suppression (such as palm rejection) with faults. Record counts by cause before attributing invalid samples to the radio or treating them as lifts.

## Proposed test order

1. Use the same acquisition path for a fresh wired baseline and active BLE. Keep counters in RAM and avoid frame-by-frame text logs. Measure valid reads, sensor cycle, missed targets, cadence percentiles, transitions and invalid reasons for one, two and three fingers.
2. Start with a non-input BLE test characteristic and a Mac receiver. Carry monotonic sequence numbers and acquisition timestamps. Record enqueue time, completion, host arrival, connection parameters and queue depth. Compare concurrent sensor activity with radio disabled and enabled. Count coalesced or late motion separately from actual losses. Preserve down and lift transitions. Verify an all-up state after reconnect.
3. Estimate clock offset and drift with repeated exchanges and report uncertainty, or use a shared time base. Never subtract unrelated device and host clocks. Measure USB and BLE arrival of matching samples if useful. That differential includes USB transport cost. Host inter-arrival times alone do not measure latency.
4. Then validate real native Mac multitouch with the [Experiment 2 BLE implementation](../02-zmk-multitouch/HANDOFF.md). Its 15 ms connection interval was measured on the left with synthetic input. Measure the actual negotiated interval on the right. Verify gestures and keyboard overlap separately from transport. Use a deliberate arm/disarm control for real host input. Preserve original settings, SoftDevice and bootloader.

Keep the future keyboard shortcut for macOS/Windows keyboard mappings and trackpad output in scope for integration. Windows Precision Touchpad over BLE remains unproven. No Bluetooth test or report delivery is implied by this note.
