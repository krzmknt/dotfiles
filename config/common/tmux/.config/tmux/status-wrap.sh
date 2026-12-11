#!/bin/bash
# Lay out the multi-line tmux status for a session. Decides what each status
# line shows (@line-N, see .tmux.conf), wraps the window list onto the window
# lines (@wrap-first-N / @wrap-last-N), pads each window line so its band
# reaches the right edge (@wrap-pad-N), and sets the number of status lines.
#
# Usage: status-wrap.sh [session-id | --all]

export LC_ALL=en_US.UTF-8

command -v tmux >/dev/null 2>&1 || { echo "status-wrap.sh: tmux not found" >&2; exit 1; }

case "${1:-}" in
  -h | --help)
    sed -n '2,7p' "$0" | sed 's/^# \{0,1\}//'
    exit 0
    ;;
esac

if [[ "${1:-}" == "--all" ]]; then
  for id in $(tmux list-sessions -F '#{session_id}' 2>/dev/null); do
    "$0" "$id"
  done
  exit 0
fi

session=${1:-$(tmux display-message -p '#{session_id}' 2>/dev/null)}
[ -n "$session" ] || exit 0

MAX_LINES=5    # tmux allows 5 status lines
ITEM_CHROME=3  # Two padding spaces and one separator (sessions and windows)
ROW_PAD=1      # Leading space on each window line
GAP=2          # Minimum space between the sessions and the git status

width=$(tmux list-clients -t "$session" -F '#{client_width}' 2>/dev/null | sort -n | head -1)
[ -n "$width" ] || exit 0

# Respect a status bar that was turned off by hand
[ "$(tmux show-options -qv -t "$session" status)" = "off" ] && exit 0
[ "$(tmux show-options -gqv status)" = "off" ] &&
  [ -z "$(tmux show-options -qv -t "$session" status)" ] && exit 0

# Width of the session list and of the git status for the current pane
sessions_width=$(tmux list-sessions -F '#{w:session_name}' |
  awk -v chrome="$ITEM_CHROME" '{ s += $1 + chrome } END { print s + 0 }')
pane_path=$(tmux display-message -p -t "$session" '#{pane_current_path}')
git_text=$(~/.config/tmux/git-status.sh "$pane_path" 2>/dev/null | sed 's/#\[[^]]*\]//g')
git_width=0
# Count characters, not bytes (the icons are multi-byte); +1 for the trailing space
[ -n "$git_text" ] && git_width=$(($(printf '%s' "$git_text" | wc -m) + 1))

# Put the git status on its own line above the sessions when they do not fit
# side by side
if ((git_width > 0 && sessions_width + GAP + git_width > width)); then
  line_kinds=(git sessions)
else
  line_kinds=(both)
fi
first_window_line=${#line_kinds[@]}

layout=$(
  tmux list-windows -t "$session" -F '#{window_index} #{w:window_name}' |
    awk -v width="$((width - ROW_PAD))" -v chrome="$ITEM_CHROME" \
      -v max="$((MAX_LINES - first_window_line))" '
      BEGIN { row = 1; used = 0 }
      {
        item = $2 + chrome
        if (used > 0 && used + item - 1 > width && row < max) {
          row++; used = 0
        }
        if (!(row in first)) first[row] = $1
        last[row] = $1
        used += item
        width_of[row] = used
      }
      END { for (r = 1; r <= row; r++) print r, first[r], (r == row ? 999999 : last[r]), width - width_of[r] }
    '
)
[ -n "$layout" ] || exit 0

args=()
for ((n = 0; n < MAX_LINES; n++)); do
  args+=(set-option -t "$session" "@line-$n" "${line_kinds[n]:-windows}" \;)
done

lines=$first_window_line
while read -r row first last pad; do
  line=$((first_window_line + row - 1))
  ((pad > 0)) || pad=0
  args+=(set-option -t "$session" "@wrap-first-$line" "$first" \;)
  args+=(set-option -t "$session" "@wrap-last-$line" "$last" \;)
  args+=(set-option -t "$session" "@wrap-pad-$line" "$(printf '%*s' "$pad" '')" \;)
  lines=$((line + 1))
done <<<"$layout"

tmux "${args[@]}" set-option -t "$session" status "$lines"
