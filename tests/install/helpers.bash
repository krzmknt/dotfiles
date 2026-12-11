# Shared setup for the installer tests: every test gets its own $HOME and
# state directory, so nothing touches the real home directory.

REPO_ROOT="$(cd "$BATS_TEST_DIRNAME/../.." && pwd)"

common_setup() {
  TEST_ROOT="$(mktemp -d "${BATS_TMPDIR:-/tmp}/dotfiles-test.XXXXXX")"
  TEST_ROOT="$(cd -P "$TEST_ROOT" && pwd)"
  export HOME="$TEST_ROOT/home"
  mkdir -p "$HOME"
  export DOTFILES_STATE_DIR="$TEST_ROOT/state"
  export BACKUP_DIR="$TEST_ROOT/backup"
  export DOTFILES_DIR="$REPO_ROOT"
  export NO_COLOR=1 DRY_RUN=0 ASSUME_YES=0 RETRY_DELAY=0
  unset DOTFILES_COMMON_LOADED DOTFILES_DEBUG
}

common_teardown() {
  [[ -n "${TEST_ROOT:-}" ]] && rm -rf "$TEST_ROOT"
}

# load_step FILE: source lib/common.sh and a step without running it.
load_step() {
  # shellcheck source=lib/common.sh
  source "$REPO_ROOT/lib/common.sh"
  # shellcheck disable=SC2034 # read by step_main
  DOTFILES_SOURCE_ONLY=1
  # shellcheck disable=SC1090
  source "$REPO_ROOT/install.d/$1"
  # shellcheck disable=SC2034
  DOTFILES_SOURCE_ONLY=0
}

# stub NAME [EXIT_CODE] [OUTPUT]: put a fake command first on PATH that
# records its arguments in $TEST_ROOT/calls.
stub() {
  local name=$1 code=${2:-0} out=${3:-}
  mkdir -p "$TEST_ROOT/stubs"
  cat >"$TEST_ROOT/stubs/$name" <<STUB
#!/bin/bash
echo "$name \$*" >>"$TEST_ROOT/calls"
${out:+printf '%s\n' "$out"}
exit $code
STUB
  chmod +x "$TEST_ROOT/stubs/$name"
  case ":$PATH:" in
    *":$TEST_ROOT/stubs:"*) ;;
    *) export PATH="$TEST_ROOT/stubs:$PATH" ;;
  esac
}

calls() { cat "$TEST_ROOT/calls" 2>/dev/null || true; }

require_cmd_or_skip() {
  command -v "$1" >/dev/null 2>&1 || skip "$1 is not installed"
}
