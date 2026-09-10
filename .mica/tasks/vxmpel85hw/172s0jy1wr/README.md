---
title: mac 性能劣化診断 CLI (diag) の作成
status: Review
assignee: krzmknt
reviewer: krzmknt
planned_start: '2026-09-10'
planned_end: '2026-09-10'
actual_start: '2026-09-10'
actual_end: '2026-09-10'
dependencies: []
tags: []
size: 13
cost: 11288239
---
## 目的

mac の性能劣化要因を総合診断し、ブラウザで一目瞭然のレポートを表示する CLI。

## CLI

- `diag` — 新規診断 → HTML 生成 → open
- `diag --show` — 再診断なし、キャッシュの HTML を open
- `diag --json` — 診断して JSON を stdout へ
- `diag --help`

配置: `bin/diag` (bash ラッパー) + `bin/lib/diag/*.py` (実処理)。`bin/` は既に PATH 上にあるためパス指定不要で起動できる。

## 診断項目 (ユーザー確定)

1. CPU/メモリ暴走プロセス
2. ストレージ空き・大容量ディレクトリ
3. 熱・電力・スロットリング
4. 起動項目・常駐エージェント・ネットワーク

## アーキテクチャ

1. collectors/ — cpu.py / memory.py / storage.py / thermal.py / agents.py。1モジュール1責務で生の構造化 dict を返す
2. analyzer.py — 閾値ルールを当て Finding(severity, title, evidence, why, action_cmd, action_expect) を重大度順に生成
3. report.py — 自己完結 HTML (CSS/JS インライン、外部依存ゼロ、ライト/ダーク対応)
4. cache.py — `~/.cache/diag/` を管理

## 確定した決定事項

- 表示方式: 単一 HTML ファイル + `open` (サーバー不要)
- 実装言語: bash (収集の薄いラッパー) + python3 (集計・HTML 生成)
- キャッシュ: `~/.cache/diag/`、書き込み前にディレクトリ全体をクリアし最新1件のみ保持。一時ファイルは tempfile + try/finally で必ず削除
- 実行時間: 最大 60 秒。精度優先。CPU サンプリング ~10s (top -l N による実 CPU 平均。ps %cpu は起動以来の平均なので誤診の元)、du ~30s (打ち切りガード付き、超過時は「計測打ち切り」と明示)
- 対処アクション: コマンド文字列 + 期待される効果をセットで提示。診断ツール自体は破壊的操作を一切しない (kill も rm も実行しない)
- レポート構成: 所見ファースト型 (判定と対処を最上部、詳細は下)

## 完了条件

- collector は実コマンド出力のフィクスチャでパースを検証
- analyzer は合成入力で閾値・重大度順序を検証
- `bin/README.md` のコマンド表に `diag` を追加
