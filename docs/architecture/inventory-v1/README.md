# 业务生产资料全量盘点 V1

2026-12-14 · Service 工作树，基线 d195c50 · [架构原稿](../agent-first-business-asset-architecture-2027-v2.md) · [目录职责对照](../service-asset-map.md)

**优先修复规则引用，再评估新的交付接口。** 订单、预售、门店和库存已有能复用的定义和计算。风险集中在同名指标、不同入口的过滤差异，以及依赖路径。现有插件保留作试验样本。

## 从问题出发查清单

| 想确认什么 | 逐项清单 | 范围 |
|---|---|---|
| 仓库里有什么，哪些属于支撑或历史成果 | [文件归类](files.csv) | 785 条物理路径，含软链接和未提交样本 |
| 一张表由哪个步骤维护，哪些指标或算子声明需要它 | [正式数据集](data.csv) | 16 项，字段来自 DatasetSpec，关键字段不等同于唯一主键 |
| 本地还有哪些未直接登记的资料 | [补充资料](supplement.csv) | 160 个文件按位置和后缀分 30 组，含备份、脚本和元数据 |
| 指标用什么字段和时间 | [指标口径](metrics.csv) | 31 项 metrics 和 1 项 derived_metrics，聚合配置不能单独代替业务定义 |
| 业务、研究和工具脚本可提炼什么 | [脚本初筛](scripts.csv) | 18 个业务、72 个研究、21 个工具 Python 文件，不含包初始化 |
| 能力登记、共享算子与 Job 分别指向哪里 | [执行入口](execution.csv) | 13 条通用能力、13 条算子、23 条 Job 声明，存在重叠 |
| 具体依赖和引用来自哪里 | [关系证据](relations.csv) | 2,006 条按来源、目标及证据类型去重的静态记录 |

查一个业务问题时，先在脚本表中找实现，再在关系表按“引用方”向下查依赖，按“目标”反查使用方。例如筛选目标 data:order_data，再区分指标声明、算子声明、数据键和文件名。路径均相对仓库根。各清单是本次派生快照，不参与运行或注册。

## 第一轮 · Data 与 Knowledge

数据事实以 [数据集清单](../../../dataset/updater/dataset_registry.py) 为入口。十项订单、配置、线索、试驾、库存、门店及竞争资料，另有六张上险月表。门店主数据位置由 STORE_INFO_CSV 指定，清单不公开外部绝对路径。主理信息、区域上险、市场研究以及 Tableau 中间导出见补充表。对这些资料应先区分独立源、过程文件和历史副本，不批量注册。

知识按用途分层。[字段字典](../../../shared/schema/schema.md) 解释字段，[业务定义](../../../shared/schema/business_definition.json) 有 24 个顶层键，含时间窗口、代际规则、动力和座椅等，[配置语义](../../../shared/schema/config_semantics.json) 解释选配值。[指标表](../../../shared/schema/metrics.json) 的 32 条声明仅指向订单表 22 条、全局线索表 10 条。其他数据集仍可能有业务文档或脚本定义。研究配置和专题材料可在文件表中按 Knowledge 筛选，须区分有效规范与研究假设。

| 问题 | 现有依据 | 使用判断 |
|---|---|---|
| 锁单量到底如何计数 | metrics.json 配置 count，指标文档要求订单号去重，daily_lock_count.py 使用 nunique | 不能仅靠 agg 推导统计。遇到重复先审计，核对 [指标说明](../../../shared/schema/reference/metric_definitions.md) |
| 门店线索指渠道还是每家门店 | assign_data 中的门店渠道与 store_daily_leads 的门店日明细粒度不同 | 全国渠道拆分和单店经营分开。store_dealer_profile.py 使用门店日表 |
| LS8 指车系还是代际 | 日锁单入口优先匹配代际，城市和车型脚本直接筛车系 | 追问保持原样本，先核对总量再算占比。详见 [入口对照](../service-asset-map.md) |

## 第二轮 · Operator 与 Skill

[算子注册分派](../../../shared/operators/registry.py) 的 13 个意图对应 12 个实现文件。留存小订计数与转化率共用 retained_intention.py。另有四个共享实现文件未单独对应这 13 个意图，分别是 dealer_unsold_inventory、product_attributes、series_group_logic、time_windows。库存诊断、配置查询已直接引用其中部分实现。不得按未登记判断闲置。

[通用能力表](../../../workspace/registry/capability_registry.json) 覆盖 7 个业务、4 个研究、2 个工具脚本。另有 [上市专题表](../../../workspace/registry/vehicle_launch_capabilities.json) 描述 4 个报告入口及 1 个监控入口。其余 11 个未进入通用表的业务脚本中，vehicle_sales_monitor 有专题记录，cpca_market_retail_poster 有直接 Job，order_config_mix 和 launch_lock_summary 有受管快照入口。各清单用途不同，无需强行合并。

