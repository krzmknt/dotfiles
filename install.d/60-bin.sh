#!/bin/bash
# Symlink the executables in bin/ into ~/.local/bin. Also run_cmd on its own by
# bin/dotfiles-link.

BIN_SRC="${BIN_SRC:-$DOTFILES_DIR/bin}"
BIN_DST="${BIN_DST:-$HOME/.local/bin}"

link_commands() {
  run_cmd mkdir -p "$BIN_DST"
  local src name dst linked=0 skipped=0
  for src in "$BIN_SRC"/*; do
    # lib/ and README.md are not commands
    [[ -f "$src" && -x "$src" ]] || continue
    name="$(basename "$src")"
    dst="$BIN_DST/$name"
    if [[ -L "$dst" ]]; then
      [[ "$(readlink "$dst")" == "$src" ]] && continue
      log_info "replacing link: $name ($(readlink "$dst"))"
      run_cmd ln -sfn "$src" "$dst"
      linked=$((linked + 1))
    elif [[ -e "$dst" ]]; then
      # A real file belongs to some other tool; do not overwrite it.
      log_warn "$dst is a real file; not replacing it"
      skipped=$((skipped + 1))
    else
      run_cmd ln -s "$src" "$dst"
      log_ok "linked $name"
      linked=$((linked + 1))
    fi
  done
  log_ok "commands: $linked linked, $skipped skipped"
  case ":$PATH:" in
    *":$BIN_DST:"*) ;;
    *) log_warn "$BIN_DST is not on PATH (the zsh config adds it)" ;;
  esac
}

step_main link_commands
