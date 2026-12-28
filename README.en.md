# codex-usage-inspector

[简体中文](README.md) | [English](README.en.md)

> **Where did my Codex tokens go?**  
> A lightweight, zero-dependency, privacy-first Python CLI to inspect local Codex CLI token usage and cache hit rates by **day, model, project, or session** directly in your terminal.

---

## Motivation

When running long tasks or multi-repo development with Codex CLI, it is hard to see:
- Which day caused a sudden token spike?
- Which model or long-running session consumed most of your budget?
- What is your prompt cache hit rate (`cached_input_tokens`), and how much went to `reasoning_output_tokens`?

`codex-usage-inspector` scans local Codex session logs (`sessions/` and `archived_sessions/`) strictly read-only and prints a clean terminal bar chart or structured JSON in seconds.

## Privacy & Safety

- **Strictly Read-Only & Offline**: Zero network requests; never modifies or deletes any local log files.
- **Zero Dependencies**: Pure Python `>= 3.11` standard library in a single auditable core script.
- **Privacy by Default**:
  - Never extracts or prints prompts, completions, code snippets, or session titles.
  - `--group project` displays only a **12-character SHA-256 hash** of the initial `cwd` by default; passing `--project-names` adds only the leaf folder name `<folder> (<hash[:6]>)` without exposing full local paths.
  - Automatically skips symlinks to prevent reading outside the log root.
- **Resilient Scanning**: Skips truncated in-progress trailing lines, malformed JSON lines, invalid timestamps, or concurrently deleted files and reports counts in `skipped_files` / `skipped_lines`.

---

## Installation

Requires **Python 3.11+**:

```sh
# 1. pipx (recommended)
pipx install git+https://github.com/Zhangs-11/codex-usage-inspector.git

# 2. uv tool
uv tool install git+https://github.com/Zhangs-11/codex-usage-inspector.git

# 3. pip
pip install git+https://github.com/Zhangs-11/codex-usage-inspector.git

# 4. Run directly from source (no install)
python3 codex_usage_inspector.py --help
```

---

## Quick Start

Reads `$CODEX_HOME` (falling back to `~/.codex`) and aggregates the last 7 days by default (including today):

```sh
# Daily trend in chronological order
codex-usage-inspector --days 30 --group day --sort key

# Group by model across all history
codex-usage-inspector --all --group model

# Group by project (12-char hash by default, or add --project-names for leaf folder names)
codex-usage-inspector --group project --project-names

# Top token-heavy sessions
codex-usage-inspector --group session --top 5

# Structured JSON output
codex-usage-inspector --group model --json
```

---

## CLI Reference

| Flag | Default | Description |
| --- | --- | --- |
| `--root PATH` | `$CODEX_HOME` or `~/.codex` | Codex data root containing `sessions` or `archived_sessions` |
| `--days N` | `7` | Last `N` days including today (mutually exclusive with `--all` / `--since` / `--until`) |
| `--all` | off | Scan all historical logs |
| `--since YYYY-MM-DD` | none | Inclusive start date (local timezone) |
| `--until YYYY-MM-DD` | none | Inclusive end date (local timezone) |
| `--group {day,model,project,session}` | `day` | Aggregation dimension |
| `--sort {tokens,key}` | `tokens` | Sort by descending total tokens or ascending group key |
| `--top N` | unlimited | Display top `N` groups (`summary` still reflects full range totals) |
| `--project-names` | off | Display `<folder> (<hash[:6]>)` for `project` grouping without exposing full paths |
| `--json` | off | Emit structured JSON output |
| `--version` | — | Show CLI version |

---

## Counting Rules & Limitations

- Counts `token_count` events where cumulative `total_token_usage` advances and `last_token_usage` is present, deduplicated by `(session, timestamp, cumulative_total_tokens)`.
- `cached_input_tokens` is a subset of `input_tokens`; cache hit rate is `cached_input_tokens / input_tokens`.
- Ignores incomplete trailing lines without a newline and tallies corrupt lines in `skipped_lines`.
- **Limitations**: Missing/deleted local logs, forked sessions, or schema changes across Codex CLI versions can cause variance. **Local statistics are informational only and do not represent official billing.**

---

## Development & Testing

All built-in unit tests run on synthetic temporary JSONL fixtures and **never read** your real `~/.codex`:

```sh
python3 -m unittest -v
```

Optional check against an explicitly permitted Codex directory:

```sh
CODEX_TEST_ROOT=/path/to/allowed-codex-dir python3 -m unittest -v
```

## License

[MIT](./LICENSE) © 2026 Zhangs-11
