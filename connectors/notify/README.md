# connectors/notify — Notify Connector

## 能力定位

**单向文本 / 富文本 → 消息渠道推送的领域无关通知原语**。现有 Webhook Provider 行为保留；新增应用机器人 Provider，二者不可混为同一通道。

标准订单日报《每日业务数据观察》统一使用既有 `feishu_webhook`（canonical 入口见[通知 Skill](../../skills/feishu-notification/SKILL.md)）；`feishu_app` 用于本地白名单内的临时/一次性消息。两渠道相互独立，不得互相替代或自动回退。

不负责任意业务内容组装（卡片正文/章节由调用方生成）——那是业务层的职责。

## namespace 与入口

- Python: `from connectors.notify.notify_service import notify`
  - 既有 webhook 调用签名不变；`provider_name="feishu_webhook"` 继续默认渠道。
  - `provider_name="feishu_app"` 接受 `recipient`（allowlist alias）、`content_type="text"|"post"`、`body` 或 `content_file`、`markdown=True`、`uuid`、`allowlist_path`、`send=True`、`dry_run`。
  - 含表格的 Markdown 用 `content_type="post", markdown=True`；正文原样放入单个 `tag=md` 节点。不会把 Markdown 行拆成 text 节点；Markdown 路径不支持时明确失败，不自动降级。
  - feishu_app 默认 dry-run；只有 `send=True` 且 `dry_run=False` 才会发出请求。真实发送前调用方必须审阅预览与目标别名。
  - feishu_app 禁止 `raw_payload`，以限制消息类型和绕过 allowlist 的可能。
- CLI: `python -m connectors.notify.notify_service --provider feishu_app --recipient <alias> --body <text> [--dry-run] [--send]`
  - `--content-type post --content-file <utf8-json>` 可发送结构化富文本 post。
  - Markdown 简报/表格使用 `--content-type post --markdown --content-file <utf8-md>`，或 Python API 的 `markdown=True` + `body`；Markdown 必须整体保留为一个 `tag=md` 节点。
  - 普通 Post 内容文件 JSON 示例：`{"zh_cn":{"title":"标题","content":[[{"tag":"text","text":"正文"}]]}}`。
  - `--send` 为应用机器人真实写操作的显式确认；缺省永远只 dry-run。

## Feishu Markdown rich post

