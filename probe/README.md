# Optional Mac diagnostics

These tools are separate from the firmware. Build from the repository root
after setup. Only the offline analysis tests run as part of ./test.sh.

```sh
source env.sh
./probe/build.sh
mkdir -p build/mac2
clang -O2 -Wall -Werror -F/System/Library/PrivateFrameworks -framework CoreFoundation -framework IOKit -framework MultitouchSupport probe/contacts.c -o build/mac2/contacts
```

Use live tools only for coordinated, authorized trials of the mac2 right.
Select 6BR. Keep both halves on USB with the sensor clear and both links
encrypted. First use `python control.py disarm`, then `python control.py ble`.
Verify `armed=0` and `ble=1`. For USB use `python control.py usb` instead,
check `usb=1 feature=1`, and add `--usb` to recognition and trial commands.
The observer labels the selected transport TPS43 and the alternate other-route.
Check the header for `other_observed=1` before drawing conclusions about
inactive-route silence. The diagnostic inhibit survives route changes
until arm or restart. Avoid Lower+Ctrl on tagged hardware. Use only test
keys. AppKit records local events without device attribution. Save any
existing build/events.log before reopening the app. Keep all logs private.

- `python -m probe.recognition` checks the native driver and four BLE
  interfaces at one location. The contact observer uses a private Mac ABI.
  Disconnect other external trackpads. Restart the observer after reconnect.
- `python -m probe.keys_trial --view` shows the focused key map without
  switching routes or arming. Lower and Raise alone produce no HID report.
  Use `--both` for cross-half chords or `--routes` for USB and BLE typing.
- `python -m probe.trial --seated` arms for simultaneous scrolling and
  typing. Analyze with `python probe/seated.py <directory>`.
  For `--split`, first open the app with
  `open "build/TPS43 Probe.app" --args --spaces`. Exclude setup changes.
  Run `python probe/gestures.py <directory>` and check delayed Space
  events separately. CDC windows sample contact counts and can miss brief
  changes between polls.
- `python -m probe.motion --condition idle` arms for two rounds of motion.
  Use `busy` for left typing or `host` only if the split is already absent.
  Never clear a bond for a comparison. Use `python probe/windows.py <directory>`
  and `python probe/overlap.py <directory>`. Arrival groups and AppKit
  timing cannot establish radio delivery or one-way latency.

Use ⌘Tab to stop and verify disarm after any interruption. The original
timing histograms, link histories, held-contact, forced left restart,
battery and single-purpose zoom trials remain at tag `corne-6b-verified`.
Those scripts depend on historical hardware or telemetry. Do not run them
against mac1 firmware.
