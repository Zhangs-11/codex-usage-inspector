import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

import codex_usage_inspector as tool


def _jsonl_bytes(records: list[dict | bytes]) -> bytes:
    chunks: list[bytes] = []
    for item in records:
        if isinstance(item, bytes):
            chunks.append(item)
        else:
            chunks.append((json.dumps(item) + "\n").encode("utf-8"))
    return b"".join(chunks)


def _session_meta(session_id: str | None, cwd: str | None) -> dict:
    payload: dict[str, object] = {}
    if session_id is not None:
        payload["id"] = session_id
    if cwd is not None:
        payload["cwd"] = cwd
    return {"type": "session_meta", "payload": payload}


def _turn_context(model: str) -> dict:
    return {"type": "turn_context", "payload": {"model": model}}


def _token_event(
    timestamp: str | None,
    *,
    cumulative_total: int,
    input_tokens: object = 0,
    cached_input_tokens: object = 0,
    output_tokens: object = 0,
    reasoning_output_tokens: object = 0,
    total_tokens: object = 0,
) -> dict:
    event: dict[str, object] = {
        "type": "event_msg",
        "payload": {
            "type": "token_count",
            "info": {
                "total_token_usage": {"total_tokens": cumulative_total},
                "last_token_usage": {
                    "input_tokens": input_tokens,
                    "cached_input_tokens": cached_input_tokens,
                    "output_tokens": output_tokens,
                    "reasoning_output_tokens": reasoning_output_tokens,
                    "total_tokens": total_tokens,
                },
            },
        },
    }
    if timestamp is not None:
        event["timestamp"] = timestamp
    return event


