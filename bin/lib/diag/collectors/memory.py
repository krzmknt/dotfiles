"""Collects memory statistics from vm_stat. Makes no judgements."""

import re
from typing import Any, Dict

from ..budget import Budget
from ..runner import run

PAGE_SIZE_RE = re.compile(r"page size of (\d+) bytes")
LINE_RE = re.compile(r'^"?([A-Za-z][^":]*)"?:\s+(\d+)\.?\s*$')


def parse_vm_stat(text):
    # type: (str) -> Dict[str, Any]
    """Parse vm_stat output. Never raises on failure."""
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
        result["error"] = "could not read the page size from vm_stat"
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
        result["error"] = "could not read page statistics from vm_stat"
        return result

    result["pages"] = pages
    result["free_bytes"] = pages.get("free", 0) * page_size
    result["compressed_bytes"] = pages.get("occupied by compressor", 0) * page_size
    result["swapins"] = counters.get("Swapins", 0)
    result["swapouts"] = counters.get("Swapouts", 0)
    return result


def collect(budget):
    # type: (Budget) -> Dict[str, Any]
    """Run vm_stat and return the parsed result."""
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
