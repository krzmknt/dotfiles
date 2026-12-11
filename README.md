# dotfiles

Dotfiles and an unattended installer for macOS, Ubuntu/Debian, Fedora/RHEL and
Amazon Linux 2023.

## Set up a new machine

```bash
bash -c "$(curl -fsSL https://raw.githubusercontent.com/krzmknt/dotfiles/main/install)"
```

`curl -fsSL ... | bash` works too, but the form above keeps prompts and `sudo`
attached to your terminal.

You are asked for your administrator password once; after that the run needs no
input. The installer:

1. installs the Xcode Command Line Tools on macOS (for `git`),
2. clones this repository to `~/ghq/github.com/krzmknt/dotfiles` and runs its
   `install`,
3. runs the steps below in order and prints a summary.

In an existing clone, run `./install` directly. Running it again is safe: it
only changes what is not already in place.

Before you start on macOS, sign in to the App Store if you want Xcode installed
(it comes from the App Store through `mas` and is about 15 GB).

## Steps

| Step            | What it does                                                                                     |
| --------------- | ------------------------------------------------------------------------------------------------ |
| `prerequisites` | Homebrew and Rosetta 2 (macOS), package index refresh (Linux). The run stops if this step fails. |
| `packages`      | `packages/Brewfile` (+ `Brewfile.local`), `apt-packages.txt` or `dnf-packages.txt`               |
| `link`          | Links `config/common/*` (and `config/macos/*` on macOS) into `$HOME` with GNU Stow               |
| `mise`          | Language runtimes from `~/.config/mise/config.toml`                                              |
| `tools`         | cargo crates (Linux only), global npm packages, Claude Code                                      |
| `bin`           | Links the commands in `bin/` into `~/.local/bin`                                                 |
| `claude`        | Adds the defaults in `templates/claude/settings.json` to `~/.claude/settings.json`               |
| `system`        | Opt-in. Services in `system/macos/*` (tmux socket watcher, Tailscale-only SSH)                   |

```bash
./install --list                 # list the steps
./install --dry-run              # show what would change, change nothing
./install --only link,bin        # run some steps
./install --skip mise,tools      # run all but some steps
./install --with-system          # include the opt-in system step
./install --update               # git pull --ff-only, then run
./install --help                 # all options and environment variables
```

## When something fails

- A failed step does not stop the others. The summary lists every step and
  prints the command that re-runs only the failed ones
  (`./install --only ...`). Only `prerequisites` stops the run.
- Each run is logged to `~/.local/state/dotfiles/install-<time>.log`.
- Files that are in the way of a link are moved, never deleted, to
  `~/.local/state/dotfiles/backup/<time>/`, keeping their path relative to
  `$HOME`.
- A lock (`~/.local/state/dotfiles/install.lock`) stops two runs at once. A lock
  left by a run that was killed is cleared automatically.
- Common causes:
  - `packages` fails on macOS: an app installed outside Homebrew is in the way,
    or the App Store is not signed in (Xcode). Fix it and run
    `./install --only packages`.
  - No network: the installer checks `github.com` before it starts.

## Per-machine files (not tracked)

| File                                              | Purpose                                                                                       |
| ------------------------------------------------- | --------------------------------------------------------------------------------------------- |
| `packages/Brewfile.local`                         | Extra Homebrew packages for this machine                                                      |
| `~/.zshrc.local`                                  | Extra shell settings for this machine                                                         |
| `config/common/wezterm/.config/wezterm/local.lua` | WezTerm overrides (opacity and so on)                                                         |
| `~/.claude/settings.json`                         | Claude Code writes this file itself. Shared defaults live in `templates/claude/settings.json` |

## Tests

```bash
brew install bats-core shellcheck
bats tests/install                                               # installer
PYTHONPATH=bin/lib python3 -m unittest discover -s tests/diag -t .  # diag
```

The installer tests run against a temporary `$HOME` and never touch your real
one. GitHub Actions runs them on macOS and Ubuntu, and does a full install in a
fresh Ubuntu runner.

## Layout

```
install              entry point (bootstrap, then run the steps)
lib/common.sh        logging, dry-run, retry, OS detection, backups
install.d/NN-*.sh    one file per step
packages/            Brewfile and the apt / dnf / cargo / npm lists
config/common/       stow packages for every OS
config/macos/        stow packages for macOS only
templates/claude/    default Claude Code settings
system/macos/        opt-in services (LaunchAgents, pf)
bin/                 commands linked into ~/.local/bin (see bin/README.md)
tests/               installer tests (bats) and diag tests (unittest)
```
