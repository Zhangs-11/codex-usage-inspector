# codex-usage-inspector

[简体中文](README.md) | [English](README.en.md)

> **Where did my Codex tokens go?**  
> 轻量、零依赖、隐私优先的本地 Codex CLI Token 用量分析工具——在终端按**天、模型、项目或会话**统计 Token 消耗与缓存命中率。  
> A zero-dependency, privacy-first Python CLI to inspect local Codex CLI token usage by **day, model, project, or session** directly in your terminal.

---

## 为什么做这个工具 / Motivation

使用 Codex CLI 处理长任务或多仓库开发时，经常会遇到这些问题：
- 哪一天 Token 消耗突然飙升？
- 哪个模型或哪个超长会话吃掉了大部分额度？
- 缓存输入（`cached_input_tokens`）命中率怎么样？推理 Token（`reasoning_output_tokens`）占了多少？

`codex-usage-inspector` 直接以只读方式扫描本地 Codex 会话日志（`sessions/` 与 `archived_sessions/`），秒级输出终端可视化报告或结构化 JSON，方便日常复盘与脚本集成。

## 隐私与安全承诺 / Privacy & Safety

- **严格本地只读（Read-only & Offline）**：不发起任何网络请求，不修改、不删除任何本地日志文件。
- **零第三方依赖（Zero Dependencies）**：仅使用 Python `>= 3.11` 标准库，单文件核心实现，易于审计。
- **默认脱敏（Privacy by Default）**：
  - 报告**不包含**任何提示词、回复正文、代码片段或会话标题。
  - `--group project` 默认仅显示初始工作目录（`cwd`）的 **12 位 SHA-256 哈希**，不暴露本机路径；仅在显式开启 `--project-names` 时附带末级目录名 `<folder> (<hash[:6]>)`，依然不输出完整路径。
  - 自动跳过符号链接（symlink），避免越界读取外部文件。
- **容错解析（Resilient Scanning）**：遇到写入中的截断行、损坏的 JSON 行、异常时间戳或中途消失的文件时自动跳过并计数，不会导致整次扫描崩溃。

---

## 安装 / Installation

需要 **Python 3.11+**。支持以下任意方式运行或安装：

```sh
# 1. 使用 pipx 全局安装（推荐）
pipx install git+https://github.com/Zhangs-11/codex-usage-inspector.git

# 2. 使用 uv tool 安装或临时运行
uv tool install git+https://github.com/Zhangs-11/codex-usage-inspector.git

# 3. 使用 pip 安装
pip install git+https://github.com/Zhangs-11/codex-usage-inspector.git

# 4. 下载源码后直接运行（无需安装）
python3 codex_usage_inspector.py --help
```

查看版本：

```sh
codex-usage-inspector --version
```

---

## 快速上手与示例输出 / Quick Start & Verified Examples

默认读取 `$CODEX_HOME`（若未设置则回退到 `~/.codex`），统计最近 7 天（今天计作第 1 天）。

### 1. 按天查看趋势（`--sort key` 按日期正序）

```sh
codex-usage-inspector --since 2026-05-05 --until 2026-05-07 --group day --sort key
```

```text
范围: 2026-05-05 ~ 2026-05-07 · 分组: day · 文件 3 · 计入事件 4 · 本地统计，不代表账单
总计: 1,590,000 tokens · 输入 1,325,000 · 缓存 1,030,000 (77.7%) · 输出 265,000 · 推理 100,000

Group          Total     Input  Cached%    Output  Bar
2026-05-05    350.0K    290.0K    72.4%     60.0K  █████████
2026-05-06    480.0K    400.0K    80.0%     80.0K  █████████████
2026-05-07    760.0K    635.0K    78.7%    125.0K  ████████████████████
```

### 2. 按模型聚合

```sh
codex-usage-inspector --since 2026-05-05 --until 2026-05-07 --group model
```

```text
范围: 2026-05-05 ~ 2026-05-07 · 分组: model · 文件 3 · 计入事件 4 · 本地统计，不代表账单
总计: 1,590,000 tokens · 输入 1,325,000 · 缓存 1,030,000 (77.7%) · 输出 265,000 · 推理 100,000

Group           Total     Input  Cached%    Output  Bar
gpt-5-codex     1.45M     1.21M    78.5%    240.0K  ████████████████████
gpt-5-mini     140.0K    115.0K    69.6%     25.0K  ██
```

### 3. 按项目聚合（默认 12 位哈希，或显式开启 `--project-names`）

```sh
# 默认隐私模式：仅输出 12 位 SHA-256 哈希
codex-usage-inspector --since 2026-05-05 --until 2026-05-07 --group project
```

```text
范围: 2026-05-05 ~ 2026-05-07 · 分组: project · 文件 3 · 计入事件 4 · 本地统计，不代表账单
总计: 1,590,000 tokens · 输入 1,325,000 · 缓存 1,030,000 (77.7%) · 输出 265,000 · 推理 100,000

Group            Total     Input  Cached%    Output  Bar
d07276e395e6    830.0K    690.0K    76.8%    140.0K  ████████████████████
c97db04fb81a    620.0K    520.0K    80.8%    100.0K  ███████████████
dca93fb206f7    140.0K    115.0K    69.6%     25.0K  ███
```

```sh
# 可选显示末级目录名（仍不暴露完整路径）
codex-usage-inspector --since 2026-05-05 --until 2026-05-07 --group project --project-names
```

