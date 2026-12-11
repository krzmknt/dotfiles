#!/usr/bin/env bats
# End-to-end tests of ./install: argument handling, step selection, error
# handling, locking and the curl | bash bootstrap.

load helpers

setup() {
  common_setup
  unset BACKUP_DIR DOTFILES_DIR
}

teardown() { common_teardown; }

no_tty() { ! { : </dev/tty; } 2>/dev/null; }

# fake_repo DIR STEP=BODY...: a copy of the installer with stand-in steps.
fake_repo() {
  local dir=$1 spec name body
  shift
  mkdir -p "$dir/install.d"
  cp "$REPO_ROOT/install" "$dir/install"
  cp -R "$REPO_ROOT/lib" "$dir/lib"
  for spec in "$@"; do
    name="${spec%%=*}"
    body="${spec#*=}"
    printf '%s\n' "$body" >"$dir/install.d/$name.sh"
  done
}

@test "--help prints usage" {
  run "$REPO_ROOT/install" --help
  [ "$status" -eq 0 ]
  [[ "$output" == *"Usage: install"* ]]
}

@test "unknown options and missing values are usage errors" {
  run "$REPO_ROOT/install" --bogus
  [ "$status" -eq 2 ]
  [[ "$output" == *"unknown option: --bogus"* ]]
  run "$REPO_ROOT/install" --only
  [ "$status" -eq 2 ]
  run "$REPO_ROOT/install" --skip=
  [ "$status" -eq 2 ]
}

@test "--list shows the steps in order" {
  run "$REPO_ROOT/install" --list
  [ "$status" -eq 0 ]
  [[ "${lines[0]}" == "prerequisites "*"(required)" ]]
  [[ "${lines[2]}" == "link "*"Stow"* ]]
  [[ "$output" == *"(opt-in)"* ]]
}

@test "unknown step names are rejected" {
  run "$REPO_ROOT/install" --yes --only link,nope
  [ "$status" -eq 1 ]
  [[ "$output" == *"unknown step: nope"* ]]
}

@test "refuses to run without a terminal unless --yes" {
  no_tty || skip "a terminal is attached"
  run "$REPO_ROOT/install" --only bin </dev/null
  [ "$status" -eq 1 ]
  [[ "$output" == *"pass --yes"* ]]
  [ ! -e "$HOME/.local/bin" ]
}

@test "dry-run of the offline steps leaves HOME empty" {
  require_cmd_or_skip stow
  require_cmd_or_skip jq
  run "$REPO_ROOT/install" --dry-run --only link,bin,claude
  [ "$status" -eq 0 ]
  [[ "$output" == *"[dry-run]"* ]]
  [[ "$output" == *"nothing was changed"* ]]
  [ -z "$(ls -A "$HOME")" ]
}

@test "installs the real config into an empty HOME" {
  require_cmd_or_skip stow
  require_cmd_or_skip jq
  run "$REPO_ROOT/install" --yes --only link,bin,claude
  [ "$status" -eq 0 ]
  [ -L "$HOME/.zshrc" ]
  [ -L "$HOME/.local/bin/dotfiles-link" ]
  [ -f "$HOME/.claude/settings.json" ] && [ ! -L "$HOME/.claude/settings.json" ]
  ls "$DOTFILES_STATE_DIR"/install-*.log
  # and again: idempotent, nothing backed up
  run "$REPO_ROOT/install" --yes --only link,bin,claude
  [ "$status" -eq 0 ]
  [ ! -d "$DOTFILES_STATE_DIR/backup" ]
}

@test "a failing step is reported and later steps still run" {
  fake_repo "$TEST_ROOT/repo" \
    "10-first=touch \"\$HOME/first\"" \
    "20-broken=exit 3" \
    "30-last=touch \"\$HOME/last\""
  run "$TEST_ROOT/repo/install" --yes
  [ "$status" -eq 1 ]
  [[ "$output" == *"broken"*"FAILED"* ]]
  [[ "$output" == *"failed steps: broken"* ]]
  [[ "$output" == *"$TEST_ROOT/repo/install --only broken"* ]]
  [ -f "$HOME/first" ] && [ -f "$HOME/last" ]
}

@test "a command failing inside a step ends that step (errexit)" {
  fake_repo "$TEST_ROOT/repo" "10-half=false
touch \"\$HOME/after\""
  run "$TEST_ROOT/repo/install" --yes
  [ "$status" -eq 1 ]
  [ ! -e "$HOME/after" ]
}

@test "a failing required step stops the run" {
  stub sudo 0
  stub curl 0
  fake_repo "$TEST_ROOT/repo" \
    "10-prerequisites=exit 1" \
    "20-next=touch \"\$HOME/next\""
  run "$TEST_ROOT/repo/install" --yes
  [ "$status" -eq 1 ]
  [[ "$output" == *"required step 'prerequisites' failed"* ]]
  [[ "$output" == *"next"*"not run"* ]]
  [ ! -e "$HOME/next" ]
}

