#!/bin/bash
# Prerequisites: Xcode Command Line Tools, Homebrew and Rosetta on macOS;
# package index refresh on Linux. Later steps depend on this one.

HOMEBREW_INSTALL_URL="${HOMEBREW_INSTALL_URL:-https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh}"

ensure_clt() {
  if xcode-select -p >/dev/null 2>&1; then
    log_ok "Command Line Tools: $(xcode-select -p)"
    return 0
  fi
  # The bootstrap in ./install normally installs them; reaching this means
  # the repo was cloned some other way. The Homebrew installer installs them.
  log_warn "Command Line Tools are missing; the Homebrew installer will install them"
}

install_homebrew_script() {
  local script
  script="$(curl -fsSL "$HOMEBREW_INSTALL_URL")" || return 1
  NONINTERACTIVE=1 /bin/bash -c "$script"
}

ensure_homebrew() {
  if brew_prefix >/dev/null; then
    log_ok "Homebrew: $(brew_prefix)"
    return 0
  fi
  log_info "Installing Homebrew..."
  retry 3 install_homebrew_script || die "Homebrew installation failed"
  [[ "$DRY_RUN" == 1 ]] && return 0
  brew_prefix >/dev/null || die "Homebrew was installed but brew is not found"
  log_ok "Homebrew: $(brew_prefix)"
}

ensure_rosetta() {
  [[ "$(uname -m)" == arm64 ]] || return 0
  if /usr/bin/pgrep -q oahd 2>/dev/null || arch -x86_64 /usr/bin/true 2>/dev/null; then
    log_ok "Rosetta 2 is installed"
    return 0
  fi
  log_info "Installing Rosetta 2 (needed by some casks such as CrossOver)..."
  # Not fatal: only x86 apps need it.
  retry 2 sudo softwareupdate --install-rosetta --agree-to-license ||
    log_warn "Rosetta 2 installation failed; x86 apps will not start"
}

prerequisites() {
  case "$OS" in
    macos)
      ensure_clt
      ensure_homebrew
      ensure_rosetta
      ;;
    ubuntu)
      retry 3 sudo apt-get update
      ;;
    fedora | al2023)
      retry 3 sudo dnf makecache
      ;;
  esac
}

step_main prerequisites
