#!/usr/bin/env bats

load helpers

setup() {
  require_cmd_or_skip jq
  common_setup
  export CLAUDE_TEMPLATE="$TEST_ROOT/template.json"
  export CLAUDE_SETTINGS="$HOME/.claude/settings.json"
  echo '{"model":"opus","theme":"dark","env":{"A":"1"}}' >"$CLAUDE_TEMPLATE"
  load_step 70-claude.sh
}

teardown() { common_teardown; }

@test "creates settings from the template" {
  run claude_settings
  [ "$status" -eq 0 ]
  [ "$(jq -r .model "$CLAUDE_SETTINGS")" = opus ]
  [ ! -L "$CLAUDE_SETTINGS" ]
}

@test "keeps local values and adds missing template keys" {
  mkdir -p "$HOME/.claude"
  echo '{"model":"sonnet","env":{"B":"2"},"permissions":{"allow":["x"]}}' >"$CLAUDE_SETTINGS"
  run claude_settings
  [ "$status" -eq 0 ]
  [ "$(jq -r .model "$CLAUDE_SETTINGS")" = sonnet ]
  [ "$(jq -r .theme "$CLAUDE_SETTINGS")" = dark ]
  [ "$(jq -r .env.A "$CLAUDE_SETTINGS")" = 1 ]
  [ "$(jq -r .env.B "$CLAUDE_SETTINGS")" = 2 ]
  [ "$(jq -r '.permissions.allow[0]' "$CLAUDE_SETTINGS")" = x ]
  # the previous file is kept
  [ "$(jq -r .model "$BACKUP_DIR/.claude/settings.json")" = sonnet ]
}

@test "does nothing when every template key is present" {
  mkdir -p "$HOME/.claude"
  echo '{"model":"sonnet","theme":"x","env":{"A":"0"}}' >"$CLAUDE_SETTINGS"
  run claude_settings
  [ "$status" -eq 0 ]
  [ ! -e "$BACKUP_DIR" ]
  [ "$(jq -c . "$CLAUDE_SETTINGS")" = '{"model":"sonnet","theme":"x","env":{"A":"0"}}' ]
}

@test "a settings file linked into the repo becomes a local file" {
  mkdir -p "$HOME/.claude"
  echo '{"model":"haiku"}' >"$TEST_ROOT/linked.json"
  ln -s "$TEST_ROOT/linked.json" "$CLAUDE_SETTINGS"
  run claude_settings
  [ "$status" -eq 0 ]
  [ ! -L "$CLAUDE_SETTINGS" ]
  [ "$(jq -r .model "$CLAUDE_SETTINGS")" = haiku ]
  [ "$(jq -r .theme "$CLAUDE_SETTINGS")" = dark ]
  [ "$(jq -r .model "$TEST_ROOT/linked.json")" = haiku ]
}

@test "a dangling link is replaced by the template" {
  mkdir -p "$HOME/.claude"
  ln -s "$TEST_ROOT/gone.json" "$CLAUDE_SETTINGS"
  run claude_settings
  [ "$status" -eq 0 ]
  [ "$(jq -r .model "$CLAUDE_SETTINGS")" = opus ]
}

@test "invalid local JSON is left untouched and reported" {
  mkdir -p "$HOME/.claude"
  echo '{broken' >"$CLAUDE_SETTINGS"
  run claude_settings
  [ "$status" -eq 1 ]
  [[ "$output" == *"not valid JSON"* ]]
  [ "$(cat "$CLAUDE_SETTINGS")" = '{broken' ]
}

@test "an invalid template stops the step" {
  echo nope >"$CLAUDE_TEMPLATE"
  run claude_settings
  [ "$status" -ne 0 ]
  [ ! -e "$CLAUDE_SETTINGS" ]
}

@test "dry-run changes nothing" {
  mkdir -p "$HOME/.claude"
  echo '{"model":"sonnet"}' >"$CLAUDE_SETTINGS"
  DRY_RUN=1 run claude_settings
  [ "$status" -eq 0 ]
  [ "$(jq -c . "$CLAUDE_SETTINGS")" = '{"model":"sonnet"}' ]
}

@test "the repository template is valid and portable" {
  run jq empty "$REPO_ROOT/templates/claude/settings.json"
  [ "$status" -eq 0 ]
  ! grep -q '/Users/' "$REPO_ROOT/templates/claude/settings.json"
}
