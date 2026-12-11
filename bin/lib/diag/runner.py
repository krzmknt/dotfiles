"""Shared wrapper for running external commands.

Every failure is returned in a CommandResult instead of raised, so a
collector never crashes on an exception.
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
    """Run argv with a timeout in seconds. Never raises."""
    if timeout <= 0:
        return CommandResult(
            ok=False,
            stdout="",
            stderr="",
            error="not run: time budget exhausted",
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
            error="timed out after %.1f s" % timeout,
            timed_out=True,
        )
    except FileNotFoundError:
        return CommandResult(
            ok=False,
            stdout="",
            stderr="",
            error="command not found: %s" % argv[0],
            timed_out=False,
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
            error="exit status %d" % proc.returncode,
            timed_out=False,
        )
    return CommandResult(ok=True, stdout=stdout, stderr=stderr)
