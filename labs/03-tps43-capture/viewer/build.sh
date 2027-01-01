#!/bin/bash
set -eu
cd "$(dirname "$0")/.."
dest="build/TPS43 Live.app/Contents"
mkdir -p "$dest/MacOS" .local/swift-cache
cat > "$dest/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<plist version="1.0"><dict>
<key>CFBundleName</key><string>TPS43 Live</string>
<key>CFBundleIdentifier</key><string>local.corne.tps43.live</string>
<key>CFBundleExecutable</key><string>TPS43Live</string>
<key>CFBundlePackageType</key><string>APPL</string>
<key>NSHighResolutionCapable</key><true/>
</dict></plist>
PLIST
swiftc -O -module-cache-path .local/swift-cache viewer/main.swift -o "$dest/MacOS/TPS43Live"
