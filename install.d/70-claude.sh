#!/bin/bash
# Claude Code settings. ~/.claude/settings.json is a real, per-machine file:
# Claude Code writes permissions and other state into it, so it is not kept
# in git. templates/claude/settings.json holds the shared defaults and is
# merged underneath: keys already in the local file win, missing ones are
# added.

CLAUDE_TEMPLATE="${CLAUDE_TEMPLATE:-$DOTFILES_DIR/templates/claude/settings.json}"
CLAUDE_SETTINGS="${CLAUDE_SETTINGS:-$HOME/.claude/settings.json}"

claude_settings() {
  has jq || die "jq is required"
  jq empty "$CLAUDE_TEMPLATE" 2>/dev/null || die "invalid JSON: $CLAUDE_TEMPLATE"
  run_cmd mkdir -p "$(dirname "$CLAUDE_SETTINGS")"

  # Older versions of this repo linked the file into git: keep its content
  # but turn it into a local file.
  if [[ -L "$CLAUDE_SETTINGS" ]]; then
    if [[ -f "$CLAUDE_SETTINGS" ]]; then
      log_info "converting linked $CLAUDE_SETTINGS into a local file"
      local content
      content="$(cat "$CLAUDE_SETTINGS")"
      run_cmd rm "$CLAUDE_SETTINGS"
      if [[ "$DRY_RUN" != 1 ]]; then
        printf '%s\n' "$content" >"$CLAUDE_SETTINGS"
      fi
    else
      log_warn "removing dangling link $CLAUDE_SETTINGS"
      run_cmd rm "$CLAUDE_SETTINGS"
    fi
  fi

  if [[ ! -e "$CLAUDE_SETTINGS" ]]; then
    run_cmd cp "$CLAUDE_TEMPLATE" "$CLAUDE_SETTINGS"
    log_ok "created $CLAUDE_SETTINGS from the template"
    return 0
  fi

  if ! jq empty "$CLAUDE_SETTINGS" 2>/dev/null; then
    log_error "$CLAUDE_SETTINGS is not valid JSON; leaving it untouched"
    return 1
  fi

  local merged
  merged="$(jq -S -s '.[0] * .[1]' "$CLAUDE_TEMPLATE" "$CLAUDE_SETTINGS")" ||
    die "could not merge $CLAUDE_TEMPLATE into $CLAUDE_SETTINGS"
  if [[ "$merged" == "$(jq -S . "$CLAUDE_SETTINGS")" ]]; then
    log_ok "$CLAUDE_SETTINGS already has every template key"
    return 0
  fi
  backup_path "$CLAUDE_SETTINGS"
  if [[ "$DRY_RUN" != 1 ]]; then
    printf '%s\n' "$merged" >"$CLAUDE_SETTINGS.tmp" && mv "$CLAUDE_SETTINGS.tmp" "$CLAUDE_SETTINGS"
  fi
  log_ok "added missing template keys to $CLAUDE_SETTINGS"
}

step_main claude_settings
