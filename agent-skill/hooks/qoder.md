# Qoder Desktop：主会话 JSONL 导出与共享记忆接入

对应 [#588](https://github.com/Gnosil/semantix/issues/588)。这是基于 Qoder CN `0.5.18`
主会话 JSONL 格式的本地旁路导出器，仅使用 Python 3 标准库，不修改内核 API，也不改动 Qoder 本地数据。

## 导出并提取

在 semantix 仓库根目录运行。默认扫描 `~/.qoder-cn/projects/<encoded-workspace>/<session-uuid>.jsonl`
（**不递归**进入 `<session-uuid>/subagents/`），导出到独立目录 `~/.semantix/sessions/qoder/`，
避免被非递归 `sessions/*.jsonl` 扫描重复摄取。

```bash
# 首次运行（默认跳过接入前的存量历史，仅记录基线；旧会话被续聊/追加后会自动纳入）：
python3 agent-skill/scripts/export_qoder.py \
  --extract --store "$HOME/.semantix/user.db"

# 如需立即导入已有历史会话（或指定单条会话 UUID）：
python3 agent-skill/scripts/export_qoder.py \
  --include-existing --extract --store "$HOME/.semantix/user.db"

python3 agent-skill/scripts/export_qoder.py \
  --session '<session-uuid>' --min-age-seconds 0 \
  --extract --store "$HOME/.semantix/user.db"
```

常用参数：

- `--source-dir`：Qoder 项目目录（默认 `~/.qoder-cn/projects`）。
- `--output-dir`：归一化 JSONL、锁文件与水位目录（默认 `~/.semantix/sessions/qoder`）。
- `--min-age-seconds`：活跃会话静默延迟（默认 `120` 秒）；最近刚写入的会话会被跳过并在下次重试，避免对活跃轮次半截摄取。
- `--include-existing`：首次初始化时一并导出存量历史（默认跳过存量，仅在旧会话后续有新增可见文本时导入）。
- `--extract` / `--semantix` / `--store` / `--project`：调用 `semantix extract --scope user --project qoder --session qoder-<uuid> --db <store> --origin session-auto`。

输出为 JSON 摘要（`files` / `sessions` / `messages` / `unchanged` / `skipped_existing` / `active` / `empty` / `errors`），不打印聊天正文。

## 在其他 Agent 中共享检索

同一台机器上的 Claude Code、MCode、OpenClaw 或 `semantix-agent` 可直接通过现有
`semantix_lookup` / `semantix_inject` 工具（或 MCP server）检索同一个 `user.db`：

```bash
semantix lookup --query '提交前需要跑什么测试' \
  --scope user --db "$HOME/.semantix/user.db" --json
```

无需新增内核工具；`--store` 与 `--db` 指向同一文件即可实现跨 Agent 共享记忆。

## 过滤、脱敏与容错规则

- **仅导出可见文本**：只保留顶层 `type` 为 `user` / `assistant` 且 `message.role` 一致的对话事件；
  内容块仅保留 `text` 与 `output_text`，排除 `thinking`、`tool_use`、`tool_result`、图片及附件。
- **排除噪声与运行时回显**：
  - 排除 `isMeta` 或 `isSidechain` 事件；
  - 排除带 `toolUseResult` 或 `sourceToolAssistantUUID` 的 `user` 事件；
  - 剥离 `<system-reminder>...</system-reminder>` 等宿主注入块；
  - 不导出顶层元数据、权限、请求 token 或工作区路径。
- **写前脱敏**：在写归一化 JSONL 之前，自动脱敏私钥 PEM 块、Bearer token、JWT、常见 API/云厂商 Key、
  `password`/`secret` 赋值及含凭据 URL（`scheme://user:pass@host`）。
- **增量、幂等与故障隔离**：
  - 按目录级非阻塞锁（`.lock`）防定时任务并发写坏；
  - 归一化文件和 `state.json` 均走临时文件 + `fsync` + 原子替换（POSIX 下目录 `0700`、文件 `0600`）；
  - 若开启 `--extract`，先对临时文件执行提取，**提取成功后才原子发布并推进水位**；单条会话损坏、空内容或提取失败只记录可重试错误，不破坏既有导出文件，也不阻塞其他会话。
  - 默认纯本地 BM25 检索，不向远端 Embedding 服务发送任何会话内容。

## 验证

```bash
python3 -m unittest discover -s agent-skill/scripts -p 'test_export_qoder.py'
go build -o /tmp/semantix ./cmd/semantix
SEMANTIX_BIN=/tmp/semantix python3 -m unittest discover -s agent-skill/scripts -p 'test_export_qoder.py'
```
