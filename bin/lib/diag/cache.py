"""Manages ~/.cache/diag/.

Only the latest result is kept. Older results and temp files are removed on
every run so the cache never eats into disk space.
"""

import json
import os
import shutil
import tempfile
from typing import Any, Dict

REPORT_NAME = "report.html"
JSON_NAME = "report.json"


def default_root():
    # type: () -> str
    return os.path.join(os.path.expanduser("~"), ".cache", "diag")


class Cache(object):
    def __init__(self, root):
        # type: (str) -> None
        self.root = root

    def report_path(self):
        # type: () -> str
        return os.path.join(self.root, REPORT_NAME)

    def has_report(self):
        # type: () -> bool
        return os.path.isfile(self.report_path())

    def clear(self):
        # type: () -> None
        """Remove the whole directory. A missing directory is not an error."""
        shutil.rmtree(self.root, ignore_errors=True)

    def _write_atomic(self, name, text):
        # type: (str, str) -> str
        """Write to a temp file, then rename it into place.

        This keeps --show from ever opening a half-written file.
        """
        os.makedirs(self.root, exist_ok=True)
        target = os.path.join(self.root, name)
        fd, tmp_path = tempfile.mkstemp(dir=self.root, suffix=".tmp")
        try:
            with os.fdopen(fd, "w") as fh:
                fh.write(text)
            os.replace(tmp_path, target)
        finally:
            if os.path.exists(tmp_path):
                os.unlink(tmp_path)
        return target

    def write_report(self, html):
        # type: (str) -> str
        """Remove all old results, then write the latest report."""
        self.clear()
        return self._write_atomic(REPORT_NAME, html)

    def write_json(self, payload):
        # type: (Dict[str, Any]) -> str
        return self._write_atomic(
            JSON_NAME, json.dumps(payload, ensure_ascii=False, indent=2)
        )
