"""Collects thermal and power state from pmset. Makes no judgements."""

import re
from typing import Any, Dict

from ..budget import Budget
from ..runner import run

SPEED_LIMIT_RE = re.compile(r"CPU_Speed_Limit\s*=\s*(\d+)")


def parse_therm(text):
    # type: (str) -> Dict[str, Any]
    """Parse the output of `pmset -g therm`.

    "No thermal warning level has been recorded" is the normal state, not an
    error. In that case the CPU speed limit is taken to be 100% (unlimited).
    """
    m = SPEED_LIMIT_RE.search(text)
    if m:
        limit = int(m.group(1))
        return {
            "cpu_speed_limit": limit,
            "has_thermal_warning": limit < 100,
            "raw": text,
            "error": None,
        }
    return {
        "cpu_speed_limit": 100,
        "has_thermal_warning": False,
        "raw": text,
        "error": None,
    }


def collect(budget):
    # type: (Budget) -> Dict[str, Any]
    """Run `pmset -g therm` and `pmset -g batt`."""
    therm_res = run(["pmset", "-g", "therm"], timeout=budget.allot(5.0))
    if therm_res.ok:
        out = parse_therm(therm_res.stdout)
    else:
        out = {
            "cpu_speed_limit": 100,
            "has_thermal_warning": False,
            "raw": "",
            "error": therm_res.error,
        }

    batt_res = run(["pmset", "-g", "batt"], timeout=budget.allot(5.0))
    out["battery_raw"] = batt_res.stdout if batt_res.ok else ""
    out["battery_error"] = None if batt_res.ok else batt_res.error
    return out
