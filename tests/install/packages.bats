#!/usr/bin/env bats

load helpers

setup() {
  common_setup
  export OS=macos
  load_step 20-packages.sh
}

teardown() { common_teardown; }

@test "trusts the taps a Brewfile names before installing" {
  stub brew 0
  printf 'tap "someone/formulae"\nbrew "someone/formulae/tool"\n  tap "other/tap", "https://example.com/tap"\n' >"$TEST_ROOT/Brewfile"
  run trust_taps "$TEST_ROOT/Brewfile"
  [ "$status" -eq 0 ]
  [[ "$(calls)" == *"brew trust --tap someone/formulae"* ]]
  [[ "$(calls)" == *"brew trust --tap other/tap"* ]]
}

@test "the real Brewfile's taps are trusted" {
  stub brew 0
  run trust_taps "$REPO_ROOT/packages/Brewfile"
  [ "$status" -eq 0 ]
  [[ "$(calls)" == *"brew trust --tap koekeishiya/formulae"* ]]
}

@test "dry-run trusts nothing" {
  stub brew 0
  DRY_RUN=1
  run trust_taps "$REPO_ROOT/packages/Brewfile"
  [ "$status" -eq 0 ]
  [[ "$(calls)" != *"--tap"* ]]
}
