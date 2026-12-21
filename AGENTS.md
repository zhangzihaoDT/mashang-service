# mashang-service · Agent 工作协议

从仓库根目录启动。先确认任务来源、业务问题、时间范围和授权，再选择资料。Agent 和应用消费同一份权威实现。

## Discovery Scope · 默认发现范围

| 任务 | 检索范围 |
|---|---|
| 业务问题 | 优先从下表选择 data、knowledge、skills、operators、connectors、plugins 中相关的入口 |
| 执行命令或 Job | 按需查看 apps、jobs |
| 业务研究 | 只进入 workspace 中相关课题，草稿、试算和研究证据留在这里 |
| 交付或核对成果 | 只访问 outputs 中指定的正式业务成果 |
| 维护或验证 | 按需查看 docs、eval、tests 和相关 support 工具 |
| 宿主维护 | 只核对 .agents、.dsh、.opencode 中相关配置和链接，修改权威源 |
| 运行诊断 | 只查 .local 中相关日志、状态或缓存，避免输出凭证和会话内容 |

从根目录显式限定搜索路径。例如核对锁单口径可用 `rg -n '锁单' knowledge/metrics knowledge/rules skills/order-analysis`。按引用逐步扩展，不默认全仓搜索、启用隐藏文件搜索或跟随符号链接。不要递归探索 .git、.venv、node_modules、工具缓存和生产数据目录。维护 CI 时定向读取 .github 中相关工作流。

发现范围用于减少检索和上下文消耗，不授予或撤销访问权限。Git 忽略规则只影响版本管理。实际读写、外部调用和发布仍须核对任务授权与运行环境权限。

数据目录边界：`data/production/` 为活跃生产数据及必要的生产支持资料，是默认发现范围；`data/archive/` 为历史冻结数据，不属于默认发现范围，历史数据不得用于当前业务判断；`data/production/TP&MIX-ways/staging/` 为内部事务和备份资料，不属于普通业务发现范围。`data/production/dataset_registry.json` 是每次刷新后生成的运行时登记表，记录登记数据集的新鲜度与刷新状态，可直接读取；它和实际数据均不进入 Git。

## 按问题发现资产

| 需要确认什么 | 从哪里开始 | 维护边界 |
|---|---|---|
| Data 有哪些事实，能否读取 | 先读运行时登记表 `data/production/dataset_registry.json`；静态定义看[数据登记](data/contracts/dataset_registry.py)和[读取器](data/loaders/) | 字段、粒度、来源、完整性、版本 |
| Knowledge 如何定义 | [业务规则](knowledge/rules/)、[指标](knowledge/metrics/) | 实体、术语、规则、方法及适用范围 |
| Skill 怎样判断 | [订单分析](skills/order-analysis/SKILL.md)、[上险查询](skills/automotive-sales-query/SKILL.md) | 分析顺序、证据要求、歧义与反例 |
| Operator 怎样计算 | [代际识别](operators/series_group_logic.py)、[订单](operators/orders/)、[上险](operators/market/) | 可复用计算与异常语义 |
| Connector 如何访问外部环境 | [连接器](connectors/) | 身份、协议与访问边界，凭证留在本地 |
| Plugin 怎样交付 | [订单分析插件](plugins/automotive-order-analysis/README.md) | 组合资产，声明依赖和使用方式 |
| 飞书消息怎样交付 | [通知 Skill](skills/feishu-notification/SKILL.md) · [Notify Connector](connectors/notify/README.md) | 标准订单日报/每日业务数据观察走既有 `feishu_webhook`（canonical 入口 `observe-sync`）；其他临时消息走 `feishu_app` 单向 text/post，本地白名单、dry-run 和逐次授权；两渠道互不回退 |

## 执行与取证

