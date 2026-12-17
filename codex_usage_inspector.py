from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from pathlib import Path
from typing import Sequence

__version__ = "0.2.0"

TOKEN_FIELDS = (
    "input_tokens",
    "cached_input_tokens",
    "output_tokens",
    "reasoning_output_tokens",
    "total_tokens",
)

_EVENT_MARKERS = (
    b'"session_meta"',
    b'"turn_context"',
    b'"token_count"',
)


def default_root() -> Path:
    """Return the default Codex data directory, honoring CODEX_HOME."""
    codex_home = os.environ.get("CODEX_HOME", "").strip()
    if codex_home:
        return Path(codex_home).expanduser()
    return Path.home() / ".codex"


def _safe_int(value: object) -> int:
    if value is None or isinstance(value, bool):
        return 0
    try:
        return int(value)
    except (ValueError, TypeError):
        return 0


def _parse_timestamp(value: object) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    raw = value.strip()
    if raw.endswith(("Z", "z")):
        raw = raw[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(raw)
        return dt.astimezone()
    except (ValueError, TypeError, OSError, OverflowError):
        return None


def _project_label(cwd: object, show_names: bool) -> str:
    raw = cwd if isinstance(cwd, str) and cwd.strip() else "unknown"
    digest = hashlib.sha256(raw.encode("utf-8", errors="replace")).hexdigest()
    if not show_names:
        return digest[:12]
    if raw == "unknown":
        return f"unknown ({digest[:6]})"
    normalized = raw.replace("\\", "/").rstrip("/")
    basename = normalized.rsplit("/", 1)[-1] if normalized else "/"
    return f"{basename} ({digest[:6]})"


def _normalize_bound(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.astimezone()
    return dt


def scan(
    root: Path | str,
    start: datetime | None = None,
    group: str = "day",
    *,
    end: datetime | None = None,
    project_names: bool = False,
    sort: str = "tokens",
    top: int | None = None,
) -> dict:
    """Scan local Codex JSONL session logs and aggregate token usage.

    Args:
        root: Codex data directory containing ``sessions`` and/or ``archived_sessions``.
        start: Inclusive lower timestamp bound, or ``None`` for no lower bound.
        group: Aggregation key (``"day"``, ``"model"``, ``"project"``, or ``"session"``).
        end: Exclusive upper timestamp bound, or ``None`` for no upper bound.
        project_names: When True, format project labels as ``<basename> (<hash[:6]>)``;
            otherwise use a 12-character SHA-256 hash.
        sort: Group sort order (``"tokens"`` descending or ``"key"`` ascending).
        top: Optional maximum number of groups to return.
    """
    if group not in ("day", "model", "project", "session"):
        raise ValueError(f"Unsupported group: {group}")
    if sort not in ("tokens", "key"):
        raise ValueError(f"Unsupported sort: {sort}")
    if top is not None and top < 1:
        raise ValueError("top must be >= 1")

    root_path = Path(root)
    start_dt = _normalize_bound(start)
    end_dt = _normalize_bound(end)

    totals: dict[str, Counter[str]] = defaultdict(Counter)
    summary: Counter[str] = Counter()
    seen: set[tuple[str, datetime, int]] = set()
    files = 0
    skipped_files = 0
    skipped_lines = 0

    for folder in ("sessions", "archived_sessions"):
        folder_path = root_path / folder
        if not folder_path.is_dir():
            continue
        for path in sorted(folder_path.rglob("*.jsonl")):
            if path.is_symlink():
                continue
            try:
                stat = path.stat()
            except OSError:
                skipped_files += 1
                continue
            if start_dt is not None and stat.st_mtime < start_dt.timestamp():
                continue

            session = path.stem or "unknown"
            project = _project_label("unknown", project_names)
            model = "unknown"
            previous = None

            try:
                stream = path.open("rb")
            except OSError:
                skipped_files += 1
                continue

            files += 1
            try:
                with stream:
                    for line in stream:
                        if not line.endswith(b"\n"):
                            if line.strip():
                                skipped_lines += 1
                            continue
                        stripped = line.lstrip()
                        if not stripped:
                            continue
                        if not stripped.startswith(b"{"):
                            skipped_lines += 1
                            continue
                        if not any(marker in line for marker in _EVENT_MARKERS):
                            continue

                        try:
                            event = json.loads(line)
                        except (json.JSONDecodeError, UnicodeDecodeError):
                            skipped_lines += 1
                            continue
                        if not isinstance(event, dict):
                            skipped_lines += 1
                            continue

                        data = event.get("payload")
                        if not isinstance(data, dict):
                            data = {}

                        event_type = event.get("type")
                        if event_type == "session_meta":
                            raw_id = data.get("id")
                            session = str(raw_id) if raw_id else (path.stem or "unknown")
                            project = _project_label(data.get("cwd"), project_names)
                            continue
                        if event_type == "turn_context":
                            raw_model = data.get("model")
                            model = str(raw_model) if raw_model else "unknown"
                            continue
                        if event_type != "event_msg" or data.get("type") != "token_count":
                            continue

                        info = data.get("info")
                        if not isinstance(info, dict):
                            continue
                        cumulative = info.get("total_token_usage")
                        usage = info.get("last_token_usage")
                        if (
                            not isinstance(cumulative, dict)
                            or not cumulative
                            or cumulative == previous
                        ):
                            continue

                        at = _parse_timestamp(event.get("timestamp"))
                        if at is None:
                            skipped_lines += 1
                            continue

                        previous = cumulative
                        key = (session, at, _safe_int(cumulative.get("total_tokens")))
                        if (
                            not isinstance(usage, dict)
                            or not usage
                            or (start_dt is not None and at < start_dt)
                            or (end_dt is not None and at >= end_dt)
                            or key in seen
                        ):
                            continue
                        seen.add(key)

                        label = {
                            "day": at.date().isoformat(),
                            "model": model,
                            "project": project,
                            "session": session,
                        }[group]
                        counts = {k: _safe_int(usage.get(k)) for k in TOKEN_FIELDS}
                        totals[label].update(counts)
                        summary.update(counts)
            except OSError:
                skipped_files += 1
                continue

    if sort == "key":
        ordered = sorted(totals.items(), key=lambda item: item[0])
    else:
        ordered = sorted(
            totals.items(),
            key=lambda item: (-item[1]["total_tokens"], item[0]),
        )

    if top is not None:
        ordered = ordered[:top]

    groups = {
        label: {field: counts.get(field, 0) for field in TOKEN_FIELDS}
        for label, counts in ordered
    }
    return {
        "files": files,
        "events": len(seen),
        "skipped_files": skipped_files,
        "skipped_lines": skipped_lines,
        "summary": {field: summary.get(field, 0) for field in TOKEN_FIELDS},
        "groups": groups,
    }


def _fmt_compact(value: int) -> str:
    abs_v = abs(value)
    if abs_v >= 1_000_000_000:
        return f"{value / 1_000_000_000:.2f}B"
    if abs_v >= 1_000_000:
        return f"{value / 1_000_000:.2f}M"
    if abs_v >= 1_000:
        return f"{value / 1_000:.1f}K"
    return str(value)


def _cache_pct(input_tokens: int, cached_tokens: int) -> str:
    if input_tokens <= 0:
        return "0.0%"
    return f"{(cached_tokens / input_tokens) * 100:.1f}%"


def _truncate(text: str, width: int) -> str:
    if len(text) <= width:
        return text
    if width <= 1:
        return text[:width]
    return text[: width - 1] + "…"


def _parse_date_arg(value: str, flag: str, parser: argparse.ArgumentParser):
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError:
        parser.error(f"{flag} 日期格式应为 YYYY-MM-DD: {value}")


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="codex-usage-inspector",
        description="本地 Codex Token 用量检查工具，按本地自然日、模型、项目或会话统计",
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=None,
        help="Codex 数据目录（默认读取 $CODEX_HOME，未设置时为 ~/.codex）",
    )
    parser.add_argument(
        "--days",
        type=int,
        default=None,
        help="统计最近 N 天（今天计作第 1 天，默认 7）",
    )
    parser.add_argument(
        "--all",
        action="store_true",
        help="统计全部历史日志，不限日期范围",
    )
    parser.add_argument(
        "--since",
        metavar="YYYY-MM-DD",
        help="起始日期（含当天，本地时区）",
    )
    parser.add_argument(
        "--until",
        metavar="YYYY-MM-DD",
        help="结束日期（含当天，本地时区）",
    )
    parser.add_argument(
        "--group",
        choices=("session", "project", "day", "model"),
        default="day",
        help="分组维度（默认 day）",
    )
    parser.add_argument(
        "--sort",
        choices=("tokens", "key"),
        default="tokens",
        help="排序方式：tokens 按总用量降序，key 按分组键升序（默认 tokens）",
    )
    parser.add_argument(
        "--top",
        type=int,
        default=None,
        help="仅显示前 N 行分组结果",
    )
    parser.add_argument(
        "--project-names",
        action="store_true",
        help="在 project 分组中显示目录名与 6 位哈希（仍不暴露完整路径，默认关闭）",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="以 JSON 格式输出聚合结果",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    return parser


def _format_report(result: dict, *, group: str, range_label: str) -> str:
    meta_parts = [
        f"范围: {range_label}",
        f"分组: {group}",
        f"文件 {result['files']}",
        f"计入事件 {result['events']}",
    ]
    if result.get("skipped_lines", 0) > 0:
        meta_parts.append(f"跳过异常行 {result['skipped_lines']}")
    if result.get("skipped_files", 0) > 0:
        meta_parts.append(f"跳过异常文件 {result['skipped_files']}")
    meta_parts.append("本地统计，不代表账单")

    lines = [" · ".join(meta_parts)]
    groups = result["groups"]
    if not groups:
        lines.append("该时间范围内未找到 Token 用量事件")
        return "\n".join(lines)

    summary = result["summary"]
    cache_rate = _cache_pct(summary["input_tokens"], summary["cached_input_tokens"])
    lines.append(
        "总计: "
        f"{summary['total_tokens']:,} tokens · "
        f"输入 {summary['input_tokens']:,} · "
        f"缓存 {summary['cached_input_tokens']:,} ({cache_rate}) · "
        f"输出 {summary['output_tokens']:,} · "
        f"推理 {summary['reasoning_output_tokens']:,}"
    )
    lines.append("")

    label_w = min(max(max(len(k) for k in groups), 10), 36)
    bar_w = 16 if label_w > 24 else 20
    lines.append(
        f"{'Group':<{label_w}}  {'Total':>8}  {'Input':>8}  {'Cached%':>7}  {'Output':>8}  Bar"
    )
    peak = max((row["total_tokens"] for row in groups.values()), default=0)
    for key, row in groups.items():
        total = row["total_tokens"]
        bar_len = max(1, round(bar_w * total / peak)) if total > 0 and peak > 0 else 0
        lines.append(
            f"{_truncate(key, label_w):<{label_w}}  "
            f"{_fmt_compact(total):>8}  "
            f"{_fmt_compact(row['input_tokens']):>8}  "
            f"{_cache_pct(row['input_tokens'], row['cached_input_tokens']):>7}  "
            f"{_fmt_compact(row['output_tokens']):>8}  "
            f"{'█' * bar_len}"
        )
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure") and (stream.encoding or "").lower() not in (
            "utf-8",
            "utf8",
        ):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except OSError:
                pass

    parser = _build_parser()
    args = parser.parse_args(argv)

    if args.all and (args.days is not None or args.since is not None or args.until is not None):
        parser.error("--all 不能与 --days、--since 或 --until 同时使用")
    if args.days is not None and (args.since is not None or args.until is not None):
        parser.error("--days 不能与 --since 或 --until 同时使用")
    if args.days is not None and args.days < 1:
        parser.error("--days 必须大于等于 1")
    if args.top is not None and args.top < 1:
        parser.error("--top 必须大于等于 1")

    root = args.root.expanduser() if args.root is not None else default_root()
    if not any((root / d).is_dir() for d in ("sessions", "archived_sessions")):
        parser.error("请检查 Codex 数据目录（未找到 sessions 或 archived_sessions）")

    if args.all:
        start = None
        end = None
        range_label = "全部历史"
    elif args.since is not None or args.until is not None:
        since_date = _parse_date_arg(args.since, "--since", parser) if args.since else None
        until_date = _parse_date_arg(args.until, "--until", parser) if args.until else None
        if since_date is not None and until_date is not None and since_date > until_date:
            parser.error("--since 不能晚于 --until")
        start = (
            datetime.combine(since_date, datetime.min.time()).astimezone()
            if since_date is not None
            else None
        )
        end = (
            datetime.combine(until_date + timedelta(days=1), datetime.min.time()).astimezone()
            if until_date is not None
            else None
        )
        start_text = since_date.isoformat() if since_date is not None else "..."
        end_text = until_date.isoformat() if until_date is not None else "现在"
        range_label = f"{start_text} ~ {end_text}"
    else:
        days = 7 if args.days is None else args.days
        today = datetime.now().astimezone().date()
        start_date = today - timedelta(days=days - 1)
        start = datetime.combine(start_date, datetime.min.time()).astimezone()
        end = None
        range_label = f"{start_date.isoformat()} ~ {today.isoformat()} (近 {days} 天)"

    result = scan(
        root,
        start,
        args.group,
        end=end,
        project_names=args.project_names,
        sort=args.sort,
        top=args.top,
    )
    if args.json:
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 0

    print(_format_report(result, group=args.group, range_label=range_label))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
