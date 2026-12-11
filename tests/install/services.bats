#!/usr/bin/env bats

load helpers

setup() {
  common_setup
  export OS=macos
  load_step 35-services.sh
}

teardown() { common_teardown; }

@test "starts services that are not running" {
  stub launchctl 113
  stub yabai 0
  stub skhd 0
  run start_services
  [ "$status" -eq 0 ]
  [[ "$(calls)" == *"yabai --start-service"* ]]
  [[ "$(calls)" == *"skhd --start-service"* ]]
}

@test "leaves running services alone (idempotent)" {
  stub launchctl 0
  stub yabai 0
  stub skhd 0
  run start_services
  [ "$status" -eq 0 ]
  [[ "$output" == *"already running"* ]]
  [[ "$(calls)" != *"--start-service"* ]]
}

@test "reports a service that is not installed" {
  stub launchctl 113
  stub yabai 0
  SERVICES="yabai not-a-real-service-xyz"
  run start_services
  [ "$status" -eq 1 ]
  [[ "$output" == *"not-a-real-service-xyz is not installed"* ]]
}

@test "dry-run starts nothing" {
  stub launchctl 113
  stub yabai 0
  stub skhd 0
  DRY_RUN=1
  run start_services
  [ "$status" -eq 0 ]
  [[ "$(calls)" != *"--start-service"* ]]
}

@test "does nothing off macOS" {
  OS=ubuntu
  run start_services
  [ "$status" -eq 0 ]
  [[ "$output" == *"nothing to do"* ]]
}
