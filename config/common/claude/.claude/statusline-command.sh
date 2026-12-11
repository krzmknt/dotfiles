#!/bin/bash
# Claude Code statusLine command
# Reads stdin JSON provided by Claude Code (rate_limits, context_window, cost, ...)
# and renders: model | project/path | git | ctx | 5h | 7d | $ | aws | time

input=$(cat)

# DEBUG: capture latest input for inspection (uncomment to inspect)
# printf '%s' "$input" > /tmp/claude-statusline-input.json 2>/dev/null

cwd=$(printf '%s' "$input" | jq -r '.workspace.current_dir // .cwd // ""')
model=$(printf '%s' "$input" | jq -r '.model.display_name // .model.id // ""' | sed -E 's/ *\([^)]*\)$//')

# 256-color codes
C_YELLOW='\033[38;5;178m'   # short path
C_CYAN='\033[38;5;81m'      # model
C_GREEN='\033[38;5;114m'    # safe
C_ORANGE='\033[38;5;215m'   # warning
C_MAGENTA='\033[38;5;176m'  # project name
C_GRAY='\033[38;5;244m'     # separators / dim
C_BLUE='\033[38;5;110m'     # aws / time
C_RED='\033[38;5;174m'      # near limit
RESET='\033[0m'
SEP="${C_GRAY}·${RESET}"

# --- helpers ---

# Format integer token count: 12345 -> 12.3k, 1234567 -> 1.23M
fmt_tokens() {
  n=$1
  if [ -z "$n" ] || [ "$n" -eq 0 ] 2>/dev/null; then
    printf '0'
    return
  fi
  if [ "$n" -ge 1000000 ] 2>/dev/null; then
    awk -v v="$n" 'BEGIN { printf "%.2fM", v/1000000 }'
  elif [ "$n" -ge 1000 ] 2>/dev/null; then
    awk -v v="$n" 'BEGIN { printf "%.1fk", v/1000 }'
  else
    printf '%s' "$n"
  fi
}

# Pick a color for a percentage: <50 gray, <80 orange, else red
pct_color() {
  p=$1
  if [ "$p" -ge 80 ] 2>/dev/null; then
    printf '%s' "$C_RED"
  elif [ "$p" -ge 50 ] 2>/dev/null; then
    printf '%s' "$C_ORANGE"
  else
    printf '%s' "$C_GRAY"
  fi
}

# Render percentage as colored text (e.g. "42%") with green->red gradient
pct_text() {
  awk -v pct="$1" '
    BEGIN {
      if (pct < 0) pct = 0
      if (pct > 100) pct = 100

      if (pct < 50) {
        r = int(pct * 5.1)
        if (r > 255) r = 255
        color = sprintf("\033[38;2;%d;200;80m", r)
      } else {
        g = int(200 - (pct - 50) * 4)
        if (g < 0) g = 0
        color = sprintf("\033[38;2;255;%d;60m", g)
      }

      p = int(pct + 0.5)
      printf "%s%d%%\033[0m", color, p
    }
  '
}

# Format a duration (in seconds) until a unix timestamp as compact "Hh Mm" / "Mm" / "now"
fmt_until() {
  ts=$1
  now=$(date +%s)
  if [ -z "$ts" ] || [ "$ts" -le "$now" ] 2>/dev/null; then
    printf 'now'
    return
  fi
  diff=$(( ts - now ))
  h=$(( diff / 3600 ))
  m=$(( (diff % 3600) / 60 ))
  d=$(( h / 24 ))
  if [ "$d" -ge 1 ]; then
    rh=$(( h % 24 ))
    if [ "$rh" -gt 0 ]; then
      printf '%dd%dh' "$d" "$rh"
    else
      printf '%dd' "$d"
    fi
  elif [ "$h" -gt 0 ]; then
    printf '%dh%dm' "$h" "$m"
  else
    printf '%dm' "$m"
  fi
}

# --- Project name + short path (git-root-relative, 3-char truncation) ---
git_root=$(git -C "$cwd" rev-parse --show-toplevel 2>/dev/null)
if [ -n "$git_root" ]; then
  project=$(basename "$git_root")
  rel="${cwd#"$git_root"}"
  rel="${rel#/}"
else
  project=$(basename "$cwd")
  rel=""
fi

if [ -z "$rel" ]; then
  short_path=""
