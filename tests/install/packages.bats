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

@test "accepts the Xcode license when Homebrew would refuse to run" {
  export XCODE_APP="$TEST_ROOT/Xcode.app"
  mkdir -p "$XCODE_APP"
  stub xcodebuild 1
  stub sudo 0
  run xcode_ready
  [ "$status" -eq 0 ]
  [[ "$(calls)" == *"sudo env DEVELOPER_DIR=$XCODE_APP/Contents/Developer xcodebuild -license accept"* ]]
  [[ "$(calls)" == *"xcodebuild -runFirstLaunch"* ]]
}

@test "leaves an accepted Xcode license alone" {
  export XCODE_APP="$TEST_ROOT/Xcode.app"
  mkdir -p "$XCODE_APP"
  stub xcodebuild 0
  stub sudo 0
  run xcode_ready
  [ "$status" -eq 0 ]
  [[ "$(calls)" != *sudo* ]]
}

@test "nothing to do without Xcode" {
  export XCODE_APP="$TEST_ROOT/none.app"
  stub sudo 0
  run xcode_ready
  [ "$status" -eq 0 ]
  [ -z "$(calls)" ]
}
