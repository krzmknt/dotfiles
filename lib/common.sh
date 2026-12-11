#!/bin/bash
# Shared helpers for install and install.d/*.sh.
# Must stay compatible with macOS /bin/bash 3.2: no associative arrays,
# no mapfile, no case-changing expansions.

# shellcheck disable=SC2034 # variables are used by the scripts sourcing this

if [[ -n "${DOTFILES_COMMON_LOADED:-}" ]]; then
  return 0
fi
DOTFILES_COMMON_LOADED=1

DOTFILES_DIR="${DOTFILES_DIR:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"
DOTFILES_STATE_DIR="${DOTFILES_STATE_DIR:-$HOME/.local/state/dotfiles}"
DRY_RUN="${DRY_RUN:-0}"
ASSUME_YES="${ASSUME_YES:-0}"

# ---------------------------------------------------------------- logging

if [[ -t 2 && -z "${NO_COLOR:-}" ]]; then
  _C_RED=$'\033[31m' _C_YELLOW=$'\033[33m' _C_GREEN=$'\033[32m'
  _C_BLUE=$'\033[34m' _C_DIM=$'\033[2m' _C_RESET=$'\033[0m'
else
  _C_RED='' _C_YELLOW='' _C_GREEN='' _C_BLUE='' _C_DIM='' _C_RESET=''
fi

log_info() { printf '%s==>%s %s\n' "$_C_BLUE" "$_C_RESET" "$*" >&2; }
log_ok() { printf '%s ok%s %s\n' "$_C_GREEN" "$_C_RESET" "$*" >&2; }
log_warn() { printf '%swarn%s %s\n' "$_C_YELLOW" "$_C_RESET" "$*" >&2; }
log_error() { printf '%serror%s %s\n' "$_C_RED" "$_C_RESET" "$*" >&2; }
log_debug() { [[ -n "${DOTFILES_DEBUG:-}" ]] && printf '%s%s%s\n' "$_C_DIM" "$*" "$_C_RESET" >&2; return 0; }

die() {
  log_error "$*"
  exit 1
}

# ---------------------------------------------------------------- execution

# run_cmd CMD...: execute, or only print it under --dry-run.
run_cmd() {
  if [[ "$DRY_RUN" == 1 ]]; then
    printf '%s[dry-run]%s %s\n' "$_C_DIM" "$_C_RESET" "$*" >&2
    return 0
  fi
  log_debug "+ $*"
  "$@"
}

# retry ATTEMPTS CMD...: re-run a flaky (network) command with backoff.
retry() {
  local attempts=$1 n=1 delay=${RETRY_DELAY:-2}
  shift
  while :; do
    if run_cmd "$@"; then
      return 0
    fi
    if ((n >= attempts)); then
      log_error "failed after $attempts attempts: $*"
      return 1
    fi
    log_warn "attempt $n/$attempts failed, retrying in ${delay}s: $*"
    sleep "$delay"
    n=$((n + 1))
    delay=$((delay * 2))
  done
}

has() { command -v "$1" >/dev/null 2>&1; }

require_cmd() {
  local cmd
  for cmd in "$@"; do
    has "$cmd" || die "required command not found: $cmd"
  done
}

# ---------------------------------------------------------------- platform

# detect_os: sets OS to macos|ubuntu|fedora|al2023|unsupported.
# DOTFILES_OS_RELEASE and DOTFILES_UNAME override the probes (tests).
detect_os() {
  local kernel os_release="${DOTFILES_OS_RELEASE:-/etc/os-release}"
  kernel="${DOTFILES_UNAME:-$(uname -s)}"
  OS=unsupported
  case "$kernel" in
    Darwin) OS=macos ;;
    Linux)
      if [[ -r "$os_release" ]]; then
        local id id_like
        # shellcheck disable=SC1090 # os-release is plain KEY=value
        id="$(. "$os_release" && echo "${ID:-}")"
        # shellcheck disable=SC1090
        id_like="$(. "$os_release" && echo "${ID_LIKE:-}")"
        case "$id" in
          ubuntu | debian) OS=ubuntu ;;
          amzn) OS=al2023 ;;
          fedora | rhel | centos | rocky | almalinux) OS=fedora ;;
          *)
            case " $id_like " in
              *" debian "*) OS=ubuntu ;;
              *" fedora "* | *" rhel "*) OS=fedora ;;
            esac
            ;;
        esac
      fi
      ;;
  esac
  export OS
}

