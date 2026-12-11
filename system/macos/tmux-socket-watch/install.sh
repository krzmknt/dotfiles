#!/bin/bash
# Install (or remove) the tmux socket watcher as a LaunchAgent.
# Usage: install.sh [uninstall]

set -euo pipefail

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LABEL=dotfiles.tmux-socket-watch
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
DOMAIN="gui/$(id -u)"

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
