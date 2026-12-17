# V3 Capability Consumption Audit · 问题清单（审计基线）

**日期**：2026-12-16  
**范围**：仓库内部生产能力消费链路；审查 Canonical Skills、CLI、Jobs、Connectors、OpenCode 与 DSH 投影、插件发现和路径/配置契约。  
> **复核更正**：独立新 Session 发现 `monthly-market-report` 的 runner/config 实际存在且测试通过；本文已将其从误判的 retired 更正为 active（修复路径并补 DSH 投影）。`refresh-and-analyze` 仍为 retired。
**明确排除**：不恢复 Scheduler 或 DSH-superagent 外部运行关系；不以 Connector 重构为目标。

> **2026-12-17 升级**：Capability Consumption Matrix 已从六维升级为七维，新增 **Efficient**。当前口径见 [capability-maturity-v1.md](capability-maturity-v1.md)；本文其余内容保留为 2026-12-16 的六维审计基线原文。

> 本文是先行审计基线，不记录后续修复。本文件提交后，修复需另一个提交，以保留“先审计、后改造”的边界。

## 1. 审计口径

矩阵列定义：

- **Implemented**：存在仓内 canonical 实现，或明确记录的仓外只读能力来源。
- **Tested**：存在相关自动化/契约测试，且当前仓库回归可运行；仅有文档说明不算。
- **Discoverable**：Agent 宿主具有有效且可恢复的发现投影，或仓内有受支持入口并被宿主索引。
- **Configured**：消费所需运行配置/能力映射已被描述并可校验。需要本机私密配置的能力，按“仓内声明契约、私密配置不提交”判断；实际本机配置另列证据。
- **Callable**：有明确可执行的 CLI、Job、Command 或 Skill 调用契约。
- **Verified**：存在生产或隔离消费验收证据；静态链接存在、单测通过不等于 Agent 新会话实际可发现/调用。

`是`、`否`、`部分`、`未验证` 为本次仓库静态审计状态。Verified 严格要求本轮/可复现的新会话证据。

## 2. Capability Consumption Matrix

