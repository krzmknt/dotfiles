#!/usr/bin/env bats
# Static checks: shellcheck, bash 3.2 compatibility, zsh startup, packages.

load helpers

setup() { common_setup; }
teardown() { common_teardown; }

installer_scripts() {
  echo "$REPO_ROOT/install"
  ls "$REPO_ROOT"/lib/*.sh "$REPO_ROOT"/install.d/*.sh "$REPO_ROOT/bin/dotfiles-link"
}

@test "shellcheck passes on the installer" {
  require_cmd_or_skip shellcheck
  # shellcheck disable=SC2046
  # warnings and errors only: info-level hints differ between shellcheck versions
  run shellcheck -S warning -x -P "$REPO_ROOT" $(installer_scripts)
  echo "$output"
  [ "$status" -eq 0 ]
}

@test "the installer parses with macOS /bin/bash 3.2" {
  [ -x /bin/bash ] || skip "no /bin/bash"
  local f
  for f in $(installer_scripts); do
    /bin/bash -n "$f"
  done
  # features bash 3.2 lacks
  ! grep -nE '^[^#]*(declare -A|mapfile|readarray|\$\{[a-zA-Z_]+(,,|\^\^)\})' $(installer_scripts)
}

@test "the installer runs its help with /bin/bash" {
  [ -x /bin/bash ] || skip "no /bin/bash"
  run /bin/bash "$REPO_ROOT/install" --list
  [ "$status" -eq 0 ]
}

@test "zshrc starts without errors in an empty HOME" {
  require_cmd_or_skip zsh
  cp "$REPO_ROOT/config/common/zsh/.zshrc" "$HOME/.zshrc"
  cd "$HOME"
  run env -i HOME="$HOME" PATH=/usr/bin:/bin TERM=dumb zsh -i -c 'echo ready' </dev/null 2>"$TEST_ROOT/err"
  [ "$status" -eq 0 ]
  [[ "$output" == *ready* ]]
  [ ! -s "$TEST_ROOT/err" ] || { cat "$TEST_ROOT/err"; false; }
}

@test "zshrc has no machine-specific absolute paths" {
  ! grep -n '/Users/' "$REPO_ROOT/config/common/zsh/.zshrc"
}

@test "package lists have no duplicates" {
  local f dups
  for f in apt-packages.txt dnf-packages.txt cargo-packages.txt npm-packages.txt; do
    dups="$(list_file_dups "$REPO_ROOT/packages/$f")"
    [ -z "$dups" ] || { echo "$f: $dups"; false; }
  done
  dups="$(grep -oE '^(brew|cask) "[^"]+"' "$REPO_ROOT/packages/Brewfile" | sort | uniq -d)"
  [ -z "$dups" ] || { echo "Brewfile: $dups"; false; }
}

list_file_dups() {
  sed -e 's/#.*$//' -e 's/[[:space:]]//g' "$1" | grep -v '^$' | sort | uniq -d
}

@test "Brewfile parses" {
  require_cmd_or_skip brew
  HOMEBREW_NO_AUTO_UPDATE=1 run brew bundle list --all --file="$REPO_ROOT/packages/Brewfile"
  [ "$status" -eq 0 ]
  [[ "$output" == *stow* ]]
}
