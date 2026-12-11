#!/bin/bash
# System packages: packages/Brewfile on macOS (plus an untracked
# packages/Brewfile.local for machine-specific extras), apt/dnf lists on Linux.

PACKAGES_DIR="$DOTFILES_DIR/packages"
XCODE_APP="${XCODE_APP:-/Applications/Xcode.app}"

# trust_taps FILE: Homebrew refuses formulae from third-party taps until they
# are trusted; a tap line in a Brewfile is that decision, so record it.
trust_taps() {
  local file=$1 tap
  brew trust --help >/dev/null 2>&1 || return 0 # older Homebrew: nothing to trust
  for tap in $(sed -n 's/^[[:space:]]*tap[[:space:]]*"\([^"]*\)".*/\1/p' "$file"); do
    run_cmd brew trust --tap "$tap" >/dev/null || log_warn "could not trust tap $tap"
  done
}

brew_bundle() {
  local file=$1
  [[ -f "$file" ]] || return 0
  trust_taps "$file"
  if brew bundle check --no-upgrade --file="$file" >/dev/null 2>&1; then
    log_ok "$(basename "$file"): everything is installed"
    return 0
  fi
  log_info "brew bundle --file=$file"
  # brew bundle keeps going past a failing entry and fails at the end, so a
  # single bad formula does not block the rest; retry once for network errors.
  retry 2 brew bundle --no-upgrade --file="$file"
}

# Once Xcode is installed (the Brewfile installs it from the App Store),
# Homebrew refuses to do anything until its license is accepted, and Xcode
# wants its first-launch components. Running ./install is taken as agreeing.
xcode_ready() {
  [[ -d "$XCODE_APP" ]] || return 0
  local dev="$XCODE_APP/Contents/Developer"
  if DEVELOPER_DIR="$dev" xcodebuild -license check >/dev/null 2>&1; then
    return 0
  fi
  log_info "accepting the Xcode license (needed by Homebrew once Xcode is installed)"
  run_cmd sudo env DEVELOPER_DIR="$dev" xcodebuild -license accept || {
    log_error "could not accept the Xcode license; run: sudo xcodebuild -license accept"
    return 1
  }
  run_cmd sudo env DEVELOPER_DIR="$dev" xcodebuild -runFirstLaunch ||
    log_warn "xcodebuild -runFirstLaunch failed; open Xcode once to finish its setup"
}

install_macos_packages() {
  has brew || die "brew not found; run the prerequisites step first (./install --only prerequisites)"
  local failed=0 file
  xcode_ready || return 1
  for file in "$PACKAGES_DIR/Brewfile" "$PACKAGES_DIR/Brewfile.local"; do
    brew_bundle "$file" || failed=1
    # Xcode may have just been installed by this Brewfile.
    xcode_ready || failed=1
  done
  if [[ "$failed" == 1 ]]; then
    log_error "some Homebrew packages failed; see the output above"
    return 1
  fi
}

# install_each INSTALLER LIST_FILE: install everything at once, and when that
# fails, one by one, so a single unavailable package is reported instead of
# blocking all the others.
install_each() {
  local installer=$1 file=$2 pkgs pkg missing=''
  pkgs="$(list_file "$file" | tr '\n' ' ')"
  [[ -n "${pkgs// /}" ]] || return 0
  # shellcheck disable=SC2086 # word splitting of the package list is intended
  if retry 2 $installer $pkgs; then
    return 0
  fi
  log_warn "bulk install failed; retrying package by package"
  for pkg in $pkgs; do
    $installer "$pkg" || missing="$missing $pkg"
  done
  if [[ -n "$missing" ]]; then
    log_error "could not install:$missing"
    return 1
  fi
}

packages() {
  case "$OS" in
    macos) install_macos_packages ;;
    ubuntu) install_each "sudo env DEBIAN_FRONTEND=noninteractive apt-get install -y" "$PACKAGES_DIR/apt-packages.txt" ;;
    fedora | al2023) install_each "sudo dnf install -y" "$PACKAGES_DIR/dnf-packages.txt" ;;
  esac
}

step_main packages
