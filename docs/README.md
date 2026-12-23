# docs — 文档索引

资产入口见[项目首页](../README.md)，分析经验见[项目技能](../skills/)。

## 架构现状

[外部关系清单](architecture/external-relations.md)（2026-12-21 复核；记录数据源、外部接口、Agent 宿主、部署渠道、平级项目与外部消费关系）

[数据供给与生命周期治理](architecture/data-governance.md)（供给方责任、活跃资产与 2026-12-16 退出管理范围）

[数据归档索引](architecture/data-archive.md)（历史冻结资产、原路径、归档路径、覆盖时点与消费者）

[物理归档迁移报告](architecture/data-archive-migration-2026-12-16.md)（迁移清单、哈希核验、依赖变更与回滚）

[Capability Consumption Matrix](architecture/capability-consumption-matrix.md)（Canonical Skill、CLI、Jobs、宿主投影与验证边界）

[Job Catalog](jobs/job_catalog.md)（由 `jobs/config/jobs_config.json` 自动生成的全量 Job 目录与路由规则）

[V3 Capability Consumption Audit](architecture/v3-capability-consumption-audit-2026-12-16.md)（先行审计问题清单，仅供追溯）

## 历史规划与基线（仅供追溯）

[Agent-first 架构换代方案 V3](architecture/agent-first-architecture-migration-v3.md) · [P0 执行记录](architecture/migration-v3-p0.md)（基线、门禁与待验项）

[业务生产资料全量盘点 V1](architecture/inventory-v1/README.md)（六类资产、依赖证据与核查结果）

[Service 生产资料关系图与六类资产对照](architecture/service-asset-map.md)（现状盘点）

[2027 Agent-first 业务生产资料架构 V2](architecture/agent-first-business-asset-architecture-2027-v2.md)（规划归档）

## 正式版本

[External Runtime Retirement V1.0 (2026-12-21)](releases/external-runtime-retirement-v1.md)（退役项目内部常驻 Scheduler 与 DSH-superagent，清理过时 Plans 和旧标签，保留 DSH 原生自动化、飞书与 Sealos 链路）

[V3 Production Activation · Final Report (2026-12-17)](releases/v3-production-activation-2026-12-17.md)（P0–P3 验收、LS9M1 上市日四轮独立 Scheduler 生产运行、可靠性缺口与提交说明）

[mashang-service V3.0.0 · Independent Rebuild](releases/v3.0.0.md)（正式基线、回滚边界与 Release Notes）

## 业务能力

| 业务问题 | 专题入口 |
|---|---|
| 预售风险、上市表现、节奏增量与日常监控 | [车型预售与上市](业务能力/车型预售与上市/vehicle_launch_capabilities.md) |
| 市场变化、品牌车型表现与竞品流失 | [市场与竞争](业务能力/市场与竞争/README.md) |
| 门店画像与全国分布 | [门店经营](业务能力/门店经营/README.md) |
| 锁单、转化、配置及用户分析 | [通用业务分析](业务能力/通用业务分析/README.md) |

## 数据获取

[数据获取目录](数据获取/README.md) 汇总 Tableau 上险数据构建、乘联会官方简报出口、飞书文档采集、智己指导价、懂车帝月销量，以及 Tableau 语义层恢复。乘联会文档也包含官方简报出口读取和市场观察框架。

## 共享规范

按用途查阅 [共享规范索引](共享规范/README.md)。

### 数据口径与字典

- [数据字典脚本](共享规范/data_dictionary.md)
- [核心指标](../knowledge/metrics/metric_definitions.md) · [术语](../knowledge/entities/business_glossary.md) · [时间规则](../knowledge/rules/time_window_rules.md) · [车型映射](../knowledge/entities/vehicle_mapping.md)
- [字段级 Schema](../data/contracts/schema.md) · [指标注册表](../knowledge/metrics/metrics.json)
- [vin_decoder.py](vin_decoder.md)（基于 VIN 进行车辆属性解析）
- [VIN AS Time Analyzer](vin_as_time.md)（VIN 序列完整性、相关性、顺序一致性、时间字段对比与时间轴）

### 执行与项目治理

| 用途 | 文档 |
|---|---|
| 运行维护 | [项目工作协议](../AGENTS.md) · [Jobs 契约](../jobs/README.md) |
| 工程工具 | [既有适配器](../support/README.md) · [静态站点发布](数据获取/miaoda_static_deployment_adapter.md) |
| Agent 执行 | [Result Contract](共享规范/result_contract.md) · [追问规则](共享规范/followup_rules.md) |

报告交付参照 [视觉与 HTML 渲染规范](共享规范/report_visual_system.md)。

## 归档

- [项目历史](archive/project_history/) 包含旧 Runtime、迁移盘点与性能故障复盘。
- [历史研究](archive/research/) 包含 SAV 问卷探索和 [2026-08-31 上市节奏研究结果](archive/research/launch_rhythm_incremental_research_report_2026-08-31.md)。
- [其他历史材料](archive/) 包含产品资料、原始笔记和素材清单。
