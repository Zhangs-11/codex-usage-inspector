# codex-usage-inspector

Where did my Codex tokens go? 在终端按天、模型、项目或会话查看本地 Token 用量。适合排查某天用量突然增加、长会话占用过多等问题。

```sh
python3 codex_usage_inspector.py --days 7
python3 codex_usage_inspector.py --days 30 --group model
python3 codex_usage_inspector.py --group project --json
python3 codex_usage_inspector.py --group session
```

默认读取 ~/.codex 下的 sessions 和 archived_sessions。--root 可指定其他 Codex 数据目录。今天计作一天。项目以初始工作目录的 SHA-256 前 12 位显示。会话视图显示 ID，报告不含提示词或标题。

只统计累计值发生变化且有 last_token_usage 的 token_count 事件。按会话、时间和累计数量去重，缓存输入包含在输入数量中。忽略末尾未换行的记录。缺失日志、派生会话继承的历史、不同版本日志格式都可能造成误差。报告无法证明账户扣费，也无法判定其他设备或客户端的真实消耗。

## 运行与检查

在安装了 Python 3.11+ 和 pipx 的机器上，可直接从 GitHub 安装。

```sh
pipx install git+https://github.com/Zhangs-11/codex-usage-inspector.git
codex-usage-inspector --help
```

真实日志测试默认跳过。将 CODEX_TEST_ROOT 设置为包含今天用量事件的 Codex 数据目录即可运行。

需要 Python 3.11 或更新版本。下载源码并进入目录后，可直接运行以下命令。

```sh
python3 codex_usage_inspector.py --help
python3 -m unittest -v
```

也可以用 `pipx install .` 安装命令 `codex-usage-inspector`。提交问题前请去掉报告中的本机路径、主机名和个人信息。
