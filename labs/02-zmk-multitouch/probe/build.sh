#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
app="build/ZMK Probe.app/Contents"
mkdir -p "$app/MacOS"
cat > "$app/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<plist version="1.0"><dict>
<key>CFBundleExecutable</key><string>ZMKProbe</string>
<key>CFBundleIdentifier</key><string>local.corne.zmkprobe</string>
<key>CFBundleName</key><string>ZMK Probe</string>
<key>CFBundlePackageType</key><string>APPL</string>
<key>NSHighResolutionCapable</key><true/>
</dict></plist>
PLIST
clang -fobjc-arc -O2 -framework Cocoa probe/main.m -o "$app/MacOS/ZMKProbe"