```text
范围: 2026-05-05 ~ 2026-05-07 · 分组: project · 文件 3 · 计入事件 4 · 本地统计，不代表账单
总计: 1,590,000 tokens · 输入 1,325,000 · 缓存 1,030,000 (77.7%) · 输出 265,000 · 推理 100,000

Group                    Total     Input  Cached%    Output  Bar
api-service (d07276)    830.0K    690.0K    76.8%    140.0K  ████████████████████
web-app (c97db0)        620.0K    520.0K    80.8%    100.0K  ███████████████
cli-tool (dca93f)       140.0K    115.0K    69.6%     25.0K  ███
```

### 4. 排查最耗 Token 的 Top 会话

```sh
codex-usage-inspector --since 2026-05-05 --until 2026-05-07 --group session --top 2
```

```text
范围: 2026-05-05 ~ 2026-05-07 · 分组: session · 文件 3 · 计入事件 4 · 本地统计，不代表账单
总计: 1,590,000 tokens · 输入 1,325,000 · 缓存 1,030,000 (77.7%) · 输出 265,000 · 推理 100,000

Group                 Total     Input  Cached%    Output  Bar
sess-0196a1b2-api    830.0K    690.0K    76.8%    140.0K  ████████████████████
sess-0196c3d4-web    620.0K    520.0K    80.8%    100.0K  ███████████████
```

### 5. 其他常用组合

```sh
codex-usage-inspector --days 30 --group day --sort key
codex-usage-inspector --all --group model
codex-usage-inspector --group project --json
CODEX_HOME=/path/to/codex-home codex-usage-inspector --days 7
```

---

## CLI 参数说明 / CLI Reference

| 参数 | 默认值 | 说明 |
| --- | --- | --- |
| `--root PATH` | `$CODEX_HOME` 或 `~/.codex` | 指定 Codex 数据目录（需包含 `sessions` 或 `archived_sessions`） |
| `--days N` | `7` | 统计最近 `N` 天（含今天，与 `--all` / `--since` / `--until` 互斥） |
| `--all` | 关闭 | 统计全部历史日志（与 `--days` / `--since` / `--until` 互斥） |
| `--since YYYY-MM-DD` | 无 | 起始日期（含当天，本地时区） |
| `--until YYYY-MM-DD` | 无 | 结束日期（含当天，本地时区） |
| `--group {day,model,project,session}` | `day` | 聚合维度 |
| `--sort {tokens,key}` | `tokens` | `tokens` 按总用量降序；`key` 按分组键升序（适合按天看趋势） |
| `--top N` | 不限 | 仅输出前 `N` 条分组（`summary` 仍保留当前范围的总计） |
| `--project-names` | 关闭 | 在 `project` 分组中显示 `<目录名> (<hash[:6]>)`，仍不暴露完整路径 |
| `--json` | 关闭 | 以 JSON 格式输出结构化结果 |
| `--version` | — | 显示当前版本号 |

### JSON 输出结构 / JSON Schema (`--json`)

```json
{
  "files": 3,
  "events": 4,
  "skipped_files": 0,
  "skipped_lines": 0,
  "summary": {
    "input_tokens": 1325000,
    "cached_input_tokens": 1030000,
    "output_tokens": 265000,
    "reasoning_output_tokens": 100000,
    "total_tokens": 1590000
  },
  "groups": {
    "gpt-5-codex": {
      "input_tokens": 1210000,
      "cached_input_tokens": 950000,
      "output_tokens": 240000,
      "reasoning_output_tokens": 91000,
      "total_tokens": 1450000
    },
    "gpt-5-mini": {
      "input_tokens": 115000,
      "cached_input_tokens": 80000,
      "output_tokens": 25000,
      "reasoning_output_tokens": 9000,
      "total_tokens": 140000
    }
  }
}
```

---

## 统计口径与已知局限 / Counting Rules & Limitations

- 仅统计 `total_token_usage` 相对上一条发生变化且携带 `last_token_usage` 的 `token_count` 事件，并按 `(session, timestamp, cumulative_total_tokens)` 去重。
- `cached_input_tokens` 包含在 `input_tokens` 之中；缓存命中率按 `cached_input_tokens / input_tokens` 计算。
- 忽略末尾未换行的半截记录，并对损坏的 JSON 行或无效时间戳计数至 `skipped_lines`。
- **已知局限**：本地日志缺失、手动清理过的历史文件、派生会话继承的上下文、不同 Codex CLI 版本的日志结构差异都可能带来统计误差。**本地统计仅供参考，不代表官方账单，也无法反映其他设备或客户端的消耗。**

---

## 开发与测试 / Development & Testing

内置单元测试全部基于临时目录中的合成 JSONL 数据运行，**绝不读取**本机 `~/.codex`：

```sh
python3 -m unittest -v
```

如需针对某个允许测试的本地 Codex 数据目录运行可选校验，可显式设置 `CODEX_TEST_ROOT`：

```sh
CODEX_TEST_ROOT=/path/to/allowed-codex-dir python3 -m unittest -v
```

提交 Issue 或反馈前，请务必移除日志或输出中的本机路径、主机名与其他个人信息。

---

## 中英文搜索关键词 / Search Keywords

- **中文**：Codex Token 统计、Codex CLI 用量分析、本地 Token 消耗查看、Codex 缓存命中率、Codex 会话日志分析、JSONL Token 统计工具、按天/模型/项目统计 Codex 用量
- **English**：codex token usage, codex cli usage tracker, codex-usage-inspector, local codex jsonl analyzer, openai codex token stats, cached input tokens, reasoning output tokens, terminal token usage report

## License

[MIT](./LICENSE) © 2026 Zhangs-11
