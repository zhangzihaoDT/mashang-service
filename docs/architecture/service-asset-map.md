# Service 生产资料关系图与六类资产对照

> **2026-12-21 External Runtime Retirement V1.0 更新**：项目内部常驻 Scheduler、旧 Scheduler 宿主和 DSH-superagent 已退役，`jobs/scheduling/`、`make sales-scheduler` 与过时 `workspace/plans/` 已移除；DSH 原生自动化两条现有任务及其业务入口保留。退役证据见 [External Runtime Retirement V1.0](../releases/external-runtime-retirement-v1.md)。2026-12-17 的 Scheduler 生产验收记录仍见 [V3 Production Activation Final Report](../releases/v3-production-activation-2026-12-17.md)，但本页其余目录盘点仍是 2026-12-14 现状稿。

2026-12-14 · 仓库现状盘点第一版 · [2027 架构 V2 原稿](agent-first-business-asset-architecture-2027-v2.md) 的实施顺序补充

第一步先辨认已有资产及其依赖，第二步选真实任务验证缺口，第三步才决定需要怎样的 Plugin。保留订单插件作为已有样本。盘点按目录和代表性实现展开，未逐个评审全部脚本或确认全部部署状态。

## 分类单位

一项资产按核心职责归一类，依赖通过引用表达。一个目录可以承载多类资产，一个混合脚本可以包含多个职责。下表中的“拆分”仅指识别职责，不要求搬文件。治理、运行环境、消费端和成果单列说明，不增加资产类别。

| 模块 | 识别问题 | 主要来源 | 谁使用它 |
|---|---|---|---|
| Data 数据 | 实际观测到什么？ | dataset/ 中的订单、配置、线索、上险等数据及其受管副本 | 分析脚本、算子、获授权的 Agent |
| Knowledge 知识 | 字段、实体、指标、规则如何定义？ | shared/schema/ 的定义、docs/ 中的业务资料 | Agent、Skill、计算实现 |
| Skill 经验 | 如何选分析视角、判断可比性、识别误区？ | .opencode/skills/ 与插件内 SKILL.md，研究方法中经验证的经验 | Agent |
| Operator 算子 | 哪些专有规则需要稳定执行？ | shared/operators/ 和 workspace 中经过验证的业务计算 | 业务脚本、受控查询 |
| Connector 连接器 | 如何跨系统获取数据或产生外部副作用？ | Tableau 导出、飞书、检索及发布适配器 | 更新、同步和发布入口 |
| Plugin 插件 | 如何让特定宿主发现、加载或调用资产？ | plugins/ 中的宿主包，外部 DSH 仓库的原生插件 | Codex、DSH 等宿主 |

## 从仓库路径反查资产

以下路径均相对仓库根。已有实现与可提炼候选分开记录。

| 位置 | 主责及边界 | 关系与复用判断 |
|---|---|---|
| dataset/ 下的业务表 | Data | 原表留在原处。插件只引用或消费授权快照，不随包分发 |
| dataset/updater/dataset_registry.py | Data 的管理元数据 | 更新和校验共用的数据集清单，不再建平行清单 |
| dataset/updater/tableau_export.py、tableau_views.json | Connector 及其配置 | 导出负责外部访问。各表 updater 还包含转换与落盘，需按职责分别识别 |
| shared/loaders/、workspace/utils/data_loader.py | Data 的本地读取支持 | 本地读取无需包装成外部连接器。特殊业务解释单独核对 |
| shared/schema/business_definition.json、metrics.json、config_semantics.json | Knowledge | 分别承载业务规则、指标、配置语义。快照中的副本跟随该次查询版本 |
| shared/schema/schema.md、reference/metric_definitions.md、docs/共享规范/ 和 docs/业务能力/ | Knowledge 与候选 Skill | 字段和口径归知识。如何选对照组、判断异常归经验。工程手册仍为工程文档 |
| .opencode/skills/、.dsh/skills/ | Skill 与宿主发现入口 | DSH 现有三个链接指向 OpenCode 的汽车上险、零售海报和上市研究技能，按源文件只算一份 |
| shared/operators/series_group_logic.py、product_attributes.py、retained_intention.py | Operator | 代际识别、产品属性、留存小订。相近名称不能证明口径相同 |
| workspace/utils/orders/classification.py、utils/monitors/series_group.py（均在 workspace 下） | Operator 的适配入口 | 前者加载共享代际实现，后者兼容转出。三条路径对应一份核心计算 |
| workspace/business_scripts/ | 混合业务入口 | order_config_mix、launch_lock_summary 组合专有计算与执行契约。daily_lock_count、lock_by_model 等保留现有用途，基础分组无需另造算子 |
| workspace/research_scripts/ | Skill、Knowledge、Operator 的候选来源 | 释放曲线、预测、回测中的判断经验、适用边界和经验证模型分别评审。研究脚本不直接认定为成熟资产 |
| workspace/utility_scripts/、scripts/ | 混合支持入口 | 数据校验属于治理，数据构建服务于 Data，渲染属于交付支持。按调用对象辨认外部连接 |
| capabilities/feishu、notify、search、static_web_publishing、dataset_publishing（均在 capabilities 下） | Connector 候选与支持代码 | 按实际外部读写边界确认。模板、格式转换和本地校验不单列为连接器 |
| capabilities/ocr、capabilities/diagram | 通用基础能力 | 外部 provider 适配可归 Connector。本地识别和渲染保留复用，不据此扩建通用业务算子库 |
| plugins/automotive-order-analysis/、.agents/plugins/marketplace.json | Plugin 与发现清单 | 包内经验归 Skill，引用说明指向知识和脚本。现有样本没有注册 DSH Tool，也没有自动绑定受管快照 |