class CodexUsageInspectorTests(unittest.TestCase):
    def _build_fixture(self, root: Path) -> dict[str, str]:
        """Create synthetic sessions and archived_sessions fixtures across 3 days."""
        local_tz = datetime.now().astimezone().tzinfo
        today = datetime.now().astimezone().date()
        day_0 = today
        day_1 = today - timedelta(days=1)
        day_2 = today - timedelta(days=2)

        def iso(d, hour, minute=0) -> str:
            return datetime(d.year, d.month, d.day, hour, minute, tzinfo=local_tz).isoformat()

        sessions_dir = root / "sessions" / str(day_0.year)
        archived_dir = root / "archived_sessions"
        sessions_dir.mkdir(parents=True, exist_ok=True)
        archived_dir.mkdir(parents=True, exist_ok=True)

        # Active session: 2 events across day_1 and day_0, plus duplicates
        sess1_records = [
            _session_meta("sess-alpha-001", "/workspace/api-service"),
            _turn_context("gpt-5-codex"),
            {"type": "response_item", "payload": {"content": "ignored"}},
            _token_event(
                iso(day_1, 10, 0),
                cumulative_total=1000,
                input_tokens=800,
                cached_input_tokens=400,
                output_tokens=200,
                reasoning_output_tokens=50,
                total_tokens=1000,
            ),
            # Exact same cumulative -> deduplicated
            _token_event(
                iso(day_1, 10, 1),
                cumulative_total=1000,
                input_tokens=800,
                cached_input_tokens=400,
                output_tokens=200,
                reasoning_output_tokens=50,
                total_tokens=1000,
            ),
            _turn_context("gpt-5-mini"),
            _token_event(
                iso(day_0, 9, 30),
                cumulative_total=2500,
                input_tokens=1200,
                cached_input_tokens=900,
                output_tokens=300,
                reasoning_output_tokens=80,
                total_tokens=1500,
            ),
        ]
        (sessions_dir / "rollout-alpha.jsonl").write_bytes(_jsonl_bytes(sess1_records))

        # Duplicate of day_0 event in another file (same session, timestamp, cumulative total)
        dup_records = [
            _session_meta("sess-alpha-001", "/workspace/api-service"),
            _turn_context("gpt-5-mini"),
            _token_event(
                iso(day_0, 9, 30),
                cumulative_total=2500,
                input_tokens=1200,
                cached_input_tokens=900,
                output_tokens=300,
                reasoning_output_tokens=80,
                total_tokens=1500,
            ),
        ]
        (sessions_dir / "rollout-alpha-dup.jsonl").write_bytes(_jsonl_bytes(dup_records))

        # Archived session on day_2 with a different project and model
        archived_records = [
            _session_meta("sess-beta-002", "/workspace/web-client"),
            _turn_context("gpt-5-codex"),
            _token_event(
                iso(day_2, 15, 0),
                cumulative_total=600,
                input_tokens=500,
                cached_input_tokens=250,
                output_tokens=100,
                reasoning_output_tokens=20,
                total_tokens=600,
            ),
        ]
        (archived_dir / "rollout-beta.jsonl").write_bytes(_jsonl_bytes(archived_records))

        return {
            "day_0": day_0.isoformat(),
            "day_1": day_1.isoformat(),
            "day_2": day_2.isoformat(),
        }

    def test_help_and_version(self):
        help_out = subprocess.check_output(
            [sys.executable, tool.__file__, "--help"]
        ).decode("utf-8")
        self.assertIn("--since", help_out)
        self.assertIn("--until", help_out)
        self.assertIn("--all", help_out)
        self.assertIn("--project-names", help_out)

        ver_out = subprocess.check_output(
            [sys.executable, tool.__file__, "--version"]
        ).decode("utf-8")
        self.assertIn(tool.__version__, ver_out)

    def test_grouping_and_deduplication(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            days = self._build_fixture(root)

            by_day = tool.scan(root, None, "day", sort="key")
            self.assertEqual(by_day["files"], 3)
            self.assertEqual(by_day["events"], 3)
            self.assertEqual(by_day["skipped_lines"], 0)
            self.assertEqual(by_day["skipped_files"], 0)
            self.assertEqual(list(by_day["groups"].keys()), [days["day_2"], days["day_1"], days["day_0"]])
            self.assertEqual(
                by_day["summary"],
                {
                    "input_tokens": 2500,
                    "cached_input_tokens": 1550,
                    "output_tokens": 600,
                    "reasoning_output_tokens": 150,
                    "total_tokens": 3100,
                },
            )

            by_model = tool.scan(root, None, "model")
            self.assertEqual(list(by_model["groups"].keys()), ["gpt-5-codex", "gpt-5-mini"])
            self.assertEqual(by_model["groups"]["gpt-5-codex"]["total_tokens"], 1600)
            self.assertEqual(by_model["groups"]["gpt-5-mini"]["total_tokens"], 1500)

            by_session = tool.scan(root, None, "session", top=1)
            self.assertEqual(list(by_session["groups"].keys()), ["sess-alpha-001"])
            self.assertEqual(by_session["groups"]["sess-alpha-001"]["total_tokens"], 2500)
            self.assertEqual(by_session["summary"]["total_tokens"], 3100)

    def test_project_privacy_hash_and_opt_in_names(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._build_fixture(root)

            api_hash = hashlib.sha256(b"/workspace/api-service").hexdigest()
            web_hash = hashlib.sha256(b"/workspace/web-client").hexdigest()

            hashed = tool.scan(root, None, "project", project_names=False)
            self.assertEqual(set(hashed["groups"].keys()), {api_hash[:12], web_hash[:12]})
            for label in hashed["groups"]:
                self.assertNotIn("workspace", label)
                self.assertNotIn("api-service", label)

            named = tool.scan(root, None, "project", project_names=True)
            self.assertEqual(
                set(named["groups"].keys()),
                {f"api-service ({api_hash[:6]})", f"web-client ({web_hash[:6]})"},
            )
            for label in named["groups"]:
                self.assertNotIn("/workspace", label)

    def test_robustness_malformed_truncated_missing_fields(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sessions_dir = root / "sessions"
            sessions_dir.mkdir(parents=True)

            valid_ts = datetime.now().astimezone().replace(microsecond=0).isoformat()
            naive_ts = datetime.now().replace(microsecond=0).isoformat()
            zulu_ts = "2026-05-01T12:00:00Z"

            content = _jsonl_bytes(
                [
                    # Missing id in session_meta -> falls back to file stem
                    _session_meta(None, None),
                    _turn_context("gpt-5-codex"),
                    # Malformed JSON containing marker
                    b'{"type":"event_msg","payload":{"type":"token_count", broken}\n',
                    # Invalid UTF-8 bytes containing marker
                    b'{"type":"token_count","bad":"\xff\xfe"}\n',
                    # Non-object line
                    b"not-json-at-all\n",
                    # Invalid timestamp
                    _token_event(
                        "not-a-timestamp",
                        cumulative_total=100,
                        input_tokens=80,
                        output_tokens=20,
                        total_tokens=100,
                    ),
                    # Missing timestamp
                    _token_event(
                        None,
                        cumulative_total=200,
                        input_tokens=180,
                        output_tokens=20,
                        total_tokens=200,
                    ),
                    # Valid event with Z timestamp and non-int/None values
                    _token_event(
                        zulu_ts,
                        cumulative_total=300,
                        input_tokens=None,
                        cached_input_tokens="bad",
                        output_tokens=True,
                        reasoning_output_tokens="40",
                        total_tokens=300,
                    ),
                    # Valid event with naive timestamp
                    _token_event(
                        naive_ts,
                        cumulative_total=500,
                        input_tokens=150,
                        cached_input_tokens=50,
                        output_tokens=50,
                        reasoning_output_tokens=10,
                        total_tokens=200,
                    ),
                    # Valid event with aware timestamp
                    _token_event(
                        valid_ts,
                        cumulative_total=800,
                        input_tokens=200,
                        cached_input_tokens=100,
                        output_tokens=100,
                        reasoning_output_tokens=30,
                        total_tokens=300,
                    ),
                    # Truncated final line (no trailing newline)
                    b'{"type":"event_msg","payload":{"type":"token_count","info":{"total_token_usage":{"total_tokens":999},"last_token_usage":{"total_tokens":199}}}}',
                ]
            )
            (sessions_dir / "fallback-stem-session.jsonl").write_bytes(content)

            result = tool.scan(root, None, "session")
            self.assertEqual(result["files"], 1)
            self.assertEqual(result["events"], 3)
            # 3 corrupted lines + 2 bad timestamp events + 1 truncated line = 6
            self.assertEqual(result["skipped_lines"], 6)
            self.assertIn("fallback-stem-session", result["groups"])
            row = result["groups"]["fallback-stem-session"]
            self.assertEqual(row["input_tokens"], 350)
            self.assertEqual(row["cached_input_tokens"], 150)
            self.assertEqual(row["output_tokens"], 150)
            self.assertEqual(row["reasoning_output_tokens"], 80)
            self.assertEqual(row["total_tokens"], 800)

    def test_archived_sessions_absent_and_symlink_skipped(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sessions_dir = root / "sessions"
            sessions_dir.mkdir(parents=True)

            ts = datetime.now().astimezone().isoformat()
            real_file = sessions_dir / "real.jsonl"
            real_file.write_bytes(
                _jsonl_bytes(
                    [
                        _session_meta("sess-real", "/workspace/demo"),
                        _token_event(
                            ts,
                            cumulative_total=400,
                            input_tokens=300,
                            cached_input_tokens=150,
                            output_tokens=100,
                            total_tokens=400,
                        ),
                    ]
                )
            )

            outside = Path(tmp) / "outside.jsonl"
            outside.write_bytes(
                _jsonl_bytes(
                    [
                        _session_meta("sess-linked", "/workspace/secret"),
                        _token_event(
                            ts,
                            cumulative_total=9999,
                            input_tokens=9000,
                            cached_input_tokens=0,
                            output_tokens=999,
                            total_tokens=9999,
                        ),
                    ]
                )
            )
            link_path = sessions_dir / "link.jsonl"
            try:
                link_path.symlink_to(outside)
            except OSError:
                # Some Windows environments disallow unprivileged symlinks
                pass

            result = tool.scan(root, None, "session")
            self.assertEqual(result["files"], 1)
            self.assertEqual(list(result["groups"].keys()), ["sess-real"])
            self.assertEqual(result["summary"]["total_tokens"], 400)

    def test_oserror_during_file_open_increments_skipped_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sessions_dir = root / "sessions"
            sessions_dir.mkdir(parents=True)
            (sessions_dir / "broken.jsonl").write_bytes(b"{}\n")

            with mock.patch.object(Path, "open", side_effect=OSError("permission denied")):
                result = tool.scan(root, None, "day")
            self.assertEqual(result["files"], 0)
            self.assertEqual(result["skipped_files"], 1)
            self.assertEqual(result["events"], 0)

    def test_cli_flags_codex_home_date_ranges_and_empty_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            days = self._build_fixture(root)

            env = os.environ.copy()
            env["CODEX_HOME"] = str(root)

            # Honor CODEX_HOME without --root, --all, --json, --sort key
            out = subprocess.check_output(
                [sys.executable, tool.__file__, "--all", "--group", "day", "--sort", "key", "--json"],
                env=env,
            ).decode("utf-8")
            payload = json.loads(out)
            self.assertEqual(list(payload["groups"].keys()), [days["day_2"], days["day_1"], days["day_0"]])
            self.assertEqual(payload["summary"]["total_tokens"], 3100)

            # --since and --until inclusive range for day_1 only
            out_range = subprocess.check_output(
                [
                    sys.executable,
                    tool.__file__,
                    "--since",
                    days["day_1"],
                    "--until",
                    days["day_1"],
                    "--json",
                ],
                env=env,
            ).decode("utf-8")
            range_payload = json.loads(out_range)
            self.assertEqual(list(range_payload["groups"].keys()), [days["day_1"]])
            self.assertEqual(range_payload["summary"]["total_tokens"], 1000)

            # --days 1 only includes today
            out_days = subprocess.check_output(
                [sys.executable, tool.__file__, "--days", "1", "--json"],
                env=env,
            ).decode("utf-8")
            days_payload = json.loads(out_days)
            self.assertEqual(list(days_payload["groups"].keys()), [days["day_0"]])
            self.assertEqual(days_payload["summary"]["total_tokens"], 1500)

            # --project-names human output + cache hit rate + summary
            out_text = subprocess.check_output(
                [sys.executable, tool.__file__, "--all", "--group", "project", "--project-names"],
                env=env,
            ).decode("utf-8")
            self.assertIn("api-service (", out_text)
            self.assertIn("62.0%", out_text)  # 1550 / 2500 = 62.0%
            self.assertIn("推理 150", out_text)

            # Empty range message
            out_empty = subprocess.check_output(
                [
                    sys.executable,
                    tool.__file__,
                    "--since",
                    "2020-01-01",
                    "--until",
                    "2020-01-02",
                ],
                env=env,
            ).decode("utf-8")
            self.assertIn("该时间范围内未找到 Token 用量事件", out_empty)

            # Invalid flag combinations exit non-zero
            for bad_args in (
                ["--all", "--days", "3"],
                ["--days", "3", "--since", days["day_1"]],
                ["--since", days["day_0"], "--until", days["day_2"]],
                ["--top", "0"],
                ["--days", "0"],
                ["--since", "2026/05/01"],
            ):
                proc = subprocess.run(
                    [sys.executable, tool.__file__, *bad_args],
                    env=env,
                    capture_output=True,
                )
                self.assertNotEqual(proc.returncode, 0, f"Expected failure for {bad_args}")

    def test_local_totals(self):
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


if __name__ == "__main__":
    unittest.main()
