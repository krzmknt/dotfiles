#!/bin/bash
# Watch the tmux socket directory in /tmp and record what was running when
# it (or the default socket) disappears. Runs as a LaunchAgent.
#
# Logs: ~/Library/Logs/tmux-socket-watch/events.log (one line per incident)
#       ~/Library/Logs/tmux-socket-watch/<time>.log (snapshot per incident)

WATCH_DIR=${TMUX_WATCH_DIR:-/private/tmp/tmux-$(id -u)}
LOG_DIR=${TMUX_WATCH_LOG_DIR:-$HOME/Library/Logs/tmux-socket-watch}
INTERVAL=${TMUX_WATCH_INTERVAL:-1}
CANARY="$WATCH_DIR/.watch-canary"

mkdir -p "$LOG_DIR"

# Keep the directory (and a canary file in it) present, so a later deletion
# is still noticed after tmux has moved its socket elsewhere. tmux refuses a
# socket directory that others can read, hence mode 700.
ensure_canary() {
  mkdir -p "$WATCH_DIR" && chmod 700 "$WATCH_DIR" && : >"$CANARY"
}

# Processes started within the last 2 minutes (etime is [[dd-]hh:]mm:ss)
recent_processes() {
  ps -axww -o pid=,ppid=,user=,etime=,command= | awk '{
    n = split($4, t, /[-:]/); s = 0; off = 0
    if ($4 ~ /-/) { s = t[1] * 86400; off = 1 }
    if (n - off == 3) s += t[1+off] * 3600 + t[2+off] * 60 + t[3+off]
    else              s += t[1+off] * 60 + t[2+off]
    if (s <= 120) print
  }'
}

record() {
  local what=$1 now file
  now=$(date '+%Y-%m-%d %H:%M:%S')
  file="$LOG_DIR/$(date '+%Y%m%d-%H%M%S').log"
  {
    echo "time:    $now"
    echo "missing: $what"
    echo
    echo "== logged-in users"
    who
    echo
    echo "== recent logins"
    last -8
    echo
    echo "== processes started in the last 2 minutes (pid ppid user elapsed command)"
    recent_processes
    echo
    echo "== all processes"
    ps -axww -o pid,ppid,user,lstart,etime,command
  } >"$file" 2>&1
  echo "$now missing $what -> $file" >>"$LOG_DIR/events.log"
}

ensure_canary
had_socket=0
[[ -S "$WATCH_DIR/default" ]] && had_socket=1
last_touch=$SECONDS

while sleep "$INTERVAL"; do
  # macOS deletes files in /tmp untouched for 3 days; keep the canary fresh
  if ((SECONDS - last_touch >= 3600)); then
    [[ -e "$CANARY" ]] && touch "$CANARY"
    last_touch=$SECONDS
  fi

  if [[ ! -d "$WATCH_DIR" ]]; then
    record "$WATCH_DIR (directory)"
    ensure_canary
    had_socket=0
  elif [[ ! -e "$CANARY" ]]; then
    record "$CANARY"
    ensure_canary
  elif [[ -S "$WATCH_DIR/default" ]]; then
    had_socket=1
  elif [[ $had_socket -eq 1 ]]; then
    record "$WATCH_DIR/default (socket)"
    had_socket=0
  fi
done
