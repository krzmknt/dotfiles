#!/bin/bash
# Allow inbound SSH only from this Mac and the Tailscale network, using a pf
# anchor that a LaunchDaemon reloads at boot.
# Usage: sudo install.sh [uninstall]

set -euo pipefail

case "${1:-}" in
  "" | uninstall) ;;
  -h | --help)
    sed -n '2,4p' "$0" | sed 's/^# \{0,1\}//'
    exit 0
    ;;
  *)
    echo "Unknown argument: $1" >&2
    echo "Usage: sudo $0 [uninstall]" >&2
    exit 2
    ;;
esac

for cmd in pfctl launchctl plutil; do
  if ! command -v "$cmd" >/dev/null 2>&1; then
    echo "Required command not found: $cmd (this installer is for macOS)" >&2
    exit 1
  fi
done

if [[ $EUID -ne 0 ]]; then
  echo "Run with sudo: sudo $0 ${1:-}" >&2
  exit 1
fi

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LABEL=dotfiles.ssh-tailscale-only
ANCHOR=com.apple/250.$LABEL
RULES=/etc/pf.anchors/$LABEL
PLIST=/Library/LaunchDaemons/$LABEL.plist

if launchctl print "system/$LABEL" >/dev/null 2>&1; then
  launchctl bootout "system/$LABEL"
  sleep 1
fi

if [[ "${1:-}" == "uninstall" ]]; then
  pfctl -q -a "$ANCHOR" -F all 2>/dev/null || true
  rm -f "$PLIST" "$RULES"
  echo "Removed $LABEL. SSH is accepted from any network again."
  exit 0
fi

pfctl -n -f "$DIR/ssh-tailscale-only.pf.conf" # syntax check
install -m 644 -o root -g wheel "$DIR/ssh-tailscale-only.pf.conf" "$RULES"
install -m 644 -o root -g wheel "$DIR/$LABEL.plist" "$PLIST"
plutil -lint "$PLIST" >/dev/null
launchctl bootstrap system "$PLIST"
sleep 2

echo "== rules in $ANCHOR"
pfctl -a "$ANCHOR" -s rules
echo "== pf status"
pfctl -s info | head -1
