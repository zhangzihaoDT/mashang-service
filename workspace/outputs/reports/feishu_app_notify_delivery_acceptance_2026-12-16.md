# Feishu App Notify Connector · 离线交付验收回执

日期：2026-12-16

范围：mashang-service V3.0.0 现有 `connectors/notify` 的 `feishu_app` Provider 建设。

## 建设完成项

- 在 Notify Provider 注册 `feishu_app`，复用 `connectors/feishu/auth.py` tenant token 获取能力。
- 扩展 `NotifyRequest` / `NotifyResult`、Python API 和 CLI：群聊别名、文本、富文本 post、UTF-8 内容文件、UUID、明确发送开关、message_id/chat_id/create_time 回执和失败状态。
- 真实发送仅能解析本地 JSON 白名单 alias，收件类型限定为 `chat_id`；Provider 不做群发现、邀请或任意 ID 投递。
- Provider 默认 dry-run；dry-run 在授权前返回，不获取 token、不联网。真实写操作须同时 `send=True`、`dry_run=False`；CLI 通过 `--send` 显示表达。
- 超时/网络错误/服务器不确定状态标为 `unknown`，不自动重试并保留 UUID；限流失败不自动重试。API base 在生产调用限制为 Feishu/Lark 官方 HTTPS 主机。
- 保留既有 Webhook 和 Mock 逻辑及消费者，不做迁移。
- 新增 `skills/feishu-notification/SKILL.md`，更新 Connector README、README Discovery 表、AGENTS Discovery 表和验证范围契约。

## 离线工程验收

- Notify 模块测试：`connectors/notify/tests/`，假 HTTP 注入；测试覆盖 dry-run 离线、白名单拒绝、text/post、内容文件、回执、UUID、权限错误、超时未知与限流不重试。
- 实际验证命令与结果见最终验收报告中的 `make verify-scope` / `make verify`。

## 外部生产验收（未执行）

- 本轮未调用飞书 token API、未向任何群聊发送消息，也未验证真实应用 scope、群聊成员权限或网络投递。
- 没有端到端生产发送验收。`.env` 中存在应用变量不等于已获所需权限；生产验收须另行明确授权，先 dry-run 核对预览和白名单目标，再按一次一授权执行。

## 变更文件清单

以 `git status --short` 的本次 `VERIFY_CHANGED` 文件列表为准；交付范围包括 Provider、schema/service/registry、离线测试、Skill、权威说明及验证契约。
