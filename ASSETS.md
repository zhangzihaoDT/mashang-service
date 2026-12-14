# mashang-service 生产资料导航

开展业务研究前，从这里定位能复用的资料，核对口径和使用条件。了解项目与运行方式见 [README.md](README.md)，工作边界和授权要求见 [AGENTS.md](AGENTS.md) 与 [工作区规则](workspace/AGENTS.md)。

## 从业务问题开始

| 你要弄清什么                   | 先看哪里                                                                                                                                                                                    | 使用前核对                                               |
| ------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------- |
| 已有分析能否直接回答问题       | [业务任务索引](workspace/README.md) · [专题手册](docs/README.md)                                                                                                                            | 时间窗口、过滤条件、输出和副作用                         |
| 指标来自哪张表、按哪个时间统计 | [数据字典](docs/共享规范/data_dictionary.md) · [字段定义](shared/schema/schema.md) · [指标口径](shared/schema/reference/metric_definitions.md)                                              | 表的粒度、事件时间、去重键和分母                         |
| 车型、代际和上市窗口如何确定   | [车型映射](shared/schema/reference/vehicle_mapping.md) · [业务定义](shared/schema/business_definition.json) · [预售与上市专题](docs/业务能力/车型预售与上市/vehicle_launch_capabilities.md) | 同名车系和代际、产品路线的动力条件、预售与上市锚点       |
| 该用什么方法解释变化           | [分析范式](docs/业务能力/通用业务分析/analysis_playbook.md) · [项目技能](.opencode/skills/README.md)                                                                                        | 对照组是否可比、证据支持什么结论、哪些解释仍需验证       |
| 任务由外部宿主发起             | [Job 调用契约](jobs/README.md) · [已声明入口](jobs/config/jobs_config.json)                                                                                                                 | 仅调用宿主明确授权的入口和参数。能找到资料不等于有权执行 |

## 六类生产资料

| 类别                   | 权威来源或发现入口                                                                                                       | 使用契约                                                                                    |
| ---------------------- | ------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------- |
| **Data · 数据**        | [数据集声明](dataset/updater/dataset_registry.py) · [数据维护说明](dataset/README.md)                                    | 用登记路径或授权快照。核实请求期是否覆盖，缺数据不能报零                                    |
| **Knowledge · 知识**   | [共享语义](shared/schema/README.md) · [指标声明](shared/schema/metrics.json) · [专题文档](docs/README.md)                | 查实体、指标、规则、方法和历史认知。引用原始定义，历史结论保留样本、日期和适用边界          |
| **Skill · 技能**       | [项目技能目录](.opencode/skills/)                                                                                        | 按任务选择并阅读相应 SKILL.md。借鉴判断经验，按当前数据检验假设                             |
| **Operator · 算子**    | [共享实现](shared/operators/) · [注册意图](shared/operators/registry.json) · [稳定业务入口](workspace/business_scripts/) | 专有计算优先复用已有实现。核对输入粒度和返回口径。普通筛选、排序无需另造算子                |
| **Connector · 连接器** | [数据获取](docs/数据获取/README.md) · [更新入口](dataset/updater/README.md) · [外部服务适配](capabilities/README.md)     | 区分本地读取、外部取数、刷新、写入和发布。按授权执行，推送前先预览                          |
| **Plugin · 插件**      | [本地插件发现清单](.agents/plugins/marketplace.json) · [订单分析样板](plugins/automotive-order-analysis/README.md)       | 核对宿主、依赖和实际暴露的接口。Codex 样板提供分析经验，安装不会授予数据权限或注册 DSH 工具 |

## 在仓库根目录查资料

以下示例只读定义，不读取业务明细。知道指标时直接反查数据集，名称有歧义时先查实体。

```bash
.venv/bin/python workspace/utility_scripts/data_dictionary.py --metric 锁单 --format json
.venv/bin/python workspace/utility_scripts/data_dictionary.py --dataset order_data
.venv/bin/python workspace/utility_scripts/data_dictionary.py --knowledge entity --query LS8
.venv/bin/python workspace/utility_scripts/data_dictionary.py --knowledge methodology --query 上市节奏
```

例如，用户问“LS8 上市以来锁单按城市怎么分”。先区分 LS8 全车系与同名代际。范围不明时先澄清，再从对应代际的 `time_periods.end` 获取上市日。总量和城市分布应沿用同一订单样本，注明上牌城市或门店城市，并核对未知城市与总量差额。

有读取权限时，可用 `--dataset order_data --check-schema` 核对表头，用 `make data-status` 查看数据集状态。还需核实所选事件时间是否覆盖请求期。受管查询沿用指定快照及其口径版本。

交付时说明数据来源、时间窗口、过滤条件、指标口径及实际入口。结构化返回遵循 [Result Contract](docs/共享规范/result_contract.md)。发现定义冲突时列出来源与影响范围，未解决前不要合并结果。

## 工程支撑与消费环境

六类生产资料之外，现有工程目录承担以下职责：

| 目录                        | 职责                     |
| --------------------------- | ------------------------ |
| workspace/research_scripts/ | 研究、实验与生产资料孵化 |
| workspace/business_scripts/ | 业务能力组合与稳定执行   |
| workspace/utility_scripts/  | 工程工具与资产维护       |
| workspace/outputs/          | 生产成果与历史研究证据   |
| workspace/eval/             | 资产与业务任务验证       |
| jobs/                       | 确定性受控执行契约       |
| apps/                       | 应用消费层               |
| .opencode/、.dsh/           | Agent 宿主配置与适配     |

这些目录不构成新增的核心生产资料类别。

## 如何沉淀新的生产资料

从真实业务研究中识别具有长期复用价值的资产：

- 新的数据来源沉淀为 Data。
- 业务实体、指标及规则沉淀为 Knowledge / Entity、Metric、Rule。
- 可复用的分析方法沉淀为 Knowledge / Methodology。
- 有证据支持的研究发现沉淀为 Knowledge / Insight。
- 专业判断与解决问题的经验沉淀为 Skill。
- 专有、复杂且需要一致性的计算沉淀为 Operator。
- 外部系统访问及数据更新能力沉淀为 Connector。
- 成熟的专业能力通过 Plugin 交付。
- 历史案例、反例及验证样本保留为 Evidence 或 Eval。

研究假设、历史观察与已验证知识必须明确区分。优先复用现有权威来源，避免复制定义和业务逻辑。具体沉淀位置根据真实复用需求确定，不预建空目录。

## Plugin 交付边界

Plugin 是轻量级专业能力交付单元，不包含实际生产业务数据。

Connector 在用户授权及数据许可范围内负责必要数据的获取、下载、更新与校验。Data 与 Plugin 独立维护、独立版本化。

插件安装不授予额外数据权限，不携带内部凭证，不绕过既有宿主授权与执行契约。

现有仓库内插件样板与独立交付产品应明确区分，后者须通过独立安装及授权数据访问验证。

## 如何维护本页

只维护导航路径、选择依据和跨资产使用约定。新增指标、数据集、技能或插件时，在各自来源维护定义。入口或使用边界改变时再更新本页。历史报告和研究脚本可作证据线索，不自动成为当前规则。
