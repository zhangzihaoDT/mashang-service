# docs — 文档索引

业务任务入口见 [Workspace](../workspace/README.md)，Agent Skills 见 [项目 Skills](../.opencode/skills/README.md)。

## 架构规划

[Agent-first 架构换代方案 V3](architecture/agent-first-architecture-migration-v3.md) · [P0 执行记录](architecture/migration-v3-p0.md)（基线、门禁与待验项）

[业务生产资料全量盘点 V1](architecture/inventory-v1/README.md)（六类资产、依赖证据与核查结果）

[Service 生产资料关系图与六类资产对照](architecture/service-asset-map.md)（现状盘点）

[2027 Agent-first 业务生产资料架构 V2](architecture/agent-first-business-asset-architecture-2027-v2.md)（规划归档）

## 业务能力

| 业务问题 | 专题入口 |
|---|---|
| 预售风险、上市表现、节奏增量与日常监控 | [车型预售与上市](业务能力/车型预售与上市/vehicle_launch_capabilities.md) |
| 市场变化、品牌车型表现与竞品流失 | [市场与竞争](业务能力/市场与竞争/README.md) |
| 门店画像与全国分布 | [门店经营](业务能力/门店经营/README.md) |
| 锁单、转化、配置及用户分析 | [通用业务分析](业务能力/通用业务分析/README.md) |

## 数据获取

[数据获取目录](数据获取/README.md) 汇总 Tableau 上险数据构建、乘联会官方简报出口与周度采集、飞书文档采集、智己官网配置与指导价、懂车帝月销量，以及 Tableau 语义层恢复。乘联会文档也包含官方简报出口读取和市场观察框架。

## 共享规范

按用途查阅 [共享规范索引](共享规范/README.md)。

### 数据口径与字典

- [数据字典脚本](共享规范/data_dictionary.md)
- [核心指标](../knowledge/metrics/metric_definitions.md) · [术语](../shared/schema/reference/business_glossary.md) · [时间规则](../shared/schema/reference/time_window_rules.md) · [车型映射](../shared/schema/reference/vehicle_mapping.md)
- [字段级 Schema](../shared/schema/schema.md) · [指标注册表](../shared/schema/metrics.json)

### 执行与项目治理

| 用途 | 文档 |
|---|---|
| 运行维护 | [Service 架构基线](共享规范/architecture_baseline.md) |
| 能力管理 | [能力注册表](共享规范/capability_registry.md) · [能力总览生成](共享规范/workspace_capability_inventory.md) · [Base Capabilities](../capabilities/README.md) · [Static Web Publishing / Miaoda Adapter](数据获取/miaoda_static_deployment_adapter.md) · [脚本分层](共享规范/script_tiers.md) · [脚本晋级](共享规范/promotion_rules.md) |
| Agent 执行 | [Result Contract](共享规范/result_contract.md) · [追问规则](共享规范/followup_rules.md) |

报告交付参照 [视觉与 HTML 渲染规范](共享规范/report_visual_system.md)。

## 归档

- [项目历史](archive/project_history/) 包含旧 Runtime、迁移盘点与性能故障复盘。
- [历史研究](archive/research/) 包含 SAV 问卷探索和 [2026-08-31 上市节奏研究结果](archive/research/launch_rhythm_incremental_research_report_2026-08-31.md)。
- [其他历史材料](archive/) 包含产品资料、原始笔记和素材清单。