| 能力族 | Canonical 实现与入口 | Implemented | Tested | Discoverable | Configured | Callable | Verified | 主要问题/证据 |
|---|---|---:|---:|---:|---:|---:|---:|---|
| 订单/锁单分析 | `operators/orders`、`apps/cli/orders/*`、`jobs/`、`skills/order-analysis`、Codex 插件 | 是 | 是 | 部分 | 部分 | 是 | 未验证 | OpenCode 有 Skill 链接；DSH 缺少 `order-analysis` 投影。插件 marketplace 已登记，但独立新会话未做行为验收。 |
| 刷新后只读分析 / Snapshot | `jobs/production.py`、`jobs/snapshot.py`、`skills/refresh-and-analyze` | 是 | 是 | 部分 | 否 | 部分 | 未验证 | Skill 指令仍要求 Superagent `business_job` / Ticket `refresh_snapshot`，但仓库明确断开 DSH-superagent；这是旧外部调用契约，不是当前本地入口。 |
| 汽车上险查询 | `operators/market/automotive_query.py`、`jobs/automotive_sales.py`、`auto-*` Jobs、`skills/automotive-sales-query` | 是 | 是 | 是 | 部分 | 是 | 未验证 | DSH/OpenCode 均有链接；Skill 文案仍写“DSH SuperAgent 宿主授权”，当前宿主断开，调用说明与仓内 jobs.cli 并存。 |
| 预售/上市稳定深度分析 | `workspace/research_scripts/launch_deep_dive.py`、`skills/vehicle-launch-deep-dive` | 是 | 是 | 是 | 是 | 是 | 未验证 | DSH/OpenCode 有投影；新会话实际消费未验。 |
| CPCA 市场零售简报海报 | Job、`apps/market/cpca_market_retail_poster.py`、`skills/cpca-market-retail-poster`、OpenCode command | 是 | 是 | 是 | 部分 | 是 | 未验证 | DSH/OpenCode 有 Skill；OpenCode command 固定使用 `python -m jobs.cli`，与仓库 `.venv/bin/python` 约定不一致；新增入口多份维护。 |
| 图表/图示路由 | `support/diagram`、`skills/mashang-diagram`、OpenCode `/diagram` | 是 | 是 | OpenCode 是；DSH 未声明 | 部分 | OpenCode 是 | 未验证 | `.opencode/skills/diagram-design` 是仓外链接；`.opencode/integrations/diagram-design.md` 中目录示意与真实结构不完全一致；非仓内依赖需显式外部可用性检查。 |
| 外部网页搜索 | `connectors/search`、`skills/doubao-search` | 是 | 是 | OpenCode 是；DSH 未声明 | 部分 | 是 | 未验证 | Skill 标记 `compatibility: opencode`，DSH 不可消费；API key 和 endpoint 依赖本机 `.env`，CI 不可验证真实联网。 |
| 用户画像洞察 | `apps/orders/user_profile.py`、`skills/launch-user-profile-insights` | 是 | 部分 | OpenCode 是；DSH 未声明 | 部分 | 是 | 未验证 | Skill 指向已有报告和脚本，但需运行时订单数据；没有单独入口验收矩阵。 |
| 月度市场报告 | `workspace/research_scripts/market_report/run_monthly_market_report.py`、`workspace/configs/monthly_market_report_queries.yaml`、`skills/monthly-market-report` | 是 | 是（`tests/service/test_monthly_market_report.py`） | OpenCode 是；DSH 未声明 | 部分 | 是 | 未验证 | runner/config 实际存在，dry-run 与测试可运行；Skill 仍引用过时相对路径（`configs/`、`utils/*`），需修正后补 DSH 投影。原审计误判为缺失，已按独立 Session 复核更正。 |
| 品牌化 HTML 报告 | `support/reports/render_html_report.py`、`skills/branded_html_report` | 是 | 是 | OpenCode 是；DSH 未声明 | 部分 | 是 | 未验证 | README/Skill 用裸 `python`，与 `.venv/bin/python` 根协议不一致；Skill 的 `support/reports/assets/brand/brand_palette.json` 子路径可能不存在，真实资源需以 canonical 定位。 |
| 正式文件渲染 | `support/documents/render_official_document.py`、Makefile、`skills/official_document_render` | 是 | 是 | OpenCode 是；DSH 未声明 | 部分 | 是 | 未验证 | 同一 Skill 提供 CLI 和 Makefile 两套调用；默认依赖可选系统级 pandoc/字体，未在宿主发现声明中标出环境前提。 |
| 飞书应用消息通知 | `connectors/notify`、`skills/feishu-notification`、若干消费 App | 是 | 是 | OpenCode 是；DSH 未声明 | 未验证（本机 allowlist 未配置） | 是 | 未验证 | Canonical Skill 明确要求 allowlist；本机 `FEISHU_APP_RECIPIENTS_FILE` 当前缺失。不得把 Connector 可导入视为可发送。 |
| 试驾/门店/线索/库存/配置及数据维护 CLI/Jobs | Apps、`data/updater`、`jobs/production.py`、Makefile | 是 | 是 | 仅仓内目录/Job list；宿主未统一发现 | 部分 | 是 | 未验证 | Canonical 能力多散落 Makefile、CLI、Jobs，无 machine-readable 能力注册索引供 Skills/宿主投影消费；调用契约重复维护。 |
| 静态应用发布 | `connectors/static_web_publishing`、Makefile、App `README/deploy.json` | 是 | 是 | OpenCode Skill 未声明；仓内文档可发现 | 部分 | 是 | 未验证 | 部署配置按 App 本地声明；Agent Skill 没有统一入口/确认边界索引。 |

## 3. 已确认问题清单

### P0 — DSH 发现投影不完整

- 12 个 Canonical Skills 中，11 个 active、1 个 retired（`refresh-and-analyze`）。
- `.dsh/skills/` 在审计时仅投影 3 个：“`automotive-sales-query`、`cpca-market-retail-poster`、`vehicle-launch-deep-dive`”，缺 8 个 active 投影。
- OpenCode 投影 11 个仓内 Skills，唯一缺少 active 的 `feishu-notification`；另有一个有效仓外上游 `diagram-design`，不能和仓内 Canonical 列表混淆。
- 当前没有统一投影生成/一致性检查脚本；链接历史上人工创建，后续新增 Skill 容易复发消费断层。

### P0 — 失效/过时调用契约

- `skills/refresh-and-analyze/SKILL.md` 要求 `business_job`、`refresh_snapshot` 和 Ticket `snapshot_path`，但 `docs/releases/v3.0.0.md` 明确 Scheduler 与 DSH-superagent 已断开。仓内现有 `jobs.production` 与 `jobs.snapshot` 不能直接满足该 Skill 的外部组合协议，Skill 在当前宿主不可调用。
- `skills/monthly-market-report/SKILL.md` 的 runner/config 实际存在且测试通过；Skill 仍有过时的 `configs/` 与 `utils/*` 引用，且缺 DSH 投影。应修正路径后纳入投影，而不是退休或重建。
- OpenCode 海报 command 使用裸 `python`，不符合仓内明确使用 `.venv/bin/python` 的调用约定。

