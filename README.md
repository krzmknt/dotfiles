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
(it comes from the App Store through `mas` and is about 15 GB). Running the
installer accepts the Xcode license for you, because Homebrew refuses to work
until it is accepted.

## Steps

| Step            | What it does                                                                                     |
| --------------- | ------------------------------------------------------------------------------------------------ |
| `prerequisites` | Homebrew and Rosetta 2 (macOS), package index refresh (Linux). The run stops if this step fails. |
| `packages`      | `packages/Brewfile` (+ `Brewfile.local`), `apt-packages.txt` or `dnf-packages.txt`               |
| `link`          | Links `config/common/*` (and `config/macos/*` on macOS) into `$HOME` with GNU Stow               |
| `services`      | Starts yabai and skhd as login services (macOS); running ones are left alone                     |
| `mise`          | Language runtimes from `~/.config/mise/config.toml`                                              |
| `tools`         | cargo crates (Linux only), global npm packages, Claude Code                                      |
| `bin`           | Links the commands in `bin/` into `~/.local/bin`                                                 |
| `claude`        | Adds the defaults in `templates/claude/settings.json` to `~/.claude/settings.json`               |
| `system`        | Opt-in. Services in `system/macos/*` (tmux socket watcher, Tailscale-only SSH)                   |
| `chokepoint`    | Opt-in. Machine monitoring ([chokepoint](#chokepoint-monitoring), private repo): hub and/or agent |

```bash
./install --list                 # list the steps
./install --dry-run              # show what would change, change nothing
./install --only link,bin        # run some steps
./install --skip mise,tools      # run all but some steps
./install --with system          # include an opt-in step (system, chokepoint)
./install --update               # git pull --ff-only, then run
./install --help                 # all options and environment variables
```

## chokepoint (monitoring)

[chokepoint](https://github.com/krzmknt/chokepoint) is a private repository, so
log in to GitHub first. Then describe this machine's role in
`~/.config/chokepoint/install.env` (not tracked, `chmod 600`) and run the step:

```bash
gh auth login
./install --with chokepoint          # or --only chokepoint on a machine that is already set up
```

| `CHOKEPOINT_ROLE` | What runs here                                                                                                                                                       |
| ----------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `hub`             | The hub (Docker: Prometheus, Loki, Grafana) and an agent that sends to it. Set `CHOKEPOINT_HUB_BACKUP` to a file from `hub/backup.sh` to bring over an old hub's data |
| `agent`           | An agent that sends to `CHOKEPOINT_HUB_URL`, with `CHOKEPOINT_PASSWORD` and `CHOKEPOINT_GRAFANA_TOKEN` from the hub's `hub/.env`                                    |

Without the file, the step prints a template. On a machine that already has
the agent it re-applies the previous settings. The hub machine should stay
awake (`awake on`), log in automatically, start Docker Desktop at login and be
on Tailscale; agents reach it at `http://<its Tailscale name>:9000`.

## After the first run

Some things macOS only allows by hand:

- Privacy & Security > Accessibility: yabai, skhd, Karabiner-Elements,
  Logi Options+, Typeless. Karabiner also asks for Input Monitoring and to
  allow its driver extension.
- Sign in to Tailscale and start Docker Desktop once.
- `gh auth login`, AWS credentials and SSH keys are not part of this repo.

## Updating

Config files are symlinks into this repository, so `git pull` alone updates
them. Running apps pick the change up as follows:

| Config                   | After `git pull`                 |
| ------------------------ | -------------------------------- |
| zsh                      | open a new shell (`exec zsh -l`) |
| WezTerm, Karabiner, skhd | reloaded automatically           |
| tmux                     | `tmux source ~/.tmux.conf`       |
| yabai                    | `yabai --restart-service`        |
| Neovim                   | restart Neovim                   |

New packages, new runtimes, new commands in `bin/` or a new config package need
the installer:

```bash
~/ghq/github.com/krzmknt/dotfiles/install --update   # pull, then install what is missing
```

The installer is idempotent: it skips what is already in place, so running it
again is always safe. Runtimes set to `latest` are installed once; upgrade them
with `mise upgrade`.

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
bats tests/install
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
tests/install/       installer tests (bats)
```
