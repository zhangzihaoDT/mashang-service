# mashang-service

面向汽车业务的 AI-first 生产资料库。Agent 是第一消费者，应用也可直接复用同一套数据、定义、分析经验和计算。

## V3.0.0 正式基线

V3 Independent Rebuild 已完成，`main` 以 V3 独立架构作为正式建设基线，并进入 Usage-driven Development。六类核心资产为 Data、Knowledge、Skill、Operator、Connector 和 Plugin；Agent 按 Discovery Scope 从权威目录发现资产，应用复用同一份实现。

旧架构与临时兼容层已退出。项目可从仓库独立安装、验证和运行。**External Runtime Retirement V1.0（2026-12-21）已退役项目内部常驻 Scheduler 和 DSH-superagent；现有两条 DSH 原生自动化任务及其底层业务入口保持不变。** 历史验收见 [V3 Production Activation](docs/releases/v3-production-activation-2026-12-17.md) 和 [External Runtime Retirement V1.0](docs/releases/external-runtime-retirement-v1.md)。宿主发现链接不启动任务。

## 从业务问题开始

分析「最近两周 LS8 锁单是否下降」时，先确定 LS8 指车系还是代际，选择两个等长且数据完整的窗口。用订单主表核对总量，再按车型和城市拆分贡献。仅有订单分布时，无法确认渠道投放或竞品变动的因果影响。

| 资产 | 订单分析 | 上险市场分析 |
|---|---|---|
| Data | [登记](data/contracts/dataset_registry.py) · [读取](data/loaders/orders.py) | [表与查询契约](data/contracts/query_catalog.json) · [版本校验](data/loaders/market.py) |
| Knowledge | [代际与上市](knowledge/rules/business_definition.json) · [指标](knowledge/metrics/metrics.json) · [配置](knowledge/rules/config_semantics.json) | 车型、动力别名和表粒度随查询契约维护 |
| Skill | [订单判断](skills/order-analysis/SKILL.md) | [查询选择与解释](skills/automotive-sales-query/SKILL.md) |
| Connector skill | [飞书单向通知](skills/feishu-notification/SKILL.md) | 使用 Notify Connector、白名单和 dry-run 发送文本/Post |
| Operator | [上市锁单与配置占比](operators/orders/) | [查询引擎](operators/market/automotive_query.py) |
| Connector | [飞书鉴权](connectors/feishu/auth.py) | 本地只读查询无需外部连接 |
| Plugin | [订单分析](plugins/automotive-order-analysis/README.md) | 目前通过 Job 和本地命令交付 |

## Python 环境

[pyproject.toml](pyproject.toml) 声明直接依赖和 Python 版本，[uv.lock](uv.lock) 固定解析结果。CI 使用 uv 0.7.9 和 Python 3.11，本机也验证 Python 3.13。项目按源码目录运行。先安装 uv 和目标 Python 解释器。全新检出后，在根目录执行以下命令。

```sh
uv lock --check
uv sync --locked --python 3.11
uv pip check --python .venv/bin/python
```

已有可用的 `.venv` 时，先设置 `export UV_PROJECT_ENVIRONMENT="$PWD/.local/envs/locked"`，再运行前两条命令。检查与执行都用 `"$UV_PROJECT_ENVIRONMENT/bin/python"` 替换 `.venv/bin/python`。Make 命令传入 `PYTHON="$UV_PROJECT_ENVIRONMENT/bin/python"`。同步会调整目标环境中的包。

- 默认安装业务依赖及开发工具 pytest、Ruff。仅运行应用时可加 `--no-dev`。
- 严格研究格式校验可加 `--group study-validation`，Tableau Hyper 恢复可加 `--group data-recovery`。安装工具不授予数据访问或更新权限。
- 修改声明后运行 `uv lock`，审查版本差异并一同提交声明和锁文件。常规安装使用 `--locked`，禁止隐式更新锁文件。
- 按任务另备系统工具。静态图导出需要 Chrome，正式文档渲染需要 Pandoc 与 WeasyPrint 的系统库，部分发布入口使用 lark-cli。数据文件、凭证和浏览器均不随 Python 环境安装。

