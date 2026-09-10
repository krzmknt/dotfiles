"""vm_stat からメモリ統計を収集する。判定はしない。"""

import re
from typing import Any, Dict

from ..budget import Budget
from ..runner import run

PAGE_SIZE_RE = re.compile(r"page size of (\d+) bytes")
LINE_RE = re.compile(r'^"?([A-Za-z][^":]*)"?:\s+(\d+)\.?\s*$')


def parse_vm_stat(text):
    # type: (str) -> Dict[str, Any]
    """vm_stat の出力をパースする。失敗しても例外を投げない。"""
    result = {
        "page_size_bytes": 0,
        "pages": {},
        "free_bytes": 0,
        "compressed_bytes": 0,
        "swapins": 0,
        "swapouts": 0,
        "error": None,
    }  # type: Dict[str, Any]

    m = PAGE_SIZE_RE.search(text)
    if not m:
        result["error"] = "vm_stat のページサイズを読み取れませんでした"
        return result
    page_size = int(m.group(1))
    result["page_size_bytes"] = page_size

    pages = {}  # type: Dict[str, int]
    counters = {}  # type: Dict[str, int]
    for line in text.splitlines():
        lm = LINE_RE.match(line.strip())
        if not lm:
            continue
        label = lm.group(1).strip()
        value = int(lm.group(2))
        if label.startswith("Pages "):
            pages[label[len("Pages "):].strip()] = value
        else:
            counters[label] = value

    if not pages:
        result["error"] = "vm_stat のページ統計を読み取れませんでした"
        return result

    result["pages"] = pages
    result["free_bytes"] = pages.get("free", 0) * page_size
    result["compressed_bytes"] = pages.get("occupied by compressor", 0) * page_size
    result["swapins"] = counters.get("Swapins", 0)
    result["swapouts"] = counters.get("Swapouts", 0)
    return result


def collect(budget):
    # type: (Budget) -> Dict[str, Any]
    """vm_stat を実行して結果を返す。"""
    res = run(["vm_stat"], timeout=budget.allot(5.0))
    if not res.ok:
        return {
            "page_size_bytes": 0,
            "pages": {},
            "free_bytes": 0,
            "compressed_bytes": 0,
            "swapins": 0,
            "swapouts": 0,
            "error": res.error,
        }
    return parse_vm_stat(res.stdout)
