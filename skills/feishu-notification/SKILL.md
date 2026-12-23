---
name: feishu-notification
description: 通过既有 Notify Connector 将文本或富文本单向发送到飞书；标准订单日报《每日业务数据观察》走既有群机器人 Webhook，其他临时消息走本地白名单应用机器人。仅在用户明确要求发送飞书消息时使用；不支持收消息、对话机器人、交互卡片或文件。
---

# 飞书单向消息交付

## 能力与安全边界

所有发送均通过仓库根目录 `connectors/notify`；不得另写飞书 API 客户端，不直接使用凭证或自造 HTTP 请求。

### 渠道路由（先判定）

- **标准订单日报《每日业务数据观察》**：走既有群机器人 Webhook（`provider_name="feishu_webhook"`），目标由本地 `FS_WEBHOOK_URL` 固定。唯一 canonical 入口是 `apps/sales_monitor/skills_order_observation_daily.py`：预检用 `--dry-run` / `make observe-dry-run`，真实发送用 `make observe-sync`（同时写入飞书多维表格）。不得改用 `feishu_app` 重发，Webhook 失败时也不得回退到 `feishu_app`。
- **其他临时/一次性消息**：走 `feishu_app`，必须先登记本地白名单别名并逐次确认，规则见下文。
- 两个渠道相互独立；不得按单次任务临时换道。Webhook 地址与目标群由运维在本地配置确认，不得读取、打印、复制或提交 URL 与凭证。

### 同步结果的内容规则

用户要求“同步结果”“发送结果”或分享已算出的结果时，消息正文**只放结果本体**（指标、数据表及必要的日期/对象等结果标签），不要附加口径说明、来源、方法、限定条件、解读、免责声明或寒暄。缺失值和未知值若属于结果，应保留在表格/结果中，不另写口径段落；只有用户明确要求解释口径时，才在消息中附口径或来源说明。

## feishu_app 使用边界

- Provider 默认完全离线 dry-run。只有在用户明确授权真实发送、收件目标已在本地白名单、并核对最终预览后，才可显式设置 `send=True` / CLI `--send`。
- 真实发送前必须展示并核对：收件别名、目标内容、类型、附件/收件人范围（本 Provider 不支持文件），以及 UUID。不能把用户提供的 open_id/chat_id 直接当作目标绕过白名单；两者必须先显式登记在本地白名单。
- 不检查、读取、打印、复制或提交 `.env` 中的凭证；鉴权仅由共享 `connectors.feishu.auth` 完成。
- 当前支持 `text`、结构化 `post` 和 `post` 内 Markdown (`tag=md`)。表格简报必须选 `content_type="post", markdown=True`；不得把表格拆成 text 节点，不得静默降级。其它不支持交互卡片、文件、接收消息、LLM-chatbot 对话、MCP、事件订阅或后台调度。
- `unknown` 表示发送结果不确定。不得用新 UUID 盲目重发；只能在确认上次未送达后，使用相同 UUID 重试。Provider 对网络错误和限流不自动重试。
- 失败需区分 auth_failed、permission_denied、failed、unknown；发送成功需保留 Feishu message_id/chat_id 回执。

## 表格与 Markdown 简报

