#!/usr/bin/env bats

load helpers

setup() {
  require_cmd_or_skip stow
  common_setup
  export OS=macos
  # A small config tree so the tests do not depend on the real packages
  export CONFIG_DIR="$TEST_ROOT/config"
  mkdir -p "$CONFIG_DIR/common/zsh" "$CONFIG_DIR/common/nvim/.config/nvim/lua" \
    "$CONFIG_DIR/macos/karabiner/.config/karabiner" "$CONFIG_DIR/common/claude/.claude/voice"
  echo zshrc >"$CONFIG_DIR/common/zsh/.zshrc"
  echo init >"$CONFIG_DIR/common/nvim/.config/nvim/init.lua"
  echo mod >"$CONFIG_DIR/common/nvim/.config/nvim/lua/mod.lua"
  echo '{}' >"$CONFIG_DIR/macos/karabiner/.config/karabiner/karabiner.json"
  echo speak >"$CONFIG_DIR/common/claude/.claude/voice/speak.ts"
  export LINK_TARGET="$HOME"
  load_step 30-link.sh
}

teardown() { common_teardown; }

target_of() { resolve "$HOME/$1"; }

@test "links every package into an empty home" {
  run link
  [ "$status" -eq 0 ]
  [ "$(target_of .zshrc)" = "$CONFIG_DIR/common/zsh/.zshrc" ]
  [ "$(target_of .config/nvim/lua/mod.lua)" = "$CONFIG_DIR/common/nvim/.config/nvim/lua/mod.lua" ]
  [ "$(target_of .claude/voice/speak.ts)" = "$CONFIG_DIR/common/claude/.claude/voice/speak.ts" ]
  # shared directories stay real
  [ -d "$HOME/.config" ] && [ ! -L "$HOME/.config" ]
  [ -d "$HOME/.claude" ] && [ ! -L "$HOME/.claude" ]
  [ ! -e "$BACKUP_DIR" ]
}

@test "karabiner is linked as a whole directory" {
  run link
  [ "$status" -eq 0 ]
  [ -L "$HOME/.config/karabiner" ]
  [ "$(target_of .config/karabiner)" = "$CONFIG_DIR/macos/karabiner/.config/karabiner" ]
}

@test "macos packages are skipped on Linux" {
  OS=ubuntu run link
  [ "$status" -eq 0 ]
  [ ! -e "$HOME/.config/karabiner" ]
  [ -L "$HOME/.zshrc" ]
}

@test "running twice changes nothing" {
  link
  run link
  [ "$status" -eq 0 ]
  [ ! -e "$BACKUP_DIR" ]
  [ "$(target_of .zshrc)" = "$CONFIG_DIR/common/zsh/.zshrc" ]
}

@test "an existing file is backed up, not lost" {
  echo mine >"$HOME/.zshrc"
  run link
  [ "$status" -eq 0 ]
  [ "$(cat "$BACKUP_DIR/.zshrc")" = mine ]
  [ "$(target_of .zshrc)" = "$CONFIG_DIR/common/zsh/.zshrc" ]
}

@test "a symlink to somewhere else is backed up" {
  echo other >"$TEST_ROOT/other"
  ln -s "$TEST_ROOT/other" "$HOME/.zshrc"
  run link
  [ "$status" -eq 0 ]
  [ -L "$BACKUP_DIR/.zshrc" ]
  [ "$(cat "$TEST_ROOT/other")" = other ]
  [ "$(target_of .zshrc)" = "$CONFIG_DIR/common/zsh/.zshrc" ]
}

@test "a directory symlinked elsewhere is backed up without touching its files" {
  mkdir -p "$TEST_ROOT/elsewhere/nvim" "$HOME/.config"
  echo theirs >"$TEST_ROOT/elsewhere/nvim/init.lua"
  ln -s "$TEST_ROOT/elsewhere/nvim" "$HOME/.config/nvim"
  run link
  [ "$status" -eq 0 ]
  [ "$(cat "$TEST_ROOT/elsewhere/nvim/init.lua")" = theirs ]
  [ "$(target_of .config/nvim/init.lua)" = "$CONFIG_DIR/common/nvim/.config/nvim/init.lua" ]
}

@test "a real karabiner directory written by the app is backed up" {
  mkdir -p "$HOME/.config/karabiner"
  echo '{"app":1}' >"$HOME/.config/karabiner/karabiner.json"
  run link
  [ "$status" -eq 0 ]
  [ -L "$HOME/.config/karabiner" ]
  [ "$(cat "$BACKUP_DIR/.config/karabiner/karabiner.json")" = '{"app":1}' ]
}

@test "absolute links to the right file are replaced by stow links" {
  ln -s "$CONFIG_DIR/common/zsh/.zshrc" "$HOME/.zshrc"
  run link
  [ "$status" -eq 0 ]
  [[ "$(readlink "$HOME/.zshrc")" != /* ]]
  [ ! -e "$BACKUP_DIR" ]
}

@test "a file where a directory is needed is backed up" {
  echo oops >"$HOME/.claude"
  run link
  [ "$status" -eq 0 ]
  [ "$(cat "$BACKUP_DIR/.claude")" = oops ]
  [ -d "$HOME/.claude/voice" ]
}

@test "dangling links into the repo are removed, others are kept" {
  mkdir -p "$HOME/.config"
  ln -s "$DOTFILES_DIR/config/fish/.config/fish" "$HOME/.config/fish"
  ln -s "$TEST_ROOT/nowhere" "$HOME/.config/foreign"
  run link
  [ "$status" -eq 0 ]
  [ ! -L "$HOME/.config/fish" ]
  [ -L "$HOME/.config/foreign" ]
}

@test "dry-run changes nothing" {
  echo mine >"$HOME/.zshrc"
  DRY_RUN=1 run link
  [ "$status" -eq 0 ]
  [ "$(cat "$HOME/.zshrc")" = mine ]
  [ ! -L "$HOME/.zshrc" ]
  [ ! -e "$BACKUP_DIR" ]
  [ ! -e "$HOME/.config" ]
}

@test "fails clearly without stow" {
  PATH=/nonexistent run link
  [ "$status" -ne 0 ]
  [[ "$output" == *"GNU Stow is not installed"* ]]
}

@test "the real repository config links cleanly into an empty home" {
  CONFIG_DIR="$REPO_ROOT/config" run link
  [ "$status" -eq 0 ]
  [ "$(target_of .zshrc)" = "$REPO_ROOT/config/common/zsh/.zshrc" ]
  [ "$(target_of .config/tmux/status-wrap.sh)" = "$REPO_ROOT/config/common/tmux/.config/tmux/status-wrap.sh" ]
  [ "$(target_of .claude/statusline-command.sh)" = "$REPO_ROOT/config/common/claude/.claude/statusline-command.sh" ]
  [ ! -e "$HOME/.claude/settings.json" ]
}
