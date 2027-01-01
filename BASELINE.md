# Clean upstream build

On 2027-01-01, git ls-remote https://github.com/zmkfirmware/zmk.git refs/heads/main
and a fresh main clone both returned 603bc3c75759ae59ead26d7e772f91157833a2e8.
West resolved ZMK's app/west.yml branch v4.1.0+zmk-fixes to
10ba6d0cb38bc3d258775d27982f707599320085. sources.lock lists the fetched
subset from that manifest and its imported Zephyr manifest. No lab checkout
supplies build inputs. Python 3.12 dependencies are in requirements.txt.
SDK 0.17.4 failed against Zephyr's Picolibc locks. Zephyr's SDK_VERSION
selects 0.17.0. The SDK archive hashes come from that release's sha256.sum.

On Apple Silicon with Xcode command line tools, uv, CMake and Ninja, run
`./setup.sh`, then `./baseline.sh`. Both stock Corne shields use
nice_nano@2.0.0/nrf52840/zmk and resolve the upstream corne.keymap.
The example config has no baseline assignments. These compile-only comparisons
lack experimental recovery and must never be installed. The script discards
their normal output images. The left is upstream's central, the right a
peripheral with host USB disabled. No physical board is needed.

Both reference links passed before integration. Right used 190572 bytes of
flash and 36272 bytes of RAM. Left used 230460 and 52120 bytes respectively.