brew_prefix() {
  if [[ -n "${HOMEBREW_PREFIX:-}" && -x "$HOMEBREW_PREFIX/bin/brew" ]]; then
    echo "$HOMEBREW_PREFIX"
  elif [[ -x /opt/homebrew/bin/brew ]]; then
    echo /opt/homebrew
  elif [[ -x /usr/local/bin/brew ]]; then
    echo /usr/local
  elif [[ -x /home/linuxbrew/.linuxbrew/bin/brew ]]; then
    echo /home/linuxbrew/.linuxbrew
  else
    return 1
  fi
}

path_prepend() {
  [[ -d "$1" ]] || return 0
  case ":$PATH:" in
    *":$1:"*) ;;
    *) PATH="$1:$PATH" ;;
  esac
}

# setup_path: make tools installed by earlier steps visible. Each step runs
# in its own subshell, so every step calls this instead of inheriting PATH.
setup_path() {
  local prefix
  if prefix="$(brew_prefix)"; then
    path_prepend "$prefix/sbin"
    path_prepend "$prefix/bin"
  fi
  path_prepend "$HOME/.cargo/bin"
  path_prepend "$HOME/.local/share/mise/shims"
  path_prepend "$HOME/.local/bin"
  export PATH
}

# ---------------------------------------------------------------- files

# list_file FILE: print non-empty, non-comment lines with spaces trimmed.
list_file() {
  [[ -f "$1" ]] || return 0
  sed -e 's/#.*$//' -e 's/^[[:space:]]*//' -e 's/[[:space:]]*$//' "$1" | grep -v '^$' || true
}

# resolve PATH: physical absolute path, following symlinks (no GNU readlink
# on macOS). Works for paths that do not exist yet as long as the parent does.
resolve() {
  local target=$1 dir base n=0
  while [[ -L "$target" ]]; do
    n=$((n + 1))
    ((n > 40)) && return 1
    dir="$(cd -P "$(dirname "$target")" 2>/dev/null && pwd)" || return 1
    target="$(readlink "$target")"
    [[ "$target" != /* ]] && target="$dir/$target"
  done
  dir="$(cd -P "$(dirname "$target")" 2>/dev/null && pwd)" || return 1
  base="$(basename "$target")"
  if [[ "$base" == / || "$base" == . ]]; then
    echo "$dir"
  else
    echo "${dir%/}/$base"
  fi
}

# backup_path PATH: move PATH into the run's backup directory, keeping its
# location relative to $HOME so it can be restored by hand.
backup_path() {
  local src=$1 rel dest
  BACKUP_DIR="${BACKUP_DIR:-$DOTFILES_STATE_DIR/backup/$(date +%Y%m%d-%H%M%S)}"
  case "$src" in
    "$HOME"/*) rel="${src#"$HOME"/}" ;;
    *) rel="${src#/}" ;;
  esac
  dest="$BACKUP_DIR/$rel"
  run_cmd mkdir -p "$(dirname "$dest")"
  run_cmd mv "$src" "$dest"
  log_warn "backed up $src -> $dest"
}

# ---------------------------------------------------------------- prompts

# has_tty: a terminal is available to ask questions on.
has_tty() {
  [[ -t 0 ]] || { : </dev/tty; } 2>/dev/null
}

# confirm QUESTION: yes under --yes, no when there is no terminal to ask.
confirm() {
  [[ "$ASSUME_YES" == 1 ]] && return 0
  local answer
  if [[ -t 0 ]]; then
    read -r -p "$1 [y/N] " answer
  elif has_tty; then
    read -r -p "$1 [y/N] " answer </dev/tty
  else
    return 1
  fi
  [[ "$answer" == y || "$answer" == Y || "$answer" == yes ]]
}

# ---------------------------------------------------------------- sudo

_SUDO_KEEPALIVE_PID=

# sudo_init: ask for the password once and keep the timestamp fresh, so
# non-interactive installers (Homebrew, casks) can use sudo -n later.
sudo_init() {
  [[ "$DRY_RUN" == 1 ]] && return 0
  [[ "$(id -u)" == 0 ]] && return 0
  has sudo || die "sudo is required"
  if ! sudo -n true 2>/dev/null; then
    log_info "Administrator password is needed for package installation."
    sudo -v || die "could not obtain sudo"
  fi
  (
    while kill -0 "$$" 2>/dev/null; do
      sudo -n true 2>/dev/null
      sleep 50
    done
  ) >/dev/null 2>&1 &
  _SUDO_KEEPALIVE_PID=$!
}

sudo_stop() {
  if [[ -n "$_SUDO_KEEPALIVE_PID" ]]; then
    kill "$_SUDO_KEEPALIVE_PID" 2>/dev/null || true
    _SUDO_KEEPALIVE_PID=
  fi
}

# step_main FUNC: call FUNC unless the file is only being sourced for tests.
step_main() {
  [[ "${DOTFILES_SOURCE_ONLY:-0}" == 1 ]] && return 0
  "$@"
}