## 只读使用

从仓库根目录使用已配置的 Python 环境和获授权的本地数据。以下命令不会刷新数据或推送消息。

```sh
.venv/bin/python -m jobs.cli --list --format json
.venv/bin/python -m jobs.cli --describe auto-dataset-status --format json
.venv/bin/python -m apps.cli.orders.daily_lock_count --help
.venv/bin/python -m apps.cli.orders.lock_distribution --help
.venv/bin/python -m apps.cli.orders.presale_intention_funnel --list
.venv/bin/python -m apps.cli.orders.launch_lock_summary --help
.venv/bin/python -m apps.cli.orders.order_config_mix --help
.venv/bin/python -m jobs.cli --job auto-dataset-status --job-param 'request={}' --format json
```

已登记的只读 Job 是 Agent 常规入口（发现/契约见 [Job Catalog](docs/jobs/job_catalog.md)）；上面的
`apps.cli.orders.*` 为未登记 Job 的独立工具。上市锁单和配置占比要求已验证的副本快照。
上险查询先检查可用月，再按 Skill 选择查询。Job 回执见 summary_json，失败时保留错误码与可用范围。

## 工程与运行

[Agent 工作协议](AGENTS.md) 规定授权、取证与验证方式。[命令](apps/cli/) 负责组合，[Jobs](jobs/README.md) 约束执行，[工作区](workspace/README.md) 用于实验，[文档](docs/README.md) 记录维护流程。[本地工具](support/README.md) 负责识别、转换与渲染。[跨资产评测](eval/run_eval.py) 从根目录运行。宿主只负责发现与调用。生产数据位于 `data/production/`，本地环境和凭证不入库。

日常管道仅涵盖订单和下发线索，观察同步预检用 `make observe-dry-run`。销售监控预检用 `make sales-monitor-dry-run`。指定代际预售快照与当前阶段监控口径不同。刷新、同步、发送或变更调度前须单独获得授权。MIIT 管线由平级 mashang-miit 维护。

## 资料存放

| 目录 | 内容 | 示例 |
|---|---|---|
| `.local/` | 软件运行过程产生的资料 | 日志、缓存、下载暂存、运行状态、临时文件 |
| `workspace/` | 业务研究过程产生的资料 | 假设、试算、实验、草稿和研究证据 |
| `outputs/` | 正式交付的业务成果 | 已核验的报告、图表和结果表 |

按用途判断归属。研究预览保留在课题目录，确认交付后再把定稿写入 outputs。历史存量和外部约定的路径逐项核验。检索范围见 [Agent 工作协议](AGENTS.md)。

## 宿主和本地运行资料

- `.agents/` 声明插件来源，`.opencode/` 适配命令和技能发现，`.dsh/` 保留既有宿主链接。项目技能只在 [skills](skills/) 维护，插件只在 [plugins](plugins/) 维护。仓外上游技能独立维护。
- `.git/`、`.github/`、`.venv/` 和 node_modules 保持工具约定。工具管理的 `.playwright-mcp/`、`.pytest_cache/`、`.ruff_cache/` 和 Python 缓存按需重建。清理前核验运行依赖和留存价值，截图与下载原件不能按缓存处理。
- 新增本地日志、下载、项目缓存、运行状态和临时文件分别使用 `.local/` 下的 logs、downloads、cache、state 和 tmp，按需创建，不提交。研究在 workspace，交付在 outputs。

## 独立运行

External Runtime Retirement V1.0（2026-12-21）已退役旧 Scheduler 宿主、项目内部常驻 Scheduler 和 DSH-superagent；不得恢复 `make sales-scheduler`、旧 LaunchAgent 或宿主自动调用。现有 DSH 原生自动化任务及其业务执行入口仍由 DSH schedule、apps 和 Jobs 提供。宿主发现链接不启动任务。其他受控执行见 [Jobs](jobs/README.md)，只读查询见上方示例。数据位置由 [Data](data/README.md) 维护。更新器、调度和外部发布须单独授权。
