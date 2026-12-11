#!/bin/bash
# Opt-in (./install --with-system): machine services from system/<os>/*.
#   tmux-socket-watch    LaunchAgent that records who deletes the tmux socket
#   ssh-tailscale-only   pf rules: accept SSH only from Tailscale (needs sudo)

SYSTEM_DIR="$DOTFILES_DIR/system"

system_step() {
  if [[ "$OS" != macos ]]; then
    log_info "nothing to do on $OS"
    return 0
  fi
  local failed=''

  run_cmd bash "$SYSTEM_DIR/macos/tmux-socket-watch/install.sh" || failed="$failed tmux-socket-watch"

  # Without Tailscale this would lock SSH out entirely.
  if [[ -d /Applications/Tailscale.app ]] || has tailscale; then
    run_cmd sudo bash "$SYSTEM_DIR/macos/ssh-tailscale-only/install.sh" || failed="$failed ssh-tailscale-only"
  else
    log_warn "Tailscale is not installed; skipping ssh-tailscale-only"
  fi

  if [[ -n "$failed" ]]; then
    log_error "failed:$failed"
    return 1
  fi
}

step_main system_step
