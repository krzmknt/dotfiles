"""~/.cache/diag/ を管理する。

最新 1 件だけを保持し、古い結果と一時ファイルは毎回削除して
ストレージを逼迫させない。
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
        """ディレクトリ全体を削除する。存在しなくてもエラーにしない。"""
        shutil.rmtree(self.root, ignore_errors=True)

    def _write_atomic(self, name, text):
        # type: (str, str) -> str
        """temp に書いてから rename する。

        書き込み途中のファイルを --show が開かないようにするため。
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
        """古い結果を全て消してから最新のレポートを書く。"""
        self.clear()
        return self._write_atomic(REPORT_NAME, html)

    def write_json(self, payload):
        # type: (Dict[str, Any]) -> str
        return self._write_atomic(
            JSON_NAME, json.dumps(payload, ensure_ascii=False, indent=2)
        )