### P1 — 配置/运行依赖语义不清

- `opencode.jsonc` 只配置 Playwright MCP；没有统一定义仓内能力索引/命令或能力注册校验机制。
- DSH 目录仅有 Skill symlink，无仓内可见配置；本次审计不推断其宿主外部授权是否可用。
- 本机 `.env`、飞书 allowlist、外部 `diagram-design` checkout、系统 pandoc/字体/API scope 不可通过 Git 静态证明。
- `apps/cli/` 和 23 个 Jobs 并非都被 Skill/宿主明确映射；`Makefile` 命令又与 Job 和脚本重复，可发现性由多个文档维护。

### P2 — 一致性/可验证性不足

- 现有 `tests/service/test_root_cleanup.py::test_discovery_links_only` 只验证 Git 里的链接可解析和目标大致位于 `skills/`，不检查投影完整性、目标名与 canonical 目录一致、外部依赖例外、失效 Skill 引用、运行配置声明或调用入口存在性。
- 没有 `Capability Consumption Matrix` 的机器可读来源，矩阵中的状态依赖人工审计。
- `docs/` 中对 V3 六类资产的描述是架构说明，不形成 Canonical Skill → CLI/Job → host projection → verification 的完整有向映射。

## 4. 修改边界建议（审计后续）

1. 建立单一 machine-readable capability manifest：声明 canonical asset、生产入口、Jobs、宿主投影、必要运行配置、测试/verification target、外部依赖和授权/副作用类别。
2. 用生成器创建 `.dsh/skills` 和 `.opencode/skills` 的仓内链接；保留明确 allow/deny/exception 列表（如 upstream `diagram-design`），生成结果可重复且不改写 canonical Skill。
3. 建立 checker：检查全部 Canonical Skills 投影、链接内容/位置、Manifest 引用目标存在、Job/CLI/Make target 存在、Skill 声明的关键配置路径可解析；外部私密/仓外依赖标记为 `runtime-only`，不得要求 CI 暴露凭证。
4. 在 `make verify` 中增设静态能力消费目标；在 AGENTS 中规定新增能力必须先登记 manifest、再生成宿主投影、最后添加/继承验证。
5. 逐个修正过时 Skill/Command：刷新后分析需迁移到仓内 snapshot/job 契约或明确降级为不可调用/退休；月报 Skill 保留 active 并修正路径后投影；海报 command 固定项目 Python。
6. 最终使用隔离的新 Session 读取一个 OpenCode canonical Skill 与一个 DSH 已投影 Skill，并执行只读/无副作用的 smoke；外部发送/刷新仍不得自动执行。

## 5. 提交边界

此审计基线仅保存矩阵与问题清单。后续实施应单独提交，避免将审计发现与修复混为一体。

建议审计提交信息：`docs(audit): record V3 capability consumption gaps`

建议实施提交信息：`feat(capabilities): generate and verify host projections`

## 6. 当前不可静态证实项

- DSH/OpenCode 新 Session 中 Skill 是否实际被宿主检索、优先级如何、Agent 能否遵循特定调用契约，需要显式新 Session 验证；本文件不把符号链接存在等同于真实可发现。
- 真实 Tableau、飞书发送、Volcengine 搜索、海报模型生成等外部操作均不在本审计里执行；认证与权限只以本地契约和测试说明，不声明生产端到端已验证。
- 飞书 allowlist、`.env` 值或外部系统权限不读取、不写入 Git；本轮只确认 `FEISHU_APP_RECIPIENTS_FILE` 当前会话未配置。
- 仓外 `diagram-design` symlink 按现有 integration 说明属显式 upstream 消费；其 path 存在只代表此工作站 checkout 可用，不能代表其他 checkout 均可用。

## 7. 来源与范围

静态审计基于 2026-12-16 工作树：`skills/*/SKILL.md`、`apps/cli/`、`jobs/config/jobs_config.json`、`Makefile`、`.dsh/skills/`、`.opencode/skills/`、`.opencode/commands/`、`opencode.jsonc`、`plugins/automotive-order-analysis`、`connectors/`、AGENTS 指南及相关 tests。未扫描 node_modules、生产数据内容、`.env` 凭证或外部运行时日志。

EOF
