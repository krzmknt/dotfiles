#!/bin/bash
# Language runtimes with mise, from ~/.config/mise/config.toml (linked by the
# link step, which therefore has to run first).

MISE_CONFIG="${MISE_CONFIG:-$HOME/.config/mise/config.toml}"

install_mise_script() {
  local script
  script="$(curl -fsSL https://mise.run)" || return 1
  sh -c "$script"
}

mise_step() {
  if ! has mise; then
    if [[ "$OS" == macos ]] && has brew; then
      retry 2 brew install mise
    else
      log_info "Installing mise..."
      retry 3 install_mise_script
    fi
    setup_path
  fi
  if [[ "$DRY_RUN" != 1 ]]; then
    has mise || die "mise is not on PATH after installation"
  fi

  if [[ ! -f "$MISE_CONFIG" ]]; then
    die "$MISE_CONFIG not found; run the link step first (./install --only link)"
  fi
  run_cmd mise trust --yes "$MISE_CONFIG"
  log_info "mise install (this can take a while on a new machine)"
  retry 2 mise install --yes
  [[ "$DRY_RUN" == 1 ]] || mise ls --current
}

step_main mise_step
