#!/bin/bash
# bin/ 直下の実行可能ファイルを ~/.local/bin へ symlink する

set -euo pipefail

DOTFILES_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BIN_SRC="$DOTFILES_DIR/bin"
BIN_DST="$HOME/.local/bin"

link_commands() {
  echo "Linking commands to $BIN_DST..."
  mkdir -p "$BIN_DST"

  local linked=0 skipped=0

  for src in "$BIN_SRC"/*; do
    # ディレクトリ (lib/) と非実行ファイル (README.md) は対象外
    [[ -f "$src" && -x "$src" ]] || continue

    local name dst
    name="$(basename "$src")"
    dst="$BIN_DST/$name"

    if [[ -L "$dst" ]]; then
      if [[ "$(readlink "$dst")" == "$src" ]]; then
        continue  # 既に正しくリンク済み
      fi
      echo "  Replacing symlink: $name"
      ln -sfn "$src" "$dst"
      linked=$((linked + 1))
    elif [[ -e "$dst" ]]; then
      # 実体ファイルは上書きしない (他ツールを壊さない)
      echo "  Warning: $dst is a real file. Skipping." >&2
      skipped=$((skipped + 1))
    else
      ln -s "$src" "$dst"
      echo "  Linked: $name"
      linked=$((linked + 1))
    fi
  done

  echo "Commands linked. ($linked linked, $skipped skipped)"

  case ":$PATH:" in
    *":$BIN_DST:"*) ;;
    *) echo "  Note: $BIN_DST is not in PATH. Add it to your shell config." >&2 ;;
  esac
}

link_commands
