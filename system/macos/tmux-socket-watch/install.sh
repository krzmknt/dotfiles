#!/bin/bash
# Install (or remove) the tmux socket watcher as a LaunchAgent.
# Usage: install.sh [uninstall]

set -euo pipefail

case "${1:-}" in
  "" | uninstall) ;;
  -h | --help)
    sed -n '2,3p' "$0" | sed 's/^# \{0,1\}//'
    exit 0
    ;;
  *)
    echo "Unknown argument: $1" >&2
    echo "Usage: $0 [uninstall]" >&2
    exit 2
    ;;
esac

for cmd in launchctl plutil; do
  if ! command -v "$cmd" >/dev/null 2>&1; then
    echo "Required command not found: $cmd (this installer is for macOS)" >&2
    exit 1
  fi
done

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LABEL=dotfiles.tmux-socket-watch
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
DOMAIN="gui/$(id -u)"

if [[ $EUID -eq 0 ]]; then
  echo "Run as your own user, not with sudo (this installs a per-user LaunchAgent)." >&2
  exit 1
fi

if launchctl print "$DOMAIN/$LABEL" >/dev/null 2>&1; then
  launchctl bootout "$DOMAIN/$LABEL"
  sleep 1
fi

if [[ "${1:-}" == "uninstall" ]]; then
  rm -f "$PLIST"
  echo "Removed $LABEL."
  exit 0
fi

mkdir -p "$HOME/Library/LaunchAgents" "$HOME/Library/Logs/tmux-socket-watch"
sed -e "s|__SCRIPT__|$DIR/tmux-socket-watch.sh|" -e "s|__HOME__|$HOME|" \
  "$DIR/$LABEL.plist" >"$PLIST"
plutil -lint "$PLIST" >/dev/null
launchctl bootstrap "$DOMAIN" "$PLIST"
echo "Installed $LABEL (logs: ~/Library/Logs/tmux-socket-watch)."
