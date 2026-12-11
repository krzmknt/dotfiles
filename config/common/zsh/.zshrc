# ===========================
# General
# ---------------------------
export LANG=en_US.UTF-8
export EDITOR=nvim

# tmux sockets live outside /tmp, where a deleted socket orphans the server
export TMUX_TMPDIR="$HOME/.local/state/tmux"
[[ -d $TMUX_TMPDIR ]] || mkdir -p -m 700 "$TMUX_TMPDIR"

# PATH (Homebrew on Apple silicon, Intel and Linux; then user commands)
for _brew in /opt/homebrew/bin/brew /usr/local/bin/brew /home/linuxbrew/.linuxbrew/bin/brew; do
  if [[ -x $_brew ]]; then
    eval "$($_brew shellenv)"
    break
  fi
done
unset _brew
typeset -U path  # drop duplicate PATH entries
path=("$HOME/.local/bin" $path)

# API Keys
[[ -f ~/keys/openai ]] && source ~/keys/openai
[[ -f ~/keys/anthropic ]] && source ~/keys/anthropic

# ===========================
# Prompt
# ---------------------------
# Enable colors in prompt
autoload -U colors && colors
setopt PROMPT_SUBST

# Short path: relative from git root (in repo) or absolute (outside repo)
# Each directory component is truncated to max 3 characters
_short_path() {
  local git_root
  git_root=$(git rev-parse --show-toplevel 2>/dev/null)

  local path
  if [[ -n "$git_root" ]]; then
    path=${PWD#$git_root}
    path=${path#/}
  else
    path=$PWD
  fi

  if [[ -z "$path" ]]; then
    echo ""
    return
  fi

  local -a parts
  parts=(${(s:/:)path})
  local result="" part
  for part in "${parts[@]}"; do
    [[ -n "$result" ]] && result="$result/"
    result="$result${part:0:3}"
  done

  # Preserve leading / for absolute paths
  if [[ "$path" == /* ]]; then
    echo "/$result"
  else
    echo "$result"
  fi
}

# Simple prompt with yellow arrow (matching fish)
# Using 256-color yellow (178) which is close to #e2b86b
# Nerd Font chevron right (U+F054)
# Prefixed with the short host name in gray, to tell machines apart over ssh
PROMPT=$'%F{245}%m%f %F{178}$(_short_path) \uf054 %f'

# Right prompt with AWS_PROFILE (matching fish)
RPROMPT='%F{178}${AWS_PROFILE:+[$AWS_PROFILE]}%f'

# ===========================
# Aliases
# ---------------------------
(( $+commands[bat] )) && alias cat="bat"
alias dcu="dc up --build -d"
(( $+commands[colordiff] )) && alias diff="colordiff"
if (( $+commands[eza] )); then
  alias l="eza -abBhHilS --git --icons"
else
  alias l="ls -lahF"
fi
alias v="nvim"

# ===========================
# Functions
# ---------------------------

# tmux session management
tm() {
  if [[ -n "$1" ]]; then
    tmux attach-session -t "$1" || tmux new-session -s "$1"
  else
    tmux attach-session || tmux new-session
  fi
}

# Docker functions
dockerun() {
  local name=$1
  local image=$2
  local host="$name.docker"
  docker container stop $name > /dev/null 2>&1
  docker container rm $name > /dev/null 2>&1
  docker run --name $name --hostname $host -p 8080:8080 -it $image
}

dockerm() {
  local name=$1
  docker container stop $name > /dev/null 2>&1
  docker container rm $name > /dev/null 2>&1
}

# Clear screen and scrollback
cls() {
  clear
  if [[ -n "$TMUX" ]]; then
    tmux clear-history
  fi
  printf '\e]50;ClearScrollback\a'
}

# ===========================
# Cursor
# ---------------------------
# Bar cursor (like fish)
# 1=block blink, 2=block, 3=underline blink, 4=underline, 5=bar blink, 6=bar
echo -ne '\e[6 q'  # Set cursor to bar on startup

# ===========================
# Key Bindings
# ---------------------------
bindkey -e  # Emacs key bindings

# Alt + u - go up directory
up_directory() {
  cd ..
  zle reset-prompt
}
zle -N up_directory
bindkey '\eu' up_directory

# ===========================
# mise
# ---------------------------
if (( $+commands[mise] )); then
  eval "$(mise activate zsh)"
fi

# ===========================
# direnv
# ---------------------------
if (( $+commands[direnv] )); then
  eval "$(direnv hook zsh)"
fi

# ===========================
# ghq + fzf
# ---------------------------
# macOS text-field keys for the fzf query (fzf maps ctrl-k to "up" and
# ctrl-d to "delete or quit" by default)
FZF_MACOS_EDIT_KEYS='ctrl-a:beginning-of-line,ctrl-e:end-of-line,ctrl-b:backward-char,ctrl-f:forward-char,ctrl-h:backward-delete-char,ctrl-d:delete-char,ctrl-k:kill-line,ctrl-p:up,ctrl-n:down'

ghq_fzf_repo() {
  local root=$(ghq root)
  local selected_repository=$(ghq list -p \
    | xargs -P 8 -I{} bash -c 'echo "$(git -C "$1" log -1 --format="%ct" 2>/dev/null || echo 0) $1"' _ {} \
    | sort -rn \
    | sed "s|^[0-9]* $root/||" \
    | fzf \
    --prompt="repositories > " \
    --bind="$FZF_MACOS_EDIT_KEYS" \
    --preview="eza -la --icons --git $root/{}" \
    --preview-window=right:50%)
  if [[ -n "$selected_repository" ]]; then
    cd "$(ghq root)/$selected_repository"
    echo "$selected_repository"
    zle reset-prompt
  fi
}
zle -N ghq_fzf_repo
bindkey '^g' ghq_fzf_repo

# ===========================
# History
# ---------------------------
HISTFILE=~/.zsh_history
HISTSIZE=10000
SAVEHIST=10000
setopt SHARE_HISTORY
setopt HIST_IGNORE_DUPS
setopt HIST_IGNORE_SPACE

# ===========================
# Completion
# ---------------------------
# -i: skip insecure (group-writable) completion dirs instead of prompting
autoload -Uz compinit && compinit -i
zstyle ':completion:*' menu select
zstyle ':completion:*' matcher-list 'm:{a-zA-Z}={A-Za-z}'

# ===========================
# Fish-like features (plugins)
# ---------------------------
# zsh-syntax-highlighting: colors for commands (blue=valid, red=invalid)
# zsh-autosuggestions: gray completion candidates

# Plugin locations: Homebrew, then distro packages (apt/dnf)
_zsh_plugin() {
  local dir
  for dir in "${HOMEBREW_PREFIX:-/opt/homebrew}/share" /usr/share /usr/share/zsh/plugins; do
    if [[ -f "$dir/$1/$1.zsh" ]]; then
      echo "$dir/$1/$1.zsh"
      return 0
    fi
  done
  return 1
}

# Syntax highlighting (must be loaded before autosuggestions)
if _zsh_hl=$(_zsh_plugin zsh-syntax-highlighting); then
  source "$_zsh_hl"
  # Colors similar to fish
  ZSH_HIGHLIGHT_STYLES[command]='fg=#4fa6ed'           # blue for valid commands
  ZSH_HIGHLIGHT_STYLES[builtin]='fg=#4fa6ed'           # blue for builtins
  ZSH_HIGHLIGHT_STYLES[alias]='fg=#4fa6ed'             # blue for aliases
  ZSH_HIGHLIGHT_STYLES[function]='fg=#4fa6ed'          # blue for functions
  ZSH_HIGHLIGHT_STYLES[unknown-token]='fg=#e55561'     # red for invalid
  ZSH_HIGHLIGHT_STYLES[path]='fg=white,underline'      # paths
  ZSH_HIGHLIGHT_STYLES[single-quoted-argument]='fg=#8ebd6b'  # green for strings
  ZSH_HIGHLIGHT_STYLES[double-quoted-argument]='fg=#8ebd6b'  # green for strings
fi

# Autosuggestions (gray completion like fish)
if _zsh_as=$(_zsh_plugin zsh-autosuggestions); then
  source "$_zsh_as"
  ZSH_AUTOSUGGEST_HIGHLIGHT_STYLE='fg=#7a818e'  # gray color
  ZSH_AUTOSUGGEST_STRATEGY=(history completion)
  # Right arrow to accept suggestion character by character
  bindkey '^[[C' forward-char              # Right arrow: accept one character
  bindkey '^[OC' forward-char              # Right arrow (alternate)
fi

unset _zsh_hl _zsh_as
unfunction _zsh_plugin

# Accept full autosuggestion with End key or Ctrl+E
(( $+widgets[autosuggest-accept] )) && bindkey '^E' autosuggest-accept

# ===========================
# Startup
# ---------------------------
[[ -o interactive ]] && { l; pwd; }


# >>> aws-profile-selector start >>>
awsps() {
  if (( ! $+commands[aws-profile-selector] )); then
    echo "awsps: aws-profile-selector is not installed (./install --only tools, or: npm install -g aws-profile-selector)" >&2
    return 1
  fi
  local tmp prof
  tmp=$(mktemp)
  aws-profile-selector "$@" --out "$tmp" || { rm -f "$tmp"; return; }
  prof=$(<"$tmp"); rm -f "$tmp"
  [ -z "$prof" ] && return
  export AWS_PROFILE="$prof"
  echo "AWS_PROFILE=$AWS_PROFILE"
}
bindkey -s '\ew' 'awsps
'
# <<< aws-profile-selector end <<<



# pnpm
if [[ $OSTYPE == darwin* ]]; then
  export PNPM_HOME="$HOME/Library/pnpm"
else
  export PNPM_HOME="$HOME/.local/share/pnpm"
fi
case ":$PATH:" in
  *":$PNPM_HOME:"*) ;;
  *) export PATH="$PNPM_HOME:$PATH" ;;
esac
# pnpm end

# Vite+ bin (https://viteplus.dev)
[[ -f "$HOME/.vite-plus/env" ]] && . "$HOME/.vite-plus/env"

# Machine-specific settings (not tracked)
[[ -f ~/.zshrc.local ]] && source ~/.zshrc.local
