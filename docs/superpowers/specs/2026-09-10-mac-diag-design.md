# mac 性能劣化診断 CLI (diag) 設計

作成日: 2026-09-10
Mica タスク: `172s0jy1wr`

## 目的

mac の性能劣化要因を総合的に診断し、「何が原因か」がブラウザで一目瞭然になるレポートを生成する CLI を作る。

利用者は診断結果を読んで原因を推理するのではなく、レポート冒頭の所見を読むだけで対処に進めること。

## CLI インターフェース

```
diag              新規診断 → HTML 生成 → ブラウザで開く
diag --show       再診断せずキャッシュの HTML を開く
diag --json       診断して JSON を stdout へ出力 (ブラウザを開かない)
diag --tty        診断してターミナルに要約を出力 (ブラウザを開かない)
diag --help       ヘルプ
```

`--show` はキャッシュが存在しない場合、その旨を伝えて終了する (勝手に新規診断はしない)。

`--tty` は `Finding` リストの上位のみをテキストで出力する。将来 `syscheck` を統合する場合の受け皿を兼ねるが、今回のスコープでは最小実装 (重大度順に所見のタイトルと対処コマンドを列挙するだけ) とし、`syscheck` の watch モード相当は作らない。

## ディレクトリ構成

```
dotfiles/
├── bin/
│   ├── config                    # 既存
│   ├── diag                      # エントリポイント (bash, 薄いラッパー)
│   ├── dotfiles-link             # 手動再リンク用コマンド
│   └── lib/
│       └── diag/
│           ├── __main__.py       # 引数解析、フェーズ実行、ウォッチドッグ
│           ├── budget.py         # 時間予算管理
│           ├── runner.py         # subprocess 実行の共通ラッパー
│           ├── collectors/
│           │   ├── cpu.py
│           │   ├── memory.py
│           │   ├── storage.py
│           │   ├── thermal.py
│           │   └── agents.py
│           ├── analyzer.py       # 閾値判定 → Finding 生成
│           ├── report.py         # HTML 生成
│           └── cache.py          # ~/.cache/diag/ 管理
└── install.d/
    └── 60-bin.sh                 # bin/ 直下を ~/.local/bin へ symlink
```

`bin/lib/` を掘る理由: `bin/` 直下に python モジュールを置くと、それらが PATH 上のコマンドとして見えてしまう。symlink 対象は `bin/` 直下の実行可能ファイルのみに限定する。

## デプロイ方式

実体はリポジトリ内に置き、`~/.local/bin` へ **symlink** を張る (コピーではない)。symlink なので git 管理下で編集でき、`git pull` の内容が即反映される。

デプロイ手段は 2 つ:

1. `install.d/60-bin.sh` — `./install` 実行時に自動で走る
2. `bin/dotfiles-link` — `install` 全体を流さずコマンドだけ再リンクしたいとき

`install.d/50-stow.sh` の `setup_bin_path()` は削除する。PATH は `~/.local/bin` に一本化し、二重管理をなくす。

### symlink 時のガード

`~/.local/bin` には既存の実体ファイル (`syscheck`, `mise` 等) がある。60-bin.sh は以下を守る:

- リンク先が存在しない → 作成
- リンク先が既に同一ターゲットへの symlink → 何もしない (冪等)
- リンク先が**実体ファイル** → 上書きせず警告して継続 (他ツールの破壊を防ぐ)
- リンク先が別ターゲットへの symlink → 警告して上書き

## 時間予算

全体上限 **600 秒**。超過は異常とみなす。

| フェーズ | 予算 | 内容 |
|---|---|---|
| 1. 即時収集 | 10s | `df`, `vm_stat`, `pmset`, `launchctl`, `sysctl`, `uptime` |
| 2. CPU サンプリング | 60s | `top -l N` による実 CPU 平均 |
| 3. プロセススタック | 50s | `sample` 上位 5 プロセス × 10s |
| 4. I/O・ネットワーク実測 | 60s | `fs_usage`, `nettop` |
| 5. ストレージ走査 | 300s | `du` によるホーム全体走査 |
| 予備 | 120s | 各フェーズの超過吸収 |

`ps %cpu` は**起動以来の平均値**であり瞬間的な暴走を捉えられないため、CPU 判定には使わない。`top -l N` の実測値を使う。

### ウォッチドッグ

全体で 600s を超えた時点で打ち切る。その場合レポート冒頭に最上位の所見として次を表示する:

> 計測自体が 600 秒を超えました。これ自体がシステム異常の兆候です。

停止フェーズを記録し、切り分け材料として提示する:

- `du` が返らない → ディスク I/O 異常の疑い
- `launchctl` が返らない → launchd の不調の疑い

各フェーズ個別にもタイムアウトを設け、1 フェーズの停止が全体を巻き込まないようにする。部分結果は「計測打ち切り」と明示した上でレポートに含める。

### 進捗表示

10 分間ターミナルが黙るのを避けるため、各フェーズの進捗を stderr に出力する。