## 资产怎样协作

### 订单配置占比 · 已有受管查询

1. DSH 的 order-config-ratio 向 dsh-data-prep 声明订单表、配置表和三份定义。前者负责工具适配，后者准备只读副本。两个插件均在外部仓库。
2. Service 的 [order_config_mix.py](../../workspace/business_scripts/order_config_mix.py) 通过 [jobs/snapshot.py](../../jobs/snapshot.py) 校验快照。查询按需读取配置表，定义为 business_definition、metrics、config_semantics。宿主声明的集合可以大于单次计算所需集合。
3. 代际识别、产品属性、配置值合并等计算消费数据和定义。查询返回业务结果及回执，宿主组织工具输出。解释占比时如何判断缺失分母的影响，才是可提炼的 Skill。

### 上市累计锁单 · 同一数据，不同依赖

[launch_lock_summary.py](../../workspace/business_scripts/launch_lock_summary.py) 读取受管快照中的 order_data 与 business_definition。它与配置占比共享订单事实和快照校验机制，无须继承配置表依赖。这里确认了 Service 入口，未据此推断外部宿主已授权。

### 日常锁单追问 · 本地探索

[daily_lock_count.py](../../workspace/business_scripts/daily_lock_count.py) 优先匹配代际键，[lock_city_distribution.py](../../workspace/business_scripts/lock_city_distribution.py) 和 [lock_by_model.py](../../workspace/business_scripts/lock_by_model.py) 直接筛选 series。LS8 车系和同名代际可能覆盖不同订单。先固定样本、再核对分母属于 Skill，代际条件属于 Knowledge，执行归类属于 Operator。本地直接读表不等同于固定快照。

以上链路说明，六类资产是仓库的分类维度。单次任务按需引用，读取已有快照无需触发 Tableau 刷新。

## 哪些内容保留在六类之外

| 位置 | 职责 |
|---|---|
| jobs/、workspace/utils/snapshot_query.py、result_contract.py（后两者在 workspace/utils 下） | 参数、执行、快照校验和结果契约。快照内容归 Data 与 Knowledge，校验机制属于执行保障 |
| workspace/registry/、shared/operators/registry.json、operator_catalog.json | 现有索引和描述。`workspace/plans/` 已随 External Runtime Retirement V1.0 移除；注册状态不能证明已接入或获授权 |
| workspace/eval/、workspace/tests/、jobs/tests/、.opencode/verification/ | 验证与治理 |
| apps/、workspace/outputs/、workspace/scratch/ | 消费应用、历史成果和实验。提炼经验前保留来源与适用条件 |
| Makefile、根配置、AGENTS.md、.opencode/commands/ | 工程环境、操作入口和规则 |

退役链路和独立仓库不纳入 Service 资产数量。DSH 的身份、Ticket、权限及审批由宿主管理。

## 下一步盘点顺序

1. **Data 与 Knowledge**。按现有数据集清单追溯事实粒度、事件时间、覆盖检查和对应定义。优先标记同名不同义及文档与执行不一致。
2. **Operator 与 Skill**。按业务问题从脚本反查权威计算、兼容入口、经验与证据。重复引用只记一次，基础统计交给通用 Agent。
3. **Connector 与 Plugin**。标明实际读写对象、权限边界、可用宿主和验证状态。只有真实任务暴露交付缺口时才新增接口。

每条记录至少回答“源在哪里、依赖谁、谁在用、如何验证、还有什么不确定”。直接维护原处定义，本页只做导航与关系说明。
