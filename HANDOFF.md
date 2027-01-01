# Experiment 5 · 5A1 awaits installation

## Current hardware · 1 January 2027

The right controller matched the existing local hardware pin, CDC classes and
TPS43/4B4 reply after closing TPS43 BLE Live. The 4B4 software bootloader
command acknowledged UF2 and the sole nice_nano bootloader appeared on the
same USB port. macOS loginwindow repeatedly requested eject while the session
was locked. The mount check stopped the installer before the copy. The user
is away. **No UF2 was copied. 4B4 remains in application flash.** The last
check found the same bootloader session, unmounted. No automatic retry,
pairing, input, erase, private export access, left or spare operations.
No independent flash readback. No previous project sources were edited.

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
  **5A1 hardware restart pending. 5A1 hardware UF2 pending.**
  Simulated I²C and BLE tests include stale cancellation, recovery,
  malformed identity, transient failures, MTU, partial lifts, held-contact
  gating, endpoint loss, end sequence and overflow. Host sanitizer tests
  passed. The AppKit probe compiled. No 5A1 radio or Mac gesture result yet.

## Resume with the user present

1. Keep independent USB CDC restart and UF2 in every future experiment and
   temporary probe. ZMK initializes USB once. Recovery must work without BLE,
   sensor, keymap, viewer or input. Use software routinely. The right switch
   is unreliable. Never use another board. Confirm the Mac is unlocked and
   the right is still attached. Run `source env.sh` then `./test.sh`.
2. If the same uninterrupted bootloader session is mounted, use
   `python install.py --resume`. The ignored session marker is local only.
   If 4B4 has already restarted, use `python install.py --from-4b4`.
   A changed bootloader session with no matching CDC identity must be
   re-identified before any copy. Always verify the sole matching port,
   mount and INFO_UF2.TXT for nRF52840-nicenano, UF2 0.6.0 and S140 6.1.1.
3. Verify 5A1 disarmed with valid scans. Test `python control.py restart`
   and confirm the same pinned identity, reset uptime and disarmed status.
   Then `python install.py` exercises 5A1 direct UF2 entry and reinstalls
   the verified app. Record both results including re-enumeration before
   pairing. Keep the hardware controls accessible without the probe.
4. Coordinate `python control.py pair` and Bluetooth Settings with the user.
   Connect only **Corne TPS43 E5**. Inspect status and run recognition.py.
   Check actual native driver, Trackpad settings, tap to click, rotation,
   Spaces finger count, security, subscription, MTU and interval. Link
   interval units are 1.25 ms. Experiment 4's 15 ms and MTU 247 were
   diagnostic measurements. Experiment 2 used synthetic input on the left.
5. Use `open "build/TPS43 Probe.app"` and a safe focused window. Coordinate
   explicit arm and disarm with the user. With the pad clear, confirm sync=1.
   Test one-finger direction and response, tap, precise two-finger scroll in
   both directions, pinch, spread and rotation. For Spaces relaunch with
   `--args --spaces` and two adjacent test Spaces. Check a partial reveal
   and reversal without switching, then full three-finger switches both ways.
   Correlate the probe's own events with status counters. Separate initial
   window setup and other input. Keep local logs under ignored build.
6. Test partial lifts, merges, palm suppression and no accidental click on
   cancellation. Test sensor recovery, idle through both transitions, wake,
   intentional disarm, link loss during contact, held-finger gating, clean
   retouch and bond reconnect. Check battery power availability with the
   user before unplugging. Arming is volatile and survives USB removal only
   if power continues. End disarmed. Physical matrix, split, Windows,
   keyboard OS shortcut, USB touch and power characterization remain future
   work. No diagnostic BLE service or daily translation app is required.
