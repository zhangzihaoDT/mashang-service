---
name: refresh-and-analyze
description: 退休的 Superagent Ticket refresh_snapshot 工作流。V3 当前不支持该组合入口；仅在用户明确要求迁移/恢复时用于审计，不可作为正常刷新或查询入口。
status: retired
metadata:
  status: retired_external_contract
---

# 退休的外部 Snapshot 工作流

本 Skill 原先依赖外部 Superagent 的 `business_job(operation=refresh_snapshot)`、Ticket snapshot 和 `continue_snapshot`。V3 Independent Rebuild 已明确断开 Scheduler 与 DSH-superagent；仓内没有提供等价的 `business_job` 工具或 Ticket 版本化快照组合操作。因此该旧调用契约**不可在当前仓内宿主使用**，不得被当成可调用生产能力，也不得尝试恢复外部宿主关系。

此 Skill 保留仅作迁移审计与历史说明：

- 用户要刷新：使用仓内受控 `jobs.cli` / `jobs.production` 中现有固定 Job；先按授权确认目标和副作用，失败不自动重试。
- 用户要查询：使用对应只读 CLI 或固定 Job；使用 V3 已提供的只读 Ticket snapshot 时，必须由授权调用方先准备快照，仓内当前不提供 Superagent Ticket 创建器。
- 刷新与查询的组合能力在另行设计、授权和测试前不处于 discoverable/callable 状态。

原有 `refresh_snapshot` 指令和依赖其 `snapshot_path` 的说明已删除，避免误导 Agent 执行。升级前的历史规范不应作为现行运行契约。
