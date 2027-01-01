# TPS43 configuration and code flow

> **Archived experiment.** This record describes the original bench setup. See the [experiment index](../../docs/experiments.md) for omitted files and recovery requirements. Use the [current firmware](../../README.md) for the keyboard.

The right controller is still on the hardware-tested 4B4. The 4B5 candidate has been built and exercised offline. It uses the same non-input service and T4B4 sample format. The viewer accepts both builds. An open viewer keeps its loaded page and reader until it quits.

## Where each setting belongs

| Change | Source | When it takes effect |
|---|---|---|
| Default touch response and idle schedule | [tps43.conf](firmware/tps43.conf) | Compiled into 4B5. The reader loads this fragment as its Defaults preset. |
| Sensor address, bus, pull-ups and USB hardware | [lab.keymap](firmware/lab.keymap) and [binding](firmware/dts/bindings/sensor/azoteq,iqs572-lab.yaml) | Build time. The right-target verifier checks the TWIM instance, address and wiring. |
| Retry delay, polling floors, motion budget, recovery time and queue pressure | [Kconfig](firmware/Kconfig) | Build time. Override policy defaults in [prj.conf](firmware/prj.conf). |
| A live experiment | Tune and Idle in the viewer | Start or Apply. Changes are bounded and checked against sensor RAM. |
| A favorite experiment | Save current | The next viewer launch loads the local preference first. No board flash writes. |
| Host delay detection, time windows and aggregate limits | [monitor.py](monitor.py) | Reader startup. The controller has its own queue checks even without a host pressure hint. |

This follows the [ZMK configuration model](https://zmk.dev/docs/config). The build loads [this Zephyr module](firmware/zephyr/module.yml) through ZMK_EXTRA_MODULES. The reusable profile consists of explicit CONFIG_TPS43_ assignments with integer or y/n values. Keep this fragment limited to its named profile fields. Zephyr resolves the full build configuration. The reader only reads that one fragment. The linked test checks that the resulting firmware profile and reader values agree.

## Responsiveness

- **Touch set 13 and release 9** are separate IQS threshold multipliers. Release must stay below touch. Increasing touch can make first contact harder to trigger. Reducing release lets an established contact persist at lower signal. The editor limits the release menu when touch changes. The firmware chooses register write order so a threshold change cannot temporarily invert the pair.
- **Palm 15, split 8 and filter 9** control area rejection, separation and position filtering. The gesture-free tracker preserves a suppressed frame as invalid. It never invents a lift from that frame. A tap, physical click or force threshold would belong in the corresponding input feature when implemented. This lab has no click detection, HID or host input.
- **390 kHz and 6 ms** specify the TWIM rate during capture and the active scan goal. Follow mode accounts for the actual transaction duration. See [cadence.h](firmware/src/cadence.h). The requested 6 ms is not a promise of 167 unique scans per second.
- **Idle 50 ms for 60 seconds, LP1 150 ms for 240 seconds, LP2 250 ms until wake** give a nominal five minutes from entering Idle to LP2 if uninterrupted. The profile uses seconds. Only [profile.c](firmware/src/profile.c) and [settings.py](settings.py) convert the LP1 duration to 20-second units at the device boundary.

## Flow and ownership

1. [main.c](firmware/src/main.c) handles CDC framing, status, stop, watchdog and recovery. It queues only validated requests. The sensor worker owns the request for the entire session.
2. [acquisition.c](firmware/src/acquisition.c) configures the pad, starts BLE only for wireless modes, schedules reads and raises a ZMK event. The worker restores the bus rate and closes the link on exit. [bus.c](firmware/src/bus.c) owns TWIM. [iqs.c](firmware/src/iqs.c) owns guarded register access and readback. [track.c](firmware/src/track.c) remains independent of the OS and transports.
3. [wire.c](firmware/src/wire.c) fills one sample with explicit transitions and cumulative counters. USB copies it into the CDC FIFO. BLE uses a private queued copy. [backlog.h](firmware/src/backlog.h) holds the ring and transition rules. [adaptive.h](firmware/src/adaptive.h) decides fallback and recovery. [radio.c](firmware/src/radio.c) manages the Zephyr link and sender. Radio operations happen outside the queue mutex.
4. [capture.py](capture.py) provides identity checks and recovery independently of the tuning configuration. [stream.py](stream.py) performs the version-specific handshake. [live.py](live.py) owns reader sessions and the WebKit bridge. [monitor.py](monitor.py) accounts for delivery and sensor cadence separately.
5. The current viewer stores named JSON fields in the ignored local preference file on the next explicit save. It accepts the older seven- and thirteen-number arrays without rewriting them at startup. Saved values override build defaults in the viewer. Tune → Defaults and Idle → Defaults reset their respective fields. Apply and Save current to keep them.

The 4B5 preset command carries only a run ID, mode, delivery policy and token. The MCU supplies the compiled profile. Live changes use the full start request. 4B4 always receives the full request. Both paths check the returned touch, cadence and idle values. 4B5 also reports the bus selector. Rebuild and reinstall after changing build defaults before using the new preset against a different 4B5 image. Sampling remains explicitly started over USB.

## Checks and recovery

Run `./test.sh` offline. See default build results and alternate profile experiment. The latter is a separate clean build with a different numeric profile, including touch 17, release 11 and palm 21. The linked tests exercise the actual parser and settings writer against mocked peripherals. These checks do not establish physical touch behavior or RF performance.

Every image including a reduced probe must preserve USB CDC restart and direct UF2 entry independently of sensor, BLE, viewer, keymap and host input. The confirmed right nice!nano UF2 0.6.0 uses GPREGRET index 0 with 00 and 57 respectively. Keep these fixed along with the board identity, packet layout and register map. Recheck both linked paths and image bounds before installation. At the next authorized hardware update, follow [the recovery checklist](README.md#build-and-recovery) and record both physical results. Leave the left and spare alone.
