import argparse
import hashlib
import json
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from pathlib import Path


def scan(root, start, group):
    totals = defaultdict(Counter)
    seen = set()
    files = 0
    for folder in ("sessions", "archived_sessions"):
        for path in sorted((root / folder).rglob("*.jsonl")):
            if path.is_symlink() or path.stat().st_mtime < start.timestamp():
                continue
            files += 1
            session = project = model = "unknown"
            previous = None
            with path.open("rb") as stream:
                for line in stream:
                    if not line.endswith(b"\n") or not any(
                        k in line
                        for k in (
                            b'"session_meta"',
                            b'"turn_context"',
                            b'"token_count"',
                        )
                    ):
                        continue
                    event = json.loads(line)
                    data = event.get("payload") or {}
                    if event.get("type") == "session_meta":
                        session = data["id"]
                        project = hashlib.sha256(
                            (data.get("cwd") or "unknown").encode()
                        ).hexdigest()[:12]
                        continue
                    if event.get("type") == "turn_context":
                        model = data.get("model") or "unknown"
                        continue
                    if (
                        event.get("type") != "event_msg"
                        or data.get("type") != "token_count"
                    ):
                        continue
                    info = data.get("info") or {}
                    cumulative = info.get("total_token_usage")
                    usage = info.get("last_token_usage")
                    if not cumulative or cumulative == previous:
                        continue
                    previous = cumulative
                    at = datetime.fromisoformat(event["timestamp"]).astimezone()
                    key = (session, at, cumulative.get("total_tokens"))
                    if not usage or at < start or key in seen:
                        continue
                    seen.add(key)
                    label = {
                        "day": at.date().isoformat(),
                        "model": model,
                        "project": project,
                        "session": session,
                    }[group]
                    totals[label].update(
                        {
                            k: usage.get(k, 0)
                            for k in (
                                "input_tokens",
                                "cached_input_tokens",
                                "output_tokens",
                                "total_tokens",
                            )
                        }
                    )
    return {
        "files": files,
        "events": len(seen),
        "groups": dict(sorted(totals.items(), key=lambda x: -x[1]["total_tokens"])),
    }


def main():
    parser = argparse.ArgumentParser(
        description="本地 Codex Token 用量，按本地自然日统计"
    )
    parser.add_argument("--root", type=Path, default=Path.home() / ".codex")
    parser.add_argument("--days", type=int, default=7)
    parser.add_argument(
        "--group", choices=("session", "project", "day", "model"), default="day"
    )
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    if args.days < 1 or not any(
        (args.root / d).is_dir() for d in ("sessions", "archived_sessions")
    ):
        parser.error("请检查天数和 Codex 数据目录")
    start = (
        datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
        - timedelta(days=args.days - 1)
    ).astimezone()
    result = scan(args.root, start, args.group)
    if args.json:
        print(json.dumps(result, indent=2))
        return
    print(
        f"文件 {result['files']} · 计入事件 {result['events']} · 本地统计，不代表账单"
    )
    peak = max((v["total_tokens"] for v in result["groups"].values()), default=0)
    for key, values in result["groups"].items():
        total = values["total_tokens"]
        print(
            f"{key:36} {total:12,} {'█' * round(24 * total / max(peak, 1))} 缓存输入 {values['cached_input_tokens']:,}"
        )


if __name__ == "__main__":
    main()
