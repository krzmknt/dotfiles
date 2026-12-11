#!/bin/bash
# Tools outside the system package manager: cargo crates on Linux (macOS
# gets them from the Brewfile), global npm packages and Claude Code.

PACKAGES_DIR="$DOTFILES_DIR/packages"
CLAUDE_INSTALL_URL="${CLAUDE_INSTALL_URL:-https://claude.ai/install.sh}"

# Lines are "crate" or "crate:command" when the binary has another name.
install_cargo_packages() {
  [[ "$OS" == macos ]] && return 0
  if ! has cargo; then
    log_warn "cargo not found (rust is installed by the mise step); skipping crates"
    return 1
  fi
  local line crate cmd missing=''
  while IFS= read -r line; do
    crate="${line%%:*}"
    cmd="${line#*:}"
    if has "$cmd"; then
      log_ok "$crate: already installed"
      continue
    fi
    retry 2 cargo install --locked "$crate" || missing="$missing $crate"
  done < <(list_file "$PACKAGES_DIR/cargo-packages.txt")
  if [[ -n "$missing" ]]; then
    log_error "cargo install failed:$missing"
    return 1
  fi
}

install_npm_packages() {
  if ! has npm; then
    log_warn "npm not found (node is installed by the mise step); skipping npm packages"
    return 1
  fi
  local line pkg cmd missing=''
  while IFS= read -r line; do
    pkg="${line%%:*}"
    cmd="${line#*:}"
    if has "$cmd"; then
      log_ok "$pkg: already installed"
      continue
    fi
    retry 2 npm install -g "$pkg" || missing="$missing $pkg"
  done < <(list_file "$PACKAGES_DIR/npm-packages.txt")
  if [[ -n "$missing" ]]; then
    log_error "npm install failed:$missing"
    return 1
  fi
}

install_claude_code_script() {
  local script
  script="$(curl -fsSL "$CLAUDE_INSTALL_URL")" || return 1
  bash -c "$script"
}

install_claude_code() {
  if has claude; then
    log_ok "Claude Code: already installed"
    return 0
  fi
  log_info "Installing Claude Code..."
  retry 3 install_claude_code_script
}

tools() {
  local failed=''
  install_cargo_packages || failed="$failed cargo"
  install_npm_packages || failed="$failed npm"
  install_claude_code || failed="$failed claude-code"
  if [[ -n "$failed" ]]; then
    log_error "failed:$failed"
    return 1
  fi
}

step_main tools
