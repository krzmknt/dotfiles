#!/bin/bash
# Dotfiles symlinking with stow

set -e

DOTFILES_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CONFIG_DIR="$DOTFILES_DIR/config"

link_config() {
  local source_dir="$1"
  local name="$2"

  if [[ ! -d "$source_dir/$name" ]]; then
    echo "Warning: $source_dir/$name not found. Skipping."
    return 0
  fi

  echo "Linking $name..."
  stow -v -d "$source_dir" -t ~ "$name"
}

link_configs() {
  echo "Linking dotfiles..."

  # Common configs (all platforms)
  if [[ -d "$CONFIG_DIR/common" ]]; then
    for dir in "$CONFIG_DIR/common"/*/; do
      name=$(basename "$dir")
      link_config "$CONFIG_DIR/common" "$name"
    done
  fi

  # macOS-specific configs
  if [[ "$OS" == "macos" && -d "$CONFIG_DIR/macos" ]]; then
    for dir in "$CONFIG_DIR/macos"/*/; do
      name=$(basename "$dir")
      link_config "$CONFIG_DIR/macos" "$name"
    done
  fi

  echo "Dotfiles linked."
}

link_configs
