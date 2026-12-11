#!/bin/bash
# Symlink the executables in bin/ into ~/.local/bin. Also run on its own by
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
  remove_stale_commands
  log_ok "commands: $linked linked, $skipped skipped"
  case ":$PATH:" in
    *":$BIN_DST:"*) ;;
    *) log_warn "$BIN_DST is not on PATH (the zsh config adds it)" ;;
  esac
}

# Links left behind by commands that were removed from bin/.
remove_stale_commands() {
  local dst target
  for dst in "$BIN_DST"/*; do
    [[ -L "$dst" && ! -e "$dst" ]] || continue
    target="$(readlink "$dst")"
    case "$target" in
      "$BIN_SRC"/*)
        log_info "removing link to a removed command: $(basename "$dst")"
        run_cmd rm -f "$dst"
        ;;
    esac
  done
}

step_main link_commands
