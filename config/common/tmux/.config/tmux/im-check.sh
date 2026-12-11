#!/bin/bash
# Check input method and update tmux pane border color
# Red border = Japanese input active (warning)
# Normal border = English input (ABC)
# Needs im-select (brew install im-select); without it, prints nothing.

command -v im-select >/dev/null 2>&1 || exit 0

im=$(im-select 2>/dev/null)

if [[ "$im" != "com.apple.keylayout.ABC" ]]; then
  tmux set -g pane-active-border-style "fg=red bg=terminal" 2>/dev/null
  # Kept in Japanese on purpose: the hiragana "a" is the status-bar indicator
  # for Japanese input, the same glyph macOS shows for its Japanese IME.
  echo "#[fg=red]あ"
else
  tmux set -g pane-active-border-style "fg=colour75 bg=terminal" 2>/dev/null
fi
