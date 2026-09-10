"""所見ファーストの自己完結 HTML レポートを生成する。

外部依存ゼロ (file:// で開くため CDN 参照は禁止)。
"""

import html as html_mod
import json
from typing import Any, Dict, List

from .models import Finding

SEVERITY_LABEL = {
    "critical": "重大",
    "warning": "注意",
    "info": "情報",
}

CSS = """
:root {
  --bg: #f7f7f8; --fg: #1a1a1c; --card: #ffffff; --border: #e0e0e4;
  --muted: #6b6b73; --crit: #c0392b; --warn: #c77700; --info: #2b6cb0;
  --code-bg: #f0f0f2;
}
@media (prefers-color-scheme: dark) {
  :root {
    --bg: #131316; --fg: #e8e8ea; --card: #1c1c20; --border: #2e2e34;
    --muted: #9a9aa2; --crit: #ff6b5b; --warn: #ffb020; --info: #6aaeff;
    --code-bg: #26262c;
  }
}
* { box-sizing: border-box; }
body {
  margin: 0; padding: 2rem 1rem; background: var(--bg); color: var(--fg);
  font-family: -apple-system, BlinkMacSystemFont, "Hiragino Sans", sans-serif;
  line-height: 1.7;
}
.wrap { max-width: 900px; margin: 0 auto; }
h1 { font-size: 1.6rem; margin: 0 0 .25rem; }
.meta { color: var(--muted); font-size: .85rem; margin-bottom: 2rem; }
.ok { padding: 2rem; background: var(--card); border: 1px solid var(--border);
      border-radius: 10px; text-align: center; font-size: 1.1rem; }
.finding { background: var(--card); border: 1px solid var(--border);
           border-left: 4px solid var(--border); border-radius: 10px;
           padding: 1.1rem 1.3rem; margin-bottom: 1rem; }
.finding.critical { border-left-color: var(--crit); }
.finding.warning { border-left-color: var(--warn); }
.finding.info { border-left-color: var(--info); }
.badge { display: inline-block; font-size: .72rem; font-weight: 700;
         padding: .12rem .5rem; border-radius: 4px; color: #fff;
         margin-bottom: .5rem; }
.badge.critical { background: var(--crit); }
.badge.warning { background: var(--warn); }
.badge.info { background: var(--info); }
.finding h2 { font-size: 1.05rem; margin: .2rem 0 .5rem; }
.evidence { color: var(--muted); font-size: .85rem; margin-bottom: .5rem; }
.why { margin-bottom: .8rem; }
.action { background: var(--code-bg); border-radius: 6px; padding: .7rem .9rem; }
.action code { font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
               font-size: .85rem; display: block; margin-bottom: .4rem;
               word-break: break-all; }
.action .expect { font-size: .85rem; color: var(--muted); }
details { margin-top: 2rem; background: var(--card); border-radius: 10px;
          border: 1px solid var(--border); padding: 1rem 1.3rem; }
summary { cursor: pointer; font-weight: 600; }
pre { overflow-x: auto; background: var(--code-bg); padding: 1rem;
      border-radius: 6px; font-size: .8rem; }
"""


def _esc(text):
    # type: (Any) -> str
    return html_mod.escape(str(text), quote=True)


def _render_finding(f):
    # type: (Finding) -> str
    label = SEVERITY_LABEL.get(f.severity, f.severity)
    return """
    <div class="finding {sev}">
      <span class="badge {sev}">{label}</span>
      <h2>{title}</h2>
      <div class="evidence">{evidence}</div>
      <div class="why">{why}</div>
      <div class="action">
        <code>{cmd}</code>
        <div class="expect">&rarr; {expect}</div>
      </div>
    </div>""".format(
        sev=_esc(f.severity),
        label=_esc(label),
        title=_esc(f.title),
        evidence=_esc(f.evidence),
        why=_esc(f.why),
        cmd=_esc(f.action_cmd),
        expect=_esc(f.action_expect),
    )


def render(findings, data, generated_at):
    # type: (List[Finding], Dict[str, Any], str) -> str
    """所見リストと生データから完結した HTML を組み立てる。"""
    if findings:
        counts = {}  # type: Dict[str, int]
        for f in findings:
            counts[f.severity] = counts.get(f.severity, 0) + 1
        summary_parts = []
        for sev in ("critical", "warning", "info"):
            if counts.get(sev):
                summary_parts.append(
                    "%s %d 件" % (SEVERITY_LABEL[sev], counts[sev])
                )
        summary = " / ".join(summary_parts)
        body = "".join(_render_finding(f) for f in findings)
    else:
        summary = "問題は見つかりませんでした"
        body = (
            '<div class="ok">問題は見つかりませんでした。'
            "計測した範囲では性能劣化の原因は検出されていません。</div>"
        )

    raw = json.dumps(data, ensure_ascii=False, indent=2, default=str)

    return """<!DOCTYPE html>
<html lang="ja">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>mac 診断レポート</title>
<style>{css}</style>
</head>
<body>
<div class="wrap">
  <h1>mac 診断レポート</h1>
  <div class="meta">{generated} &middot; {summary}</div>
  {body}
  <details>
    <summary>収集した生データ</summary>
    <pre>{raw}</pre>
  </details>
</div>
</body>
</html>
""".format(
        css=CSS,
        generated=_esc(generated_at),
        summary=_esc(summary),
        body=body,
        raw=_esc(raw),
    )
