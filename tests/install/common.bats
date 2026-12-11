#!/usr/bin/env bats

load helpers

setup() {
  common_setup
  # shellcheck source=../../lib/common.sh
  source "$REPO_ROOT/lib/common.sh"
}

teardown() { common_teardown; }

os_release() {
  printf '%s\n' "$@" >"$TEST_ROOT/os-release"
  export DOTFILES_OS_RELEASE="$TEST_ROOT/os-release"
}

@test "detect_os: Darwin is macos" {
  DOTFILES_UNAME=Darwin detect_os
  [ "$OS" = macos ]
}

@test "detect_os: Ubuntu, Debian and Debian derivatives" {
  os_release 'ID=ubuntu'
  DOTFILES_UNAME=Linux detect_os
  [ "$OS" = ubuntu ]
  os_release 'ID=debian'
  DOTFILES_UNAME=Linux detect_os
  [ "$OS" = ubuntu ]
  os_release 'ID=pop' 'ID_LIKE="ubuntu debian"'
  DOTFILES_UNAME=Linux detect_os
  [ "$OS" = ubuntu ]
}

@test "detect_os: Amazon Linux and Fedora family" {
  os_release 'ID="amzn"'
  DOTFILES_UNAME=Linux detect_os
  [ "$OS" = al2023 ]
  os_release 'ID=rocky' 'ID_LIKE="rhel centos fedora"'
  DOTFILES_UNAME=Linux detect_os
  [ "$OS" = fedora ]
}

@test "detect_os: unknown systems are unsupported" {
  os_release 'ID=arch'
  DOTFILES_UNAME=Linux detect_os
  [ "$OS" = unsupported ]
  DOTFILES_OS_RELEASE="$TEST_ROOT/missing" DOTFILES_UNAME=Linux detect_os
  [ "$OS" = unsupported ]
  DOTFILES_UNAME=FreeBSD detect_os
  [ "$OS" = unsupported ]
}

@test "list_file drops comments, blank lines and surrounding spaces" {
  printf '# header\n\n  git  \nstow # inline\n\t\n' >"$TEST_ROOT/list"
  run list_file "$TEST_ROOT/list"
  [ "$status" -eq 0 ]
  [ "$output" = $'git\nstow' ]
}

@test "list_file on a missing file prints nothing" {
  run list_file "$TEST_ROOT/none"
  [ "$status" -eq 0 ]
  [ -z "$output" ]
}

@test "run executes, or only prints under dry-run" {
  run run_cmd touch "$TEST_ROOT/made"
  [ -f "$TEST_ROOT/made" ]
  DRY_RUN=1
  run run_cmd touch "$TEST_ROOT/not-made"
  [ "$status" -eq 0 ]
  [[ "$output" == *"[dry-run] touch"* ]]
  [ ! -e "$TEST_ROOT/not-made" ]
}

@test "retry succeeds once the command does" {
  echo 0 >"$TEST_ROOT/n"
  flaky() {
    local n
    n=$(($(cat "$TEST_ROOT/n") + 1))
    echo "$n" >"$TEST_ROOT/n"
    ((n >= 3))
  }
  run retry 3 flaky
  [ "$status" -eq 0 ]
  [ "$(cat "$TEST_ROOT/n")" = 3 ]
}

@test "retry gives up after the last attempt" {
  run retry 2 false
  [ "$status" -eq 1 ]
  [[ "$output" == *"failed after 2 attempts"* ]]
}

@test "resolve follows relative and chained symlinks" {
  mkdir -p "$TEST_ROOT/a/b"
  touch "$TEST_ROOT/a/b/file"
  ln -s b/file "$TEST_ROOT/a/link1"
  ln -s "$TEST_ROOT/a/link1" "$TEST_ROOT/link2"
  [ "$(resolve "$TEST_ROOT/link2")" = "$TEST_ROOT/a/b/file" ]
}

@test "resolve fails on a symlink loop" {
  ln -s loop2 "$TEST_ROOT/loop1"
  ln -s loop1 "$TEST_ROOT/loop2"
  run resolve "$TEST_ROOT/loop1"
  [ "$status" -ne 0 ]
}

@test "backup_path keeps the path relative to HOME" {
  mkdir -p "$HOME/.config/app"
  echo keep >"$HOME/.config/app/conf"
  backup_path "$HOME/.config/app/conf"
  [ ! -e "$HOME/.config/app/conf" ]
  [ "$(cat "$BACKUP_DIR/.config/app/conf")" = keep ]
}

@test "confirm: yes with --yes, no without a terminal" {
  ASSUME_YES=1 run confirm "ok?"
  [ "$status" -eq 0 ]
  ASSUME_YES=0
  run confirm "ok?" </dev/null
  # bats has no controlling terminal in CI; with one, /dev/tty would be read
  if ! { : </dev/tty; } 2>/dev/null; then
    [ "$status" -eq 1 ]
  fi
}

@test "setup_path adds user bin directories once" {
  mkdir -p "$HOME/.local/bin"
  PATH=/usr/bin:/bin
  setup_path
  setup_path
  [ "$(echo "$PATH" | tr ':' '\n' | grep -c "^$HOME/.local/bin$")" = 1 ]
}
