#!/usr/bin/env bash
set -euo pipefail

LABEL="com.myloginid.market-hours"
PLIST="${HOME}/Library/LaunchAgents/${LABEL}.plist"
GUI_DOMAIN="gui/$(id -u)"

launchctl bootout "${GUI_DOMAIN}/${LABEL}" 2>/dev/null || true
rm -f "${PLIST}"

echo "Login autostart disabled for Market Hours."