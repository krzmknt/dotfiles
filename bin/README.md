# bin/

Shell-agnostic utility scripts.

## Design Philosophy

1. **Shell-agnostic**: Callable from any shell (each script is a standalone bash or Python program)
2. **Single responsibility**: One script = one function
3. **Self-explaining**: Every command answers `--help` and names any missing dependency
4. **Self-contained**: Minimal external dependencies

## PATH Setup

Commands are symlinked into `~/.local/bin` by `install.d/60-bin.sh`.
The repository holds the real files; only symlinks are installed.

To re-link without running the full installer:

```bash
dotfiles-link        # link
dotfiles-link -n     # only show what would change
```

Ensure `~/.local/bin` is on your PATH.

## Commands

| Command         | Description                          |
| --------------- | ------------------------------------- |
| `awake`         | Keep the Mac running with the lid closed |
| `config`        | Open dotfiles config and reload      |
| `diag`          | Diagnose mac performance degradation |
| `dvpn`          | Desktop VPN via CrossOver, viewed in Windows App |
| `dotfiles-link` | Re-link bin/ commands to ~/.local/bin |

## Examples

```bash
config nvim      # Open nvim config
config zsh       # Open zsh config
config karabiner # Open karabiner config
config --help    # List the available configs
```

```bash
diag             # Run a full diagnosis and open the report
diag --show      # Reopen the cached report without re-running
diag --tty       # Print a summary to the terminal
```