当前官方[发送消息内容结构](https://open.feishu.cn/document/server-docs/im-v1/message-content-description/create_json?lang=zh-CN)定义 Post Markdown 节点为 `{"tag":"md","text":"..."}`。文档支持范围包括 ATX 标题（H1–H6）、加粗/斜体/删除线/下划线、行内及围栏代码块、引用、有序/无序/任务列表、分割线、超链接、GFM 表格和脚注；Setext 标题、缩进代码块不支持；表格不能嵌套/包含图片，并需与周围块级内容空行分隔。Provider 不自行解析 Markdown、不转换表格；保留原始字符串传输。

真实发送后的客户端显示仍须在桌面端和移动端单独验收；HTTP `sent` 只证明 API 接收请求，不证明渲染正确。

## providers

- `feishu_webhook`：既有真实 provider（httpx POST 群机器人 Webhook），不要求 allowlist；原调用不迁移。
- `feishu_app`：飞书应用单向消息 Provider，通过 tenant token 和 `/im/v1/messages` 向显式 allowlist 的群聊或用户发送 text/post；`markdown=True` / `--markdown` 使 post 正文按 `tag=md` 原样渲染。
- `mock`：离线桩，无需网络/密钥，供测试与冒烟。

### feishu_app 收件白名单

用 `FEISHU_APP_RECIPIENTS_FILE` 指定本地 JSON；不得提交到 Git，也不得在业务代码/命令行内传任意 receive_id。CLI 的 `--allowlist` 可用于测试/运维显式指定受控本地文件。最小格式：

```json
{
  "groups": {
    "sales-team": {"receive_id": "oc_…", "receive_id_type": "chat_id"}
  },
  "users": {
    "self": {"receive_id": "ou_…", "receive_id_type": "open_id"}
  }
}
```

`groups` 只接受 `chat_id`，`users` 只接受 `open_id`；两者共用别名命名空间，跨分组重复别名会被拒绝。allowlist 位置本身不授予应用权限：群聊目标须已加入该群，用户目标须在应用可见范围内，且应用已获批消息发送 scope。当前仓库不会探测/列举群聊或自动邀请机器人。

## 信封 builder（schemas.py）

| 函数 | 说明 |
|------|------|
| `build_interactive_card(title, body_markdown, note=None, header_template="blue")` | 通用交互卡片信封（blue header + lark_md 正文 + 可选 note 脚注） |
| `build_text(text)` | 纯文本消息 |

富卡片（多 div/hr/note/时间戳等）由调用方用 `raw_payload` 或自行组装后交给传输层。

## env 依赖

| 变量 | 说明 |
|------|------|
| `FS_WEBHOOK_URL` | 飞书群机器人 Webhook URL（`feishu_webhook` 必需；`--webhook` / `webhook_url` 可覆盖） |
| `FEISHU_APP_ID` / `FEISHU_APP_SECRET` | 飞书应用凭证，由 `connectors/feishu/auth.py` 复用（仅真实 `feishu_app` 调用） |
| `FEISHU_API_BASE` | 可选 Open API base，默认 `https://open.feishu.cn/open-apis` |
| `FEISHU_APP_RECIPIENTS_FILE` | 本地收件白名单 JSON 路径（feishu_app dry-run 和真实发送均必须提供） |

Webhook 缺 URL 时仍返回 `status="failed"`；feishu_app dry-run 离线，不要求 app token；真实调用需要凭证、allowlist 和群消息发送 scope。应用身份未获 scope/群聊不允许时按失败回执返回，绝不回退 Webhook。

## 可靠性设计

- Webhook 保持原 3 次重试、退避 2/4/8s 及原状态契约。
- feishu_app 默认 dry-run 且完全离线。显式发送时用 caller-supplied UUID，未提供则生成 UUID；请求带飞书 `uuid` 字段。发生超时/网络错误/服务端不确定结果时返回 `status="unknown"` 和 UUID，不自动重试；确认后续重试须复用同一 UUID。
- 限流返回 `failed`，不自动重试；接收回执含 message_id/chat_id/create_time。鉴权与 scope 错误分别归为 `auth_failed` / `permission_denied`；其他可判定拒绝为 `failed`。
- 消息类型限定为 `text` 与 `post`，不支持卡片、文件、接收消息或交互。

## tests

- 随包测试：`connectors/notify/tests/`，feishu_app 的 auth/message 网络均注入 mock，dry-run 严格断言无外部请求。
- 真实飞书外部发送与本地离线验收分开；未获真实发送授权和应用 scope 证据前不得宣称生产端到端验收通过。
- 按验证契约执行 `make verify-scope VERIFY_CHANGED="...本次路径..."` 与 `make verify VERIFY_CHANGED="...同一组路径..."`。

## 适用 / 不适用

- 适用：数据看板/观察结果/简报推送飞书群、任何"发送通知"调用。
- 不适用（not for / 边界声明）：
  - **接收 / 对话 bot**：飞书收消息 + agent 路由（旧 `mashang_runtime/feishu_bot.py` legacy inbound 已退役移除，不在本层范围内）。feishu_app 仅单向发送，不实现 inbound/LLM 对话。
  - **卡片、文件与表格/多维表写入**：feishu_app 只允许 text 与 rich post；不发送交互卡片或文件。
  - **Bitable / 多维表格写入**：tenant token + bitable REST 是另一原语（`skills_order_observation_daily.py` 内嵌），候选能力另行收敛。
  - **文件下载/采集**：`.local/downloads/feishu/` 属 Browser/Capture 管道。
  - 业务卡片的内容与版式设计（留在各消费方）。

## 消费方记录

| 消费方 | 用途 | 状态 |
|--------|------|------|
| `apps/sales_monitor/monthly_sales_order_type_to_feishu.py` | 月度销量推送 | ✅ 已迁移 |
| `apps/inventory/daily_dc_inventory_change.py` | DC 库存变动推送 | ✅ 已迁移 |
| `apps/sales_monitor/skills_order_observation_daily.py` | 每日观察推送（webhook 段；Bitable 段不动） | ✅ 已迁移 |
| `apps/sales_monitor/vehicle_sales_monitor.py` | 预售/上市锁单监控推送（唯一实现） | ✅ 已迁移 |
| `workspace/research_scripts/presale_metrics_to_feishu.py` | 预售小订推送（compat shim → `vehicle_sales_monitor --force-phase`） | ✅ 已迁移 |
| `mashang-auto-launch`（`research_apps/auto_launch/src/feishu_sender.py`） | 竞品营销日报推送 | ✅ 已迁移（薄封装；仓库已独立） |

## 历史沿革

- 收敛前：5+ 个 workspace/feature 脚本各自内嵌 `build_feishu_card` + `send_to_feishu`（requests），`mashang-auto-launch` 的 `src/feishu_sender.py` 为其一（httpx）。
- 2026-09 新增 `connectors/notify`（传输 + 通用信封 + mock）。
- 阶段 B 完成：消费方（workspace 脚本 + auto_launch）全部收敛，本地 POST/重试逻辑移除。auto_launch 已迁至 `../mashang-auto-launch`，vendored 一份 capabilities。
- 2026-09：上市/预售监控收敛到唯一入口 `apps/sales_monitor/vehicle_sales_monitor.py`；`l6_m2_launch_lock_metrics_to_feishu.py` 已删除，`presale_metrics_to_feishu.py` 降为 compat shim（统一走 `vehicle_sales_monitor --force-phase`）。