```
[1/5] 即時収集... 2s
[2/5] CPU サンプリング... 60s
```

stdout は `--json` の出力に使うため、進捗は必ず stderr へ出す。

### sudo の扱い

`sample` や `fs_usage` は sudo を要求する場合がある。**診断ツールが sudo を要求して停止することはない**。権限がなければその項目をスキップし、レポートに次を明示する:

> この項目は sudo 権限が必要です。`sudo diag` で実行すると診断できます。

## 診断項目

### 1. CPU / メモリ暴走プロセス

- `top -l N` による実 CPU 使用率上位プロセス
- `sample` による上位プロセスのスタック (何をして暴走しているか: ネットワーク待ち / ディスク I/O / 無限ループ)
- RSS 上位プロセス
- `vm_stat` によるページング、compressed memory、swap 使用量
- memory pressure
- ロードアベレージ vs CPU コア数

### 2. ストレージ

- `df` による各ボリュームの空き容量
- `tmutil listlocalsnapshots` による Time Machine ローカルスナップショット
- purgeable space
- `du` によるホーム配下の大容量ディレクトリ

### 3. 熱・電力・スロットリング

- `pmset -g therm` による thermal pressure、CPU speed limit
- バッテリー health、cycle count
- `kernel_task` の CPU 使用率 (高い場合は熱制御による意図的な CPU 占有の可能性)

### 4. 起動項目・常駐エージェント・ネットワーク

- `launchctl list` による常駐デーモン、異常終了 (exit code != 0) の検出
- LaunchAgents / LaunchDaemons のパス一覧
- ログイン項目
- Spotlight (`mds`, `mds_stores`) のインデックス実行状態
- iCloud 同期 (`bird`) の状態
- `nettop` によるネットワーク帯域上位プロセス

## アーキテクチャ

4 層構成。各層は独立してテスト可能。

### 1. collectors/

1 モジュール 1 サブシステム。外部コマンドを実行し、パースして構造化 dict を返す。**判定は一切しない** (閾値の知識を持たない)。

各 collector は次のインターフェースを持つ:

```python
def collect(budget: Budget) -> dict:
    """収集して構造化 dict を返す。失敗しても例外を投げず、
    dict に error / partial フラグを含めて返す。"""
```

1 つの collector の失敗が診断全体を止めてはならない。

### 2. analyzer.py

collector の出力に閾値ルールを当て、`Finding` のリストを生成する。**閾値の知識を持つ唯一の場所**。

```python
@dataclass
class Finding:
    severity: str        # critical | warning | info
    title: str           # 「Chrome のレンダラプロセスが CPU を 340% 消費」
    evidence: str        # 実測値
    why: str             # なぜ問題か
    action_cmd: str      # 対処コマンド (実行はしない)
    action_expect: str   # そのコマンドで何がどうなるか
```

重大度順にソートして返す。

### 3. report.py

`Finding` リスト + 生データ → 自己完結 HTML。

- CSS / JS はインライン。外部依存ゼロ (`file://` で開くため)
- ライト / ダーク両対応
- **所見ファースト型**: 最上部に判定と対処、その下に詳細セクション
- 生データも折りたたみで全て含める (診断の根拠を隠さない)

### 4. cache.py

`~/.cache/diag/` を管理する。

- 書き込み前にディレクトリ全体をクリアし、**最新 1 件のみ**保持する
- 一時ファイルは `tempfile` + `try/finally` で確実に削除
- HTML は一度 temp に書いてから atomic に move する (書き込み途中のファイルを `--show` が開かないように)

## 対処アクションの提示方針

**診断ツールは破壊的操作を一切実行しない**。`kill` も `rm` も実行せず、コマンド文字列と期待される効果を表示するだけ。

表示例:

```
sudo tmutil deletelocalsnapshots 2026-09-08-120000
→ Time Machine のローカルスナップショット 1 件を削除します。
  約 12.4 GB が解放される見込みです。
  外部ディスクへのバックアップには影響しません。
```

コマンドと「それによって何がどうなるか」を必ずセットで出す。

## テスト方針

TDD で進める。

- **collectors**: 実コマンド出力を採取したフィクスチャを食わせ、パース結果を検証する。実コマンドは呼ばない
- **analyzer**: 合成入力で閾値判定と重大度順序を検証する
- **cache**: 一時ディレクトリを使い、書き込み前クリアと最新 1 件のみ保持を検証する
- **report**: Finding リストから生成した HTML が有効で、外部参照を含まないことを検証する

macOS のバージョン差でコマンド出力形式が変わりうるため、パース失敗時は例外を投げずに `error` フラグを立てて継続する設計とし、それ自体もテストする。

## 完了条件

- 上記テストが全て通る
- `./install` で `~/.local/bin/diag` が張られ、任意のディレクトリから `diag` が起動する
- `bin/README.md` のコマンド表に `diag` と `dotfiles-link` を追加
- 実機で `diag` を実行し、レポートが生成・表示されることを確認する
