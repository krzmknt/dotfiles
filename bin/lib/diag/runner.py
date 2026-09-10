"""外部コマンド実行の共通ラッパー。

collector が例外で落ちないよう、失敗は全て CommandResult に載せて返す。
"""

import subprocess
from dataclasses import dataclass
from typing import List, Optional


@dataclass
class CommandResult:
    ok: bool
    stdout: str
    stderr: str
    error: Optional[str] = None
    timed_out: bool = False


def run(argv, timeout):
    # type: (List[str], float) -> CommandResult
    """argv を timeout 秒以内で実行する。例外は投げない。"""
    if timeout <= 0:
        return CommandResult(
            ok=False,
            stdout="",
            stderr="",
            error="時間予算を使い切ったため実行しませんでした",
            timed_out=True,
        )
    try:
        proc = subprocess.run(
            argv,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        return CommandResult(
            ok=False,
            stdout="",
            stderr="",
            error="%.1f 秒でタイムアウトしました" % timeout,
            timed_out=True,
        )
    except OSError as exc:
        return CommandResult(
            ok=False, stdout="", stderr="", error=str(exc), timed_out=False
        )

    stdout = proc.stdout.decode("utf-8", errors="replace")
    stderr = proc.stderr.decode("utf-8", errors="replace")
    if proc.returncode != 0:
        return CommandResult(
            ok=False,
            stdout=stdout,
            stderr=stderr,
            error="終了コード %d" % proc.returncode,
            timed_out=False,
        )
    return CommandResult(ok=True, stdout=stdout, stderr=stderr)
