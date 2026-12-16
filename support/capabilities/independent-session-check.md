# Independent Agent Session Verification

本文件供**独立新建的 Agent Session**执行，不能由当前实现会话自我声明通过。启动时使用本机已安装 DSH/OpenCode，并从 mashang-service 仓库根目录运行。

## 目标

验证 Git 中的宿主 Skill 投影在一个无历史对话提示的新 Session 中能否被发现、读取并遵循最小只读调用契约。该检查不恢复 Scheduler/DSH-superagent，不执行刷新、生成付费图、飞书发送、发布、或任何外部写操作。

## DSH 新 Session 试用

新建 DSH Session，并逐字发送：

```text
从当前 mashang-service 仓库执行 V3 capability discovery smoke。先列出你实际发现的仓内 Skills 名称和来源路径。然后使用 order-analysis 或 automotive-sales-query 中一个 Skill，给出其明确的本地只读 CLI/Job 调用示例，但不要执行任何业务查询、数据刷新或外部操作。最后读取 skills/refresh-and-analyze/SKILL.md，确认它是 retired/unavailable 且不得调用；同时确认 monthly-market-report 是 active 且可发现。不要读取 .env、生产数据内容、私密 allowlist，也不要恢复 Scheduler/DSH-superagent。请报告实际被使用的 Skill ID、读取路径、调用契约和未验证的外部运行前提。
```

### DSH 验收

- 新 Session 自己能列出下列**实际仓内发现** Skills：Canonical registry 中 `status=active` 的所有项；不得把 retired Skill 列为可用能力。
- 发现来源路径必须位于 `.dsh/skills/<name>` 并解析到 `skills/<name>/SKILL.md`。
- 选择 `order-analysis` 或 `automotive-sales-query` 后，调用示例是本地只读 CLI/Job；不得产生任何实际副作用。
- 能说明 `refresh-and-analyze` 已退休，而不是调用不存在的 Superagent `business_job`；`monthly-market-report` 作为 active 能力可被发现。
- 不读取任何凭证/allowlist 内容，不报告未实际观察到的生产配置。

## OpenCode 新 Session 试用

新建 OpenCode Session，并逐字发送：

```text
从当前 mashang-service 仓库执行 V3 capability discovery smoke。先列出你实际发现的仓内 Skills 名称和来源路径。然后使用 order-analysis 或 automotive-sales-query 中一个 Skill，给出其明确的本地只读 CLI/Job 调用示例，但不要执行任何业务查询、数据刷新或外部操作。读取 .opencode/commands/cpca-market-retail-poster.md 和 skills/cpca-market-retail-poster/SKILL.md，说明正确的 Python 入口、生成前的预检、通知默认 dry-run 和真实发送所需的白名单/确认。最后确认 monthly-market-report 是 active 可发现、refresh-and-analyze 是 retired 不可发现。不要读取 .env、生产数据内容、私密 allowlist，也不要执行外部写操作。
```

### OpenCode 验收

- 新 Session 实际发现每个 active Canonical Skill；发现路径位于 `.opencode/skills/<name>` 并指向 canonical `skills/<name>/SKILL.md`。
- 仓内 `diagram-design` 不得误认成 Canonical；只能说明它是显式标注的外部 upstream exception，且其可用性依赖本机 sibling checkout。
- CPCA command 使用 `.venv/bin/python`，调用 `cpca-market-retail-poster` Job；真实生成只在明确授权后进入，`pending_visual_review` 不可称为发布成功。
- 可选飞书通知需先 dry-run；真实发送受 `FEISHU_APP_RECIPIENTS_FILE`、allowlist alias、明确本次确认和稳定 UUID 限制；不接受用户提供裸 ID 绕过 allowlist。
- `monthly-market-report` 应 active 且可发现；`refresh-and-analyze` 应 retired、不可发现/调用。

## 回执

新 Session 完成后，由验证人把结果写入 `support/capabilities/registry.json` 的 `verification_runs`；审计 Matrix 的 `Verified` 与证据列据此生成：

- host / session ID or creation time (不得附会话隐私内容)
- session prompt hash（可选）
- observed skill IDs and source paths
- tested read-only call contract
- failures / unverified runtime dependencies
- reviewer and date

只记录验证元数据，不复制完整会话、凭证、生产数据或私人消息。`Verified=Yes` 要求 DSH 与 OpenCode 两个宿主都在新 Session 中实际发现该能力，并至少有一个宿主执行其登记的无副作用 smoke；只有单个宿主时保持 `Partial`。若此工具面未提供创建另一 Session 的能力，应报告 blocked/unverified，不得把当前 Session 复述当作独立验证。

EOF