else
  result=""
  OLD_IFS="$IFS"
  IFS="/"
  for part in $rel; do
    [ -z "$part" ] && continue
    trunc=$(printf '%s' "$part" | cut -c1-3)
    if [ -z "$result" ]; then
      result="$trunc"
    else
      result="$result/$trunc"
    fi
  done
  IFS="$OLD_IFS"
  case "$rel" in
    /*) short_path="/$result" ;;
    *)  short_path="$result" ;;
  esac
fi

# --- Git branch + changed file count ---
git_part=""
if [ -n "$git_root" ]; then
  branch=$(git -C "$cwd" symbolic-ref --quiet --short HEAD 2>/dev/null)
  if [ -z "$branch" ]; then
    branch=$(git -C "$cwd" rev-parse --short HEAD 2>/dev/null)
    [ -n "$branch" ] && branch="@$branch"
  fi
  if [ -n "$branch" ]; then
    changed=$(git -C "$cwd" status --porcelain 2>/dev/null | wc -l | tr -d ' ')
    if [ "$changed" -gt 0 ] 2>/dev/null; then
      git_part=$(printf "${C_ORANGE} %s ±%s${RESET}" "$branch" "$changed")
    else
      git_part=$(printf "${C_GREEN} %s${RESET}" "$branch")
    fi
  fi
fi

# --- Context usage (from .context_window) ---
ctx_part=""
ctx_pct=$(printf '%s' "$input" | jq -r '.context_window.used_percentage // empty')
ctx_window=$(printf '%s' "$input" | jq -r '.context_window.context_window_size // empty')
ctx_used_tokens=$(printf '%s' "$input" | jq -r '
  (.context_window.current_usage // {}) as $u |
  (($u.input_tokens // 0)
   + ($u.cache_creation_input_tokens // 0)
   + ($u.cache_read_input_tokens // 0))
')
if [ -n "$ctx_pct" ] && [ "$ctx_pct" != "null" ]; then
  bar=$(pct_text "$ctx_pct")
  if [ -n "$ctx_used_tokens" ] && [ "$ctx_used_tokens" -gt 0 ] 2>/dev/null; then
    used_str=$(fmt_tokens "$ctx_used_tokens")
    if [ -n "$ctx_window" ] && [ "$ctx_window" -gt 0 ] 2>/dev/null; then
      win_str=$(fmt_tokens "$ctx_window")
      ctx_part=$(printf "ctx %s ${C_GRAY}(%s/%s)${RESET}" "$bar" "$used_str" "$win_str")
    else
      ctx_part=$(printf "ctx %s ${C_GRAY}(%s)${RESET}" "$bar" "$used_str")
    fi
  else
    ctx_part=$(printf "ctx %s" "$bar")
  fi
fi

# --- Rate limits (Pro/Max plan): 5-hour block + 7-day week ---
five_pct=$(printf '%s' "$input" | jq -r '.rate_limits.five_hour.used_percentage // empty')
five_reset=$(printf '%s' "$input" | jq -r '.rate_limits.five_hour.resets_at // empty')
seven_pct=$(printf '%s' "$input" | jq -r '.rate_limits.seven_day.used_percentage // empty')
seven_reset=$(printf '%s' "$input" | jq -r '.rate_limits.seven_day.resets_at // empty')

five_part=""
if [ -n "$five_pct" ] && [ "$five_pct" != "null" ]; then
  bar=$(pct_text "$five_pct")
  if [ -n "$five_reset" ] && [ "$five_reset" != "null" ]; then
    left=$(fmt_until "$five_reset")
    five_part=$(printf "5h %s ${C_GRAY}(in %s)${RESET}" "$bar" "$left")
  else
    five_part=$(printf "5h %s" "$bar")
  fi
fi

seven_part=""
if [ -n "$seven_pct" ] && [ "$seven_pct" != "null" ]; then
  bar=$(pct_text "$seven_pct")
  if [ -n "$seven_reset" ] && [ "$seven_reset" != "null" ]; then
    left=$(fmt_until "$seven_reset")
    seven_part=$(printf "7d %s ${C_GRAY}(in %s)${RESET}" "$bar" "$left")
  else
    seven_part=$(printf "7d %s" "$bar")
  fi
fi

# --- AWS profile ---
aws_part=""
aws_profile="${AWS_PROFILE:-${AWS_DEFAULT_PROFILE:-}}"
if [ -n "$aws_profile" ]; then
  aws_part=$(printf "${C_BLUE}aws:%s${RESET}" "$aws_profile")
fi

# --- Time ---
time_part=$(printf "${C_BLUE}%s${RESET}" "$(date +%H:%M)")

# --- Model + project header ---
model_part=""
[ -n "$model" ] && model_part=$(printf "${C_CYAN}%s${RESET}" "$model")
project_part=$(printf "${C_MAGENTA}%s${RESET}" "$project")
path_part=""
[ -n "$short_path" ] && path_part=$(printf "${C_YELLOW}%s${RESET}" "$short_path")

# --- Compose ---
out=""
append() {
  [ -z "$1" ] && return
  if [ -z "$out" ]; then
    out="$1"
  else
    out="$out ${SEP} $1"
  fi
}

append "$model_part"
append "$ctx_part"
append "$five_part"
append "$seven_part"
append "$aws_part"

printf '%b' "$out"