1. 先核对数据新鲜度、可用月份、字段和去重粒度。消费登记数据集前，先读取 `data/production/dataset_registry.json` 中对应 key 的 `data_asof`、`file_mtime` 和 `refresh_status`；登记表不存在或字段缺失时再用 `make data-status` 核对。生产文件位于 `data/production/`，按登记路径只读，禁止猜路径、移动原件或从工作区拼接数据路径。历史冻结数据位于 `data/archive/`，仅在历史复现、审计或明确授权的任务中显式使用，并注明历史口径。
2. 订单区分车系和代际。按 [业务定义](knowledge/rules/business_definition.json) 的 series_group_logic 归类，time_periods 下对应代际的 start 为预售日、end 为正式上市日。禁止用最早锁单推断上市日。核对 [指标](knowledge/metrics/metrics.json) 和 [选配语义](knowledge/rules/config_semantics.json)。受管查询先验证快照和定义版本，只用随快照固定的规则，缺失即报错。
3. 优先复用现有只读命令。追问沿用未被替换的时间、实体和过滤条件，口径有歧义时澄清。上险缺月与无匹配分别报告，不补零。结论附数据来源、统计截止、窗口、过滤、口径和局限，区分事实与推断。
4. CLI 只解析参数、组合资产和展示。受控执行由 [Jobs](jobs/README.md) 限制入口、参数与副作用。已知任务按 Skill 的直接路由调用，**不要先 `--list` / `--describe` / 读 README**；仅当任务未知或契约不确定时才用 `python -m jobs.cli --list --format json` / `--describe JOB_ID`，完整目录见从 jobs_config 生成的 [Job Catalog](docs/jobs/job_catalog.md)。按 [Result Contract](jobs/result_contract.py) 返回 scope、result、followup_context 和错误。检查外层执行状态与内层业务状态，部分成功须列明缺口。
5. 研究与实验在 [workspace](workspace/AGENTS.md)。一次性研究可只交付结果。发现可复用缺口时按上表选择资产，更新唯一来源、使用说明和相应验证。不得另建平行实现或在 CLI、Job、宿主配置内堆积业务规则。
6. 新增/修改面向 Agent 的生产能力时，先维护 Canonical Skill/实现，再登记 [Capability Consumption Registry](support/capabilities/registry.json)：声明 status、CLI/Job、运行配置类型、side effect、测试和 host projection。使用 `make capabilities-generate` 生成 `.dsh/skills` / `.opencode/skills` 链接及矩阵；运行 `make capabilities-check` 和 `make verify`。不得手工复制 Skill 内容、另建第二业务实现、把 `runtime-only` 配置写入 Git，或将 retired/unavailable Skill 投影为可发现入口。外部 upstream、私密配置和宿主授权必须作为 exception/runtime-only 明确登记，不能由链接存在推断 `Verified`。跨仓库能力变更还须使用[独立 Session 验证清单](support/capabilities/independent-session-check.md)验收实际消费。迭代中不得恢复已退役的旧 Scheduler 宿主、项目内部常驻 Scheduler 或 DSH-superagent，也不得引入新的调度框架；现有 DSH 原生自动化任务及其业务执行链路保持不变，见 [External Runtime Retirement V1.0](docs/releases/external-runtime-retirement-v1.md)。

口径冲突时列明来源与影响，解决前不得合并结果。历史案例只能作为线索。城市拆分要注明上牌城市或门店城市，并将未知城市计入总量核对。可用 `.venv/bin/python apps/cli/data_dictionary.py --metric 锁单 --format json` 反查指标。

## 授权和运行安全

- Plugin 与 Data 独立版本化。插件不携带生产数据或凭证，安装不授予数据访问权。独立交付须另验安装和授权读取。

- External Runtime Retirement V1.0（2026-12-21）已退役旧 Scheduler 宿主、项目内部常驻 Scheduler 和 DSH-superagent。不得恢复 `jobs/scheduling` 调度实现、`make sales-scheduler`、旧 LaunchAgent、宿主自动调用或常驻调度入口。现有 DSH 原生自动化任务及其底层 apps/jobs/skills 业务能力保持有效；外部业务任务不得修改代码、配置、规则、依赖或测试。遇阻说明原因，交由独立开发任务处理。
- 用户直接授权的开发或研究仅覆盖指定范围。生产写入、数据刷新、飞书发送、常驻调度和权限变更须另有明确授权。发送前执行对应 dry-run，核验新鲜度、口径、收件范围和预览，过期数据默认阻断。预览不授予发送权限。
- 保留 .env、.venv、原始数据及运行目录（含 `data/archive/`）。禁止提交密钥、会话、下载原件、生产数据或归档数据。MIIT 采集归平级 mashang-miit。Hub 和两代旧 Runtime 已退役。
- 从根目录先运行 `make verify-scope` 再运行 `make verify`。有并行改动时两步传入相同的 VERIFY_CHANGED 文件列表。按 [验证契约](support/verification/README.md) 限定范围，避免重复执行。改动发布入口时核对旧调用与新入口的业务结果和错误契约。

退役能力冻结在 `docs/archive/skills/`，仅供显式审计，不参与发现、执行、验证和维护。
