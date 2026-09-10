"""診断結果のデータモデル。"""

from dataclasses import dataclass
from typing import Dict, List

SEVERITY_ORDER = {"critical": 0, "warning": 1, "info": 2}  # type: Dict[str, int]


@dataclass
class Finding:
    """1 件の所見。対処コマンドと期待される効果を必ず伴う。"""

    severity: str
    title: str
    evidence: str
    why: str
    action_cmd: str
    action_expect: str


def sort_findings(findings):
    # type: (List[Finding]) -> List[Finding]
    """重大度順に並べる。同一重大度内の順序は入力順を保つ。"""
    return sorted(findings, key=lambda f: SEVERITY_ORDER.get(f.severity, 99))
