"""Data model for diagnosis results."""

from dataclasses import dataclass
from typing import Dict, List

SEVERITY_ORDER = {"critical": 0, "warning": 1, "info": 2}  # type: Dict[str, int]


@dataclass
class Finding:
    """A single finding. Always carries a remedy command and its expected effect."""

    severity: str
    title: str
    evidence: str
    why: str
    action_cmd: str
    action_expect: str


def sort_findings(findings):
    # type: (List[Finding]) -> List[Finding]
    """Sort by severity, keeping input order within the same severity."""
    return sorted(findings, key=lambda f: SEVERITY_ORDER.get(f.severity, 99))
