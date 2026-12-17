import subprocess
import sys
import unittest
from pathlib import Path

import codex_usage_inspector as tool


class Checks(unittest.TestCase):
    def test_help(self):
        out = subprocess.check_output([sys.executable, tool.__file__, "--help"])
        self.assertIn(b"--help", out)

    def test_local_totals(self):
        import os

        if "CODEX_TEST_ROOT" not in os.environ:
            self.skipTest("请用 CODEX_TEST_ROOT 指定允许用于测试的 Codex 数据目录")
        root = Path(os.environ["CODEX_TEST_ROOT"])
        now = tool.datetime.now().astimezone()
        start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        data = tool.scan(root, start, "day")
        self.assertGreater(data["events"], 0)
        self.assertTrue(data["groups"])
        for key, row in data["groups"].items():
            self.assertGreaterEqual(key, str(start.date()))
            self.assertGreaterEqual(row["input_tokens"], row["cached_input_tokens"])
