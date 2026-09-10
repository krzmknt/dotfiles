"""pmset から熱・電力状態を収集する。判定はしない。"""

import re
from typing import Any, Dict

from ..budget import Budget
from ..runner import run

SPEED_LIMIT_RE = re.compile(r"CPU_Speed_Limit\s*=\s*(\d+)")


def parse_therm(text):
    # type: (str) -> Dict[str, Any]
    """pmset -g therm の出力をパースする。

    「No thermal warning level has been recorded」は正常状態であり、
    エラーではない。その場合 CPU 速度制限は 100% (無制限) とみなす。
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
    """pmset -g therm と pmset -g batt を実行する。"""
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
