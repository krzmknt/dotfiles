# dotfiles

macOS, Ubuntu/Debian, Fedora/RHEL, Amazon Linux 2023 向けの dotfiles。

## 新しいマシンで

```bash
bash -c "$(curl -fsSL https://raw.githubusercontent.com/krzmknt/dotfiles/main/install)"
```

`curl ... | bash` でも動くが、上の形の方がプロンプトや sudo が素直に動く。

最初に一度だけ管理者パスワードを聞かれ、あとは放置でよい。やること:

1. Xcode Command Line Tools を入れる（macOS、git のため）
2. `~/ghq/github.com/krzmknt/dotfiles` に clone して、その `install` を実行する
3. 下の各ステップを順に実行する

clone 済みなら `./install` を直接実行する。何度実行しても同じ状態になる。

## ステップ

| step            | 内容                                                                    |
| --------------- | ----------------------------------------------------------------------- |
| `prerequisites` | Homebrew と Rosetta 2（macOS）/ パッケージ索引の更新（Linux）。失敗したら中断 |
| `packages`      | `packages/Brewfile`（+ `Brewfile.local`）/ `apt-packages.txt` / `dnf-packages.txt` |
| `link`          | `config/common/*` と `config/macos/*` を GNU Stow で `$HOME` にリンク     |
| `mise`          | `~/.config/mise/config.toml` のランタイム                               |
| `tools`         | cargo（Linux のみ）、npm グローバル、Claude Code                        |
| `bin`           | `bin/` のコマンドを `~/.local/bin` にリンク                             |
| `claude`        | `~/.claude/settings.json` にテンプレートの既定値を足す                  |
| `system`        | opt-in。`system/macos/*`（tmux socket 監視、Tailscale 限定 SSH）        |

```bash
./install --list                 # ステップ一覧
./install --dry-run              # 何が変わるかだけ表示
./install --only link,bin        # 一部だけ
./install --skip mise,tools      # 一部を除く
./install --with-system          # system ステップも
./install --update               # git pull --ff-only してから実行
```

## 失敗したとき

- 1 つのステップが失敗しても残りは続行し、最後に一覧と再実行コマンド（`./install --only ...`）を出す。`prerequisites` だけは失敗したら中断する。
- ログは `~/.local/state/dotfiles/install-*.log`。
- リンク先に既にあったファイルは消さずに `~/.local/state/dotfiles/backup/<日時>/` へ移す。
- 同時に 2 つ走らないようロックする（`~/.local/state/dotfiles/install.lock`）。

## マシンごとの設定（git 管理外）

| ファイル                                             | 用途                                   |
| ---------------------------------------------------- | -------------------------------------- |
| `packages/Brewfile.local`                            | そのマシンだけで入れるアプリ           |
| `~/.zshrc.local`                                     | そのマシンだけのシェル設定             |
| `config/common/wezterm/.config/wezterm/local.lua`    | WezTerm の透過など                     |
| `~/.claude/settings.json`                            | Claude Code が書き込む実ファイル。共通の既定値は `templates/claude/settings.json` |

## テスト

```bash
brew install bats-core shellcheck   # Brewfile に含まれている
bats tests/install
```

`$HOME` を一時ディレクトリに差し替えて実行するので、実環境には触れない。GitHub Actions では macOS / Ubuntu でテストし、Ubuntu では実際にインストールまで通す。

## 構成

```
install              エントリポイント（bootstrap + ステップ実行）
lib/common.sh        ログ、dry-run、retry、OS 判定、バックアップなど
install.d/NN-*.sh    各ステップ
packages/            Brewfile と apt / dnf / cargo / npm のリスト
config/common/       全 OS 共通の stow パッケージ
config/macos/        macOS 専用の stow パッケージ
templates/claude/    Claude Code 設定の既定値
system/macos/        opt-in のサービス（LaunchAgent / pf）
bin/                 ~/.local/bin に入るコマンド
tests/install/       インストーラのテスト（bats）
```