技能源共 13 份。按用途列出，具体路径在文件表筛选“技能定义”。下列意图分组只描述当前入口，未给技能质量打分。

| 用途 | 技能源 |
|---|---|
| 市场与销量 | automotive-sales-query、cpca-market-retail-poster、cpca-weekly-data-capture、monthly-market-report |
| 上市与用户 | vehicle-launch-deep-dive、launch-user-profile-insights |
| 数据与工具 | refresh-and-analyze、doubao-search、runtime-eval-diagnosis |
| 表达与交付 | branded_html_report、mashang-diagram、official_document_render |
| 订单插件试样 | order-analysis |

前 12 份位于 .opencode/skills/。另有 3 个 .dsh/skills/ 软链接复用其中的技能。diagram-design 指向仓库外，未算入本地源。历史诊断技能的存在不表示已退役运行时仍可用。

研究资产优先按真实问题提炼。上市跨代比较的可比条件可归 Skill，预售队列的窗口定义归 Knowledge，历史时点状态计算再评估 Operator。预测与回测需把模型、适用时期和失效案例一起审查。脚本表中的候选标签按职责和名称初筛，不构成上线结论。

## 第三轮 · Connector 与 Plugin

| 外部边界 | 具体实现位置 | 使用约束 |
|---|---|---|
| Tableau | dataset/updater/tableau_export.py、update_tp_and_mix_ways_tableau.py | 区分上游获取、数据整理、生产写入和快照读取 |
| 飞书 | capabilities/feishu 的鉴权与文档客户端、notify 的 webhook、dataset_publishing 的 Drive provider | 身份、读写和外发分别审查。写入需授权和预览 |
| OCR 与检索 | capabilities/ocr、search 下的火山 OCR 与豆包 provider | 核实可外发的数据范围。mock 和本地格式处理不算外部接入 |
| 静态发布 | capabilities/static_web_publishing 的妙搭适配器 | 生成本地报告与对外发布分开 |

文件表标出上述 9 个核心适配文件，不代表 9 个独立系统。混合脚本内仍可能存在直接外部调用，不能以此推断完整的权限边界。

本仓库有 1 个未提交的 Codex 插件样本，提供 Skill 和入口引用。DSH 的 data-prep 与 order-config-ratio 在外部仓库，未计入本地资产。前者准备受管数据，后者适配查询工具，Service 通过 order_config_mix 消费已校验快照。23 个 Job 声明包含查询与生产写入，均不代表本次获准执行。

## 核查发现与处理顺序

1. **已复现，优先修复。** [registry.py 第 20 行](../../../shared/operators/registry.py#L20) 将根定位到 shared，第 189 行又拼接 shared/schema，实际读取 shared/shared/schema/business_definition.json。用空 DataFrame 并预置 series_group_logic 列隔离测试，加载结果为 0 个键，正确文件有 24 个键。影响经此分派的留存小订计数与转化率。未证明独立漏斗脚本或线上查询受到影响。本次仅盘点，未改计算代码。
2. **补充口径验证。** 用重复订单、车系与代际同名、城市为空、渠道与门店粒度不同的样本核对各入口，记录各自适用条件。保留专用入口，先消除语义歧义。
3. **核实复用证据。** 对未进入通用表的脚本，先查专题、Job、直接调用、测试和业务使用记录。没有静态引用不能作为删除依据。确认缺口后再决定是否需要插件接口。

## 范围与证据强度

- 文件范围为归档前 git ls-files -co --exclude-standard 的工作树，排除本盘点目录自身。按单一主要职责标记路径。历史成果、应用、测试、宿主支持和组合脚本保留独立标记，避免强行归入六类。忽略的研究临时目录、凭证、缓存和外部仓库不纳入文件表。
- 补充盘点仅按 dataset/ 下 CSV、Parquet、XLSX、SAV、PDF、JSON、Python 文件元数据分组，排除 updater 和正式登记路径。没有上传原始文件、读取客户明细或触发刷新。
- 关系表中 496 条静态导入由 Python AST 解析。声明和注册依据 JSON、软链接及分派实现。1,342 条文件名提及、61 条数据键提及只是线索，可能来自示例、注释或测试。相同关系保留首处行号，配置取字段名。未展开历史输出、应用内部代码、动态拼接、间接调用或实际使用频率。目录级链接与文件级引用分列。
- 复核方式为对照原始清单、逐项检查登记目标、校验文件及关系数量、确认 Markdown 链接。未运行全量业务任务，未逐份验证历史研究结论。以后若要自动更新，优先复用现有清单源，避免维护第二份权威注册表。
