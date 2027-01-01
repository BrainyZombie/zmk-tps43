#!/bin/bash
set -eu
cd "$(dirname "$0")/.."
dest="build/TPS43 BLE Live.app/Contents"
if [[ "${1:-}" == --check ]]; then dest="build/TPS43 Fixture.app/Contents"; fi
mkdir -p "$dest/MacOS" .local/swift-cache
cat > "$dest/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<plist version="1.0"><dict>
<key>CFBundleName</key><string>TPS43 BLE Live</string>
<key>CFBundleIdentifier</key><string>local.corne.tps43.ble</string>
<key>CFBundleExecutable</key><string>TPS43Live</string>
<key>CFBundlePackageType</key><string>APPL</string>
<key>NSHighResolutionCapable</key><true/>
<key>NSBluetoothAlwaysUsageDescription</key><string>Receive TPS43 diagnostic notifications in BLE and comparison modes.</string>
</dict></plist>
PLIST
if [[ "${1:-}" == --check ]]; then
  /usr/libexec/PlistBuddy -c "Set :CFBundleIdentifier local.corne.tps43.fixture" "$dest/Info.plist"
fi
swiftc -O -module-cache-path .local/swift-cache viewer/main.swift viewer/Bluetooth.swift -o "$dest/MacOS/TPS43Live"