飞书 Post Markdown 使用单个 `tag=md` 节点。官方支持范围及限制见 [发送消息内容结构](https://open.feishu.cn/document/server-docs/im-v1/message-content-description/create_json?lang=zh-CN)：GFM 表格、标题、加粗/斜体/删除线/下划线、行内及围栏代码、引用、有序/无序/任务列表、分割线、超链接和脚注。Setext 标题、缩进代码块不支持；表格不能嵌套/包含图片，且表格前后需要空行。

含表格的业务简报使用 Markdown 模式，正文全量保留，不把行/单元格转换为多个 text 元素：

```python
markdown = """# 小订趋势\n\n| 日龄 | LS9M1 | LS9M0 |\n| --- | ---: | ---: |\n| D0 | 10 | 20 |\n| D1 | 5 | 7 |\n\n来源：合成样例"""
result = notify(
    provider_name="feishu_app",
    recipient="sales-team",
    body=markdown,
    content_type="post",
    markdown=True,
    dry_run=True,
)
```

Markdown 模式若与 `content_type="text"` 同时请求，Provider 应失败，不会静默降级。`status=sent` 只代表 API 接收；表格视觉效果还需经单独授权在飞书桌面端和移动端实际核验。

## dry-run 预览

通过 `notify()` 或 CLI 调用。Dry-run 预览中的 `receive_id` 会显示已配置目标 ID，应在分享预览前按组织要求遮蔽；Provider 不会在 dry-run 中获取 token 或发网络请求。

```python
from connectors.notify.notify_service import notify

result = notify(
    provider_name="feishu_app",
    recipient="sales-team",          # 本地白名单别名
    body="本周业务观察摘要",
    content_type="text",
    dry_run=True,
)
print(result.to_json())
```

CLI 文本预览：

```bash
.venv/bin/python -m connectors.notify.notify_service \
  --provider feishu_app --recipient sales-team \
  --body '本周业务观察摘要' --dry-run
```

Markdown 表格 dry-run 用 `--content-type post --markdown`；CLI 从文件输入时把 Markdown 文件作为内容文件读取：

```bash
.venv/bin/python -m connectors.notify.notify_service \
  --provider feishu_app --recipient sales-team --content-type post --markdown \
  --content-file /path/to/brief.md --dry-run
```

富文本 Post 可用 UTF-8 JSON 文件，例如：

```json
{"zh_cn":{"title":"周报","content":[[{"tag":"text","text":"摘要"}]]}}
```

```bash
.venv/bin/python -m connectors.notify.notify_service \
  --provider feishu_app --recipient sales-team --content-type post \
  --content-file /path/to/post.json --dry-run
```

## 真实发送

先成功 dry-run，再展示预览并取得针对这次发送、指定群聊和内容的明确用户确认。正式调用必须使用同一 recipient/content/UUID，且 `dry_run=False, send=True`：

```python
result = notify(
    provider_name="feishu_app",
    recipient="sales-team",
    body="经确认的消息正文",
    content_type="text",
    uuid="由调用方为此次消息固定的 UUID",
    dry_run=False,
    send=True,
)
```

CLI 发送需 `--send`；没有它时即使未写 `--dry-run` 也只会返回预览：

```bash
.venv/bin/python -m connectors.notify.notify_service \
  --provider feishu_app --recipient sales-team \
  --body '经确认的消息正文' --uuid '固定 UUID' --send
```

完成后仅在 `result.status == "sent"` 且 `result.ok` 时报告成功；引用返回的 receipt。外部生产验收需单独经授权执行，单测和 dry-run 不能替代。

## 本地白名单配置

运维在 `.env` 外的本地受控路径创建 allowlist JSON，通过 `FEISHU_APP_RECIPIENTS_FILE` 指向；不要提交白名单文件：

```json
{"groups":{"sales-team":{"receive_id":"oc_…","receive_id_type":"chat_id"}},"users":{"self":{"receive_id":"ou_…","receive_id_type":"open_id"}}}
```

`groups` 只接受 `chat_id`，`users` 只接受 `open_id`；两组共用别名命名空间，重复别名会被拒绝。群聊目标须让应用加入该群；用户目标须在应用可见范围内，且由飞书管理员发布具有消息发送 scope 的版本。凭证存在不代表 scope 已授权。白名单只授权目标映射，不授予凭证权限。

## 错误处理

- `auth_failed`：检查应用身份配置/鉴权服务；不输出 secret。
- `permission_denied`：联系应用管理员核准并发布所需 scope，或核实应用在群内；禁止自动回退 Webhook。
- `failed`：查看 code/msg、allowlist 与输入内容；确认接收 ID 不被泄露。
- `unknown`：结果不确定；先用同一 UUID 对账，禁止生成新 UUID 盲发。
- `dry_run`：尚未发送，不能描述为已投递。

详见 [Notify Connector README](../../connectors/notify/README.md)。
