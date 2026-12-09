#!/usr/bin/env bash
# Start Market Hours at user login (reboot / restart) via LaunchAgents.
set -euo pipefail

LABEL="com.myloginid.market-hours"
APP="${HOME}/Applications/Market Hours.app"
BINARY="${APP}/Contents/MacOS/Market Hours"
PLIST="${HOME}/Library/LaunchAgents/${LABEL}.plist"
GUI_DOMAIN="gui/$(id -u)"

if [[ ! -x "${BINARY}" ]]; then
  echo "Install Market Hours first: ${APP}" >&2
  echo "Run: ./scripts/install-app.sh" >&2
  exit 1
fi

mkdir -p "${HOME}/Library/LaunchAgents"

# Quote path for XML (minimal escape).
escape_xml() {
  local s=$1
  s=${s//&/&amp;}
  s=${s//</&lt;}
  s=${s//>/&gt;}
  s=${s//\"/&quot;}
  printf '%s' "$s"
}
BIN_XML=$(escape_xml "${BINARY}")

cat >"${PLIST}" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key>
  <string>${LABEL}</string>
  <key>ProgramArguments</key>
  <array>
    <string>${BIN_XML}</string>
  </array>
  <key>RunAtLoad</key>
  <true/>
  <key>KeepAlive</key>
  <false/>
  <key>LimitLoadToSessionType</key>
  <string>Aqua</string>
</dict>
</plist>
EOF

launchctl bootout "${GUI_DOMAIN}/${LABEL}" 2>/dev/null || true
launchctl bootstrap "${GUI_DOMAIN}" "${PLIST}"

echo "Login autostart enabled: ${PLIST}"
echo "Market Hours will launch when you log in (${BINARY})."