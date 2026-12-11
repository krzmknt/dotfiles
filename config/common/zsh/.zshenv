# Read by every zsh, before .zshrc.

# Debian/Ubuntu's /etc/zsh/zshrc runs compinit before ~/.zshrc does; .zshrc
# runs it itself, so skip the global one.
skip_global_compinit=1

# Vite+ bin (https://viteplus.dev), if installed
if [[ -f "$HOME/.vite-plus/env" ]]; then . "$HOME/.vite-plus/env"; fi