@test "steps do not leak environment into each other" {
  fake_repo "$TEST_ROOT/repo" \
    "10-a=export LEAK=1; cd /" \
    "20-b=[ -z \"\${LEAK:-}\" ] && [ \"\$PWD\" != / ]"
  run "$TEST_ROOT/repo/install" --yes
  [ "$status" -eq 0 ]
}

@test "--skip and opt-in steps" {
  fake_repo "$TEST_ROOT/repo" \
    "10-a=touch \"\$HOME/a\"" \
    "20-b=touch \"\$HOME/b\"" \
    "80-system=touch \"\$HOME/system\""
  run "$TEST_ROOT/repo/install" --yes --skip b
  [ "$status" -eq 0 ]
  [ -f "$HOME/a" ] && [ ! -e "$HOME/b" ] && [ ! -e "$HOME/system" ]
  stub sudo 0
  run "$TEST_ROOT/repo/install" --yes --with-system --only system
  [ "$status" -eq 0 ]
  [ -f "$HOME/system" ]
}

@test "--with runs opt-in steps and rejects others" {
  fake_repo "$TEST_ROOT/repo" \
    "10-a=touch \"\$HOME/a\"" \
    "90-chokepoint=touch \"\$HOME/chokepoint\""
  run "$TEST_ROOT/repo/install" --yes
  [ "$status" -eq 0 ]
  [ ! -e "$HOME/chokepoint" ]
  stub curl 0
  run "$TEST_ROOT/repo/install" --yes --with chokepoint
  [ "$status" -eq 0 ]
  [ -f "$HOME/a" ] && [ -f "$HOME/chokepoint" ]
  run "$TEST_ROOT/repo/install" --yes --with a
  [ "$status" -eq 1 ]
  [[ "$output" == *"not an opt-in step"* ]]
}

@test "a second concurrent run is refused; a stale lock is cleared" {
  fake_repo "$TEST_ROOT/repo" "10-a=touch \"\$HOME/a\""
  mkdir -p "$DOTFILES_STATE_DIR/install.lock"
  echo $$ >"$DOTFILES_STATE_DIR/install.lock/pid"
  run "$TEST_ROOT/repo/install" --yes
  [ "$status" -eq 1 ]
  [[ "$output" == *"another install is running"* ]]
  [ ! -e "$HOME/a" ]

  echo 999999 >"$DOTFILES_STATE_DIR/install.lock/pid"
  run "$TEST_ROOT/repo/install" --yes
  [ "$status" -eq 0 ]
  [ -f "$HOME/a" ]
  [ ! -e "$DOTFILES_STATE_DIR/install.lock" ]
}

# ------------------------------------------------------------- bootstrap

make_origin() {
  fake_repo "$TEST_ROOT/src" "10-a=touch \"\$HOME/bootstrapped\""
  git -C "$TEST_ROOT/src" init -q -b main
  git -C "$TEST_ROOT/src" add -A
  git -C "$TEST_ROOT/src" -c user.name=t -c user.email=t@example.com commit -q -m init
  export DOTFILES_REPO_URL="$TEST_ROOT/src"
}

@test "bootstrap via bash -c clones the repo and runs it" {
  make_origin
  run bash -c "$(cat "$REPO_ROOT/install")" bash --dir "$TEST_ROOT/clone" --yes
  [ "$status" -eq 0 ]
  [ -d "$TEST_ROOT/clone/.git" ]
  [ -f "$HOME/bootstrapped" ]
}

@test "bootstrap via curl | bash works too" {
  make_origin
  run bash -c "cat '$REPO_ROOT/install' | bash -s -- --dir '$TEST_ROOT/clone' --yes"
  [ "$status" -eq 0 ]
  [ -f "$HOME/bootstrapped" ]
}

@test "bootstrap refuses a directory that is not a clone" {
  make_origin
  mkdir -p "$TEST_ROOT/clone"
  run bash -c "$(cat "$REPO_ROOT/install")" bash --dir "$TEST_ROOT/clone" --yes
  [ "$status" -eq 1 ]
  [[ "$output" == *"not a git repository"* ]]
}

@test "bootstrap keeps a clone with local changes as it is" {
  make_origin
  git clone -q "$DOTFILES_REPO_URL" "$TEST_ROOT/clone"
  echo local >>"$TEST_ROOT/clone/install.d/10-a.sh"
  run bash -c "$(cat "$REPO_ROOT/install")" bash --dir "$TEST_ROOT/clone" --yes
  [ "$status" -eq 0 ]
  [[ "$output" == *"has local changes; not updating"* ]]
}

@test "bootstrap fails cleanly when the clone fails" {
  export DOTFILES_REPO_URL="$TEST_ROOT/does-not-exist"
  RETRY_DELAY=0 run bash -c "$(sed 's/sleep \$((n \* 2))/:/' "$REPO_ROOT/install")" bash --dir "$TEST_ROOT/clone" --yes
  [ "$status" -eq 1 ]
  [[ "$output" == *"could not clone"* ]]
  [ ! -e "$TEST_ROOT/clone" ]
}
