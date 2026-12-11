#!/bin/bash
# Symlink config/common/* (and config/macos/* on macOS) into $HOME with GNU
# Stow. Anything already in the way is moved to the run's backup directory
# first, so stow never stops on a conflict and nothing is deleted.

CONFIG_DIR="${CONFIG_DIR:-$DOTFILES_DIR/config}"
LINK_TARGET="${LINK_TARGET:-$HOME}"

# Directories that must be a single symlink to the repo, not a directory of
# file links. Karabiner replaces a symlinked karabiner.json with a real file
# when it saves, but leaves a symlinked directory alone.
FOLD_DIRS=".config/karabiner"

# Directories that must stay real so that several packages (and the apps
# themselves) can write into them.
REAL_DIRS=".config .claude .local/bin .local/state"

_REMOVED=''

# is_link_to TARGET SOURCE: TARGET already resolves to SOURCE.
is_link_to() {
  local a b
  a="$(resolve "$1" 2>/dev/null)" || return 1
  b="$(resolve "$2" 2>/dev/null)" || return 1
  [[ "$a" == "$b" ]]
}

# relink_if_absolute PATH: stow only owns relative links; an equivalent
# absolute link (made by hand or an older installer) is removed so that stow
# can recreate it instead of reporting a conflict.
relink_if_absolute() {
  if [[ -L "$1" && "$(readlink "$1")" == /* ]]; then
    case " $_REMOVED " in *" $1 "*) return 0 ;; esac
    _REMOVED="$_REMOVED $1"
    run_cmd rm "$1"
  fi
}

# clear_parents PKG REL: make sure every parent directory of REL in the
# target is either a real directory or a symlink into this package.
# Returns 0 when a parent is already a correct folded link (nothing to do).
clear_parents() {
  local pkg=$1 rel=$2 prefix='' part rest="$2"
  while [[ "$rest" == */* ]]; do
    part="${rest%%/*}"
    rest="${rest#*/}"
    prefix="${prefix:+$prefix/}$part"
    local t="$LINK_TARGET/$prefix"
    if [[ -L "$t" ]]; then
      if is_link_to "$t" "$pkg/$prefix"; then
        if [[ "$(readlink "$t")" == /* ]]; then
          # under --dry-run the link stays, so only report it once
          case " $_REMOVED " in *" $t "*) return 0 ;; esac
          _REMOVED="$_REMOVED $t"
          run_cmd rm "$t"
          return 1
        fi
        return 0
      fi
      backup_path "$t"
      return 1
    elif [[ -e "$t" && ! -d "$t" ]]; then
      backup_path "$t"
      return 1
    fi
  done
  return 1
}

# clear_conflicts PKG: move away whatever would make stow refuse PKG.
clear_conflicts() {
  local pkg=$1 d rel src t
  for d in $FOLD_DIRS; do
    [[ -d "$pkg/$d" ]] || continue
    t="$LINK_TARGET/$d"
    if [[ -L "$t" ]] && is_link_to "$t" "$pkg/$d"; then
      relink_if_absolute "$t"
    elif [[ -L "$t" || -e "$t" ]]; then
      backup_path "$t"
    fi
  done

  while IFS= read -r src; do
    rel="${src#"$pkg"/}"
    [[ "$(basename "$rel")" == .DS_Store ]] && continue
    clear_parents "$pkg" "$rel" && continue
    t="$LINK_TARGET/$rel"
    if [[ -L "$t" || -e "$t" ]]; then
      if [[ -L "$t" ]] && is_link_to "$t" "$src"; then
        relink_if_absolute "$t"
      elif is_link_to "$t" "$src"; then
        : # reached through a folded parent link
      else
        backup_path "$t"
      fi
    fi
  done < <(find "$pkg" \( -type f -o -type l \) | LC_ALL=C sort)
}

# verify_package PKG: every file of PKG is reachable from the target.
verify_package() {
  local pkg=$1 src rel bad=0
  [[ "$DRY_RUN" == 1 ]] && return 0
  while IFS= read -r src; do
    rel="${src#"$pkg"/}"
    [[ "$(basename "$rel")" == .DS_Store ]] && continue
    if ! is_link_to "$LINK_TARGET/$rel" "$src"; then
      log_error "not linked: ~/$rel"
      bad=1
    fi
  done < <(find "$pkg" \( -type f -o -type l \))
  return "$bad"
}

link_package() {
  local dir=$1 name=$2 pkg="$1/$2"
  [[ -d "$pkg" ]] || return 0
  clear_conflicts "$pkg"
  if ! run_cmd stow --restow --dir="$dir" --target="$LINK_TARGET" --ignore='\.DS_Store' "$name"; then
    log_error "stow failed for $name"
    return 1
  fi
  verify_package "$pkg" || return 1
  log_ok "linked $name"
}

# remove_dangling: drop broken symlinks into the repo left behind by
# packages that were renamed or deleted (e.g. ~/.config/fish).
remove_dangling() {
  local link dest root
  root="$(resolve "$DOTFILES_DIR")"
  while IFS= read -r link; do
    [[ -e "$link" ]] && continue
    dest="$(readlink "$link")"
    case "$dest" in
      /*) ;;
      *) dest="$(dirname "$link")/$dest" ;;
    esac
    case "$dest" in
      "$DOTFILES_DIR"/* | "$root"/* | *ghq/github.com/krzmknt/dotfiles/*)
        log_warn "removing dangling link $link -> $(readlink "$link")"
        run_cmd rm "$link"
        ;;
    esac
  done < <(find "$LINK_TARGET" "$LINK_TARGET/.config" "$LINK_TARGET/.claude" \
    -maxdepth 1 -type l 2>/dev/null)
}

link() {
  has stow || die "GNU Stow is not installed; run the packages step first (./install --only packages)"
  local d failed=''
  for d in $REAL_DIRS; do
    if [[ -L "$LINK_TARGET/$d" ]]; then
      backup_path "$LINK_TARGET/$d"
    fi
    run_cmd mkdir -p "$LINK_TARGET/$d"
  done

  local group name pkg
  for group in common $([[ "$OS" == macos ]] && echo macos); do
    [[ -d "$CONFIG_DIR/$group" ]] || continue
    for pkg in "$CONFIG_DIR/$group"/*/; do
      [[ -d "$pkg" ]] || continue
      name="$(basename "$pkg")"
      link_package "$CONFIG_DIR/$group" "$name" || failed="$failed $name"
    done
  done

  remove_dangling

  if [[ -n "$failed" ]]; then
    log_error "failed to link:$failed"
    return 1
  fi
}

step_main link
