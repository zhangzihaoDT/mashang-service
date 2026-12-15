# mashang-service

面向汽车业务的 AI-first 生产资料库。Agent 是第一消费者，应用也可直接复用同一套数据、定义、分析经验和计算。

## 从业务问题开始

分析「最近两周 LS8 锁单是否下降」时，先确定 LS8 指车系还是代际，选择两个等长且数据完整的窗口。用订单主表核对总量，再按车型和城市拆分贡献。仅有订单分布时，无法确认渠道投放或竞品变动的因果影响。

| 资产 | 订单分析 | 上险市场分析 |
|---|---|---|
| Data | [登记](data/contracts/dataset_registry.py) · [读取](data/loaders/orders.py) | [表与查询契约](data/contracts/query_catalog.json) · [版本校验](data/loaders/market.py) |
| Knowledge | [代际与上市](knowledge/rules/business_definition.json) · [指标](knowledge/metrics/metrics.json) · [配置](knowledge/rules/config_semantics.json) | 车型、动力别名和表粒度随查询契约维护 |
| Skill | [订单判断](skills/order-analysis/SKILL.md) | [查询选择与解释](skills/automotive-sales-query/SKILL.md) |
| Operator | [上市锁单与配置占比](operators/orders/) | [查询引擎](operators/market/automotive_query.py) |
| Connector | [飞书鉴权](connectors/feishu/auth.py) | 本地只读查询无需外部连接 |
| Plugin | [订单分析](plugins/automotive-order-analysis/README.md) | 目前通过 Job 和本地命令交付 |

## 只读使用

从仓库根目录使用已配置的 Python 环境和获授权的本地数据。以下命令不会刷新数据或推送消息。

```sh
.venv/bin/python -m apps.cli.orders.daily_lock_count --help
.venv/bin/python -m apps.cli.orders.lock_distribution --help
.venv/bin/python -m apps.cli.orders.presale_intention_funnel --list
.venv/bin/python -m apps.cli.orders.launch_lock_summary --help
.venv/bin/python -m apps.cli.orders.order_config_mix --help
.venv/bin/python -m jobs.cli --job auto-dataset-status --job-param 'request={}' --format json
```

上市锁单和配置占比要求已验证的副本快照。上险查询先检查可用月，再按 Skill 选择查询。Job 回执见 summary_json，失败时保留错误码与可用范围。

## 工程与运行

[Agent 工作协议](AGENTS.md) 规定授权、取证与验证方式。[命令](apps/cli/) 负责组合，[Jobs](jobs/README.md) 约束执行，[工作区](workspace/README.md) 用于实验，[文档](docs/README.md) 记录维护流程。[本地工具](support/README.md) 负责识别、转换与渲染。[跨资产评测](eval/run_eval.py) 从根目录运行。宿主只负责发现与调用。生产数据仍在 `dataset/`，本地环境和凭证不入库。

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
- 新增本地日志、下载、项目缓存、运行状态和临时文件分别使用 `.local/` 下的 logs、downloads、cache、state 和 tmp，按需创建，不提交。研究在 workspace，交付在 outputs。保留调度器使用的 logs 和生产回滚依赖的 scratch/config_export，待消费方和恢复路径核验后再切换。

## 兼容与退出

归档报告中相对引用的样式和图片仍经 workspace/templates 和 workspace/assets 链接到 support/reports。所有依赖报告完成资源内嵌或引用替换并验证离线展示后，删除这两个链接。

| 临时工程位置 | 退出条件 |
|---|---|
| [Shared 的四个外部兼容链接](shared/README.md) | 已登记的外部读取方切到新路径，核对文件摘要、定义版本与回放结果 |
| dataset/updater 下的登记入口 | 生产根目录预检和更新器完成路径验证，生产数据位置保持不变 |
| workspace 下的旧命令、业务脚本链接、监控导入和回执模块 | 调用方完成切换，快照结果、错误码、命令及调度依赖均经核验 |
| OpenCode 技能发现链接和技能下的旧引擎、目录文件链接 | 宿主能独立发现技能且外部调用方已停用旧脚本路径，再移除对应链接 |

每批迁移检查新增旧路径引用与未退出原因。P4 核验外部依赖，P5 对照评审前逐项清除已满足条件的兼容入口。未核验的依赖阻止对应入口退役。详见 [迁移记录](docs/architecture/agent-first-architecture-migration-v3.md)。
