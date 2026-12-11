#!/usr/bin/env bats

load helpers

setup() {
  common_setup
  export BIN_SRC="$TEST_ROOT/bin" BIN_DST="$HOME/.local/bin"
  mkdir -p "$BIN_SRC/lib"
  printf '#!/bin/sh\n' >"$BIN_SRC/tool"
  chmod +x "$BIN_SRC/tool"
  echo docs >"$BIN_SRC/README.md"
  load_step 60-bin.sh
}

teardown() { common_teardown; }

@test "links executables only" {
  run link_commands
  [ "$status" -eq 0 ]
  [ "$(readlink "$BIN_DST/tool")" = "$BIN_SRC/tool" ]
  [ ! -e "$BIN_DST/README.md" ]
  [ ! -e "$BIN_DST/lib" ]
}

@test "replaces a stale link" {
  mkdir -p "$BIN_DST"
  ln -s /old/tool "$BIN_DST/tool"
  run link_commands
  [ "$status" -eq 0 ]
  [ "$(readlink "$BIN_DST/tool")" = "$BIN_SRC/tool" ]
}

@test "never overwrites a real file" {
  mkdir -p "$BIN_DST"
  echo theirs >"$BIN_DST/tool"
  run link_commands
  [ "$status" -eq 0 ]
  [[ "$output" == *"real file"* ]]
  [ "$(cat "$BIN_DST/tool")" = theirs ]
}

@test "dotfiles-link relinks the real bin directory" {
  run env -u BIN_SRC -u BIN_DST -u DOTFILES_DIR "$REPO_ROOT/bin/dotfiles-link"
  [ "$status" -eq 0 ]
  [ "$(readlink "$HOME/.local/bin/dotfiles-link")" = "$REPO_ROOT/bin/dotfiles-link" ]
}

@test "removes links to commands that were removed from bin/" {
  mkdir -p "$BIN_DST"
  ln -s "$BIN_SRC/gone" "$BIN_DST/gone"
  ln -s /elsewhere/other "$BIN_DST/other"
  run link_commands
  [ "$status" -eq 0 ]
  [ ! -L "$BIN_DST/gone" ]
  [ -L "$BIN_DST/other" ]
}
