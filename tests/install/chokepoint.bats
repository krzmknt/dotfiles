#!/usr/bin/env bats

load helpers

setup() {
  common_setup
  export OS=macos
  export CHOKEPOINT_DIR="$TEST_ROOT/chokepoint"
  export CHOKEPOINT_INSTALL_ENV="$TEST_ROOT/install.env"
  export CHOKEPOINT_AGENT_ENV="$TEST_ROOT/alloy-config.env"
  mkdir -p "$CHOKEPOINT_DIR/.git" "$CHOKEPOINT_DIR/hub" "$CHOKEPOINT_DIR/agent/macos"
  fake_script hub/install.sh 'printf "CHOKEPOINT_PASSWORD=hubpw\nCHOKEPOINT_GRAFANA_TOKEN=hubtok\n" >"'"$CHOKEPOINT_DIR"'/hub/.env"'
  fake_script hub/restore.sh 'printf "CHOKEPOINT_PASSWORD=restoredpw\nCHOKEPOINT_GRAFANA_TOKEN=restoredtok\n" >"'"$CHOKEPOINT_DIR"'/hub/.env"'
  fake_script agent/macos/install.sh ''
  stub git 0
  load_step 90-chokepoint.sh
}

teardown() { common_teardown; }

# fake_script PATH BODY: a script in the fake chokepoint checkout that records its call.
fake_script() {
  cat >"$CHOKEPOINT_DIR/$1" <<EOF
#!/bin/bash
echo "$1 \$*" >>"$TEST_ROOT/calls"
$2
EOF
  chmod +x "$CHOKEPOINT_DIR/$1"
}

@test "without install.env it explains what to write" {
  run chokepoint_step
  [ "$status" -eq 1 ]
  [[ "$output" == *"CHOKEPOINT_ROLE=agent"* ]]
  [[ "$(calls)" != *install.sh* ]]
}

@test "agent: sends to the configured hub" {
  printf 'CHOKEPOINT_ROLE=agent\nCHOKEPOINT_HUB_URL=http://mini:9000\nCHOKEPOINT_PASSWORD=pw\nCHOKEPOINT_GRAFANA_TOKEN=tok\n' >"$CHOKEPOINT_INSTALL_ENV"
  run chokepoint_step
  [ "$status" -eq 0 ]
  [[ "$(calls)" == *"agent/macos/install.sh --user chokepoint --claude-code --hub http://mini:9000 --password pw --grafana-url http://mini:3000 --grafana-token tok"* ]]
  [[ "$(calls)" != *hub/install.sh* ]]
}

@test "agent: missing values are reported on a new machine" {
  printf 'CHOKEPOINT_ROLE=agent\nCHOKEPOINT_HUB_URL=http://mini:9000\n' >"$CHOKEPOINT_INSTALL_ENV"
  run chokepoint_step
  [ "$status" -eq 1 ]
  [[ "$output" == *"CHOKEPOINT_PASSWORD is missing"* ]]
}

@test "hub: starts the hub, then sends this machine's data to it" {
  printf 'CHOKEPOINT_ROLE=hub\nCHOKEPOINT_HOST=mac-mini\n' >"$CHOKEPOINT_INSTALL_ENV"
  run chokepoint_step
  [ "$status" -eq 0 ]
  [[ "$(calls)" == *"hub/install.sh"* ]]
  [[ "$(calls)" == *"--hub http://127.0.0.1:9000 --password hubpw --host mac-mini --grafana-url http://127.0.0.1:3000 --grafana-token hubtok"* ]]
}

@test "hub: restores a backup on the first run only" {
  touch "$TEST_ROOT/hub.tar"
  printf 'CHOKEPOINT_ROLE=hub\nCHOKEPOINT_HUB_BACKUP=%s\n' "$TEST_ROOT/hub.tar" >"$CHOKEPOINT_INSTALL_ENV"
  run chokepoint_step
  [ "$status" -eq 0 ]
  [[ "$(calls)" == *"hub/restore.sh $TEST_ROOT/hub.tar"* ]]
  [[ "$(calls)" == *"--password restoredpw"* ]]
  : >"$TEST_ROOT/calls"
  run chokepoint_step
  [ "$status" -eq 0 ]
  [[ "$(calls)" != *restore.sh* ]]
  [[ "$(calls)" == *"hub/install.sh"* ]]
}

@test "re-applies an existing agent without install.env" {
  touch "$CHOKEPOINT_AGENT_ENV"
  run chokepoint_step
  [ "$status" -eq 0 ]
  [[ "$(calls)" == *"agent/macos/install.sh --user chokepoint --claude-code"* ]]
  [[ "$(calls)" != *"--hub"* ]]
}

@test "dry-run never prints secrets" {
  printf 'CHOKEPOINT_ROLE=agent\nCHOKEPOINT_HUB_URL=http://mini:9000\nCHOKEPOINT_PASSWORD=s3cret\nCHOKEPOINT_GRAFANA_TOKEN=t0ken\n' >"$CHOKEPOINT_INSTALL_ENV"
  DRY_RUN=1
  run chokepoint_step
  [ "$status" -eq 0 ]
  [[ "$output" != *s3cret* && "$output" != *t0ken* ]]
  [[ "$(calls)" != *agent/macos/install.sh* ]]
}

@test "an unknown role is rejected" {
  printf 'CHOKEPOINT_ROLE=server\n' >"$CHOKEPOINT_INSTALL_ENV"
  run chokepoint_step
  [ "$status" -eq 1 ]
  [[ "$output" == *"must be hub or agent"* ]]
}

@test "a private repo needs gh auth before cloning" {
  rm -rf "$CHOKEPOINT_DIR"
  printf 'CHOKEPOINT_ROLE=hub\n' >"$CHOKEPOINT_INSTALL_ENV"
  stub gh 1
  run chokepoint_step
  [ "$status" -eq 1 ]
  [[ "$output" == *"gh auth login"* ]]
}

@test "skips off macOS" {
  OS=ubuntu
  run chokepoint_step
  [ "$status" -eq 0 ]
  [[ "$output" == *"only macOS"* ]]
}
