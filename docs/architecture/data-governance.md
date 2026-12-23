# 数据供给与生命周期治理

2026-12-16 · 本轮按供给方明确数据责任与退出范围。退出项停止活跃入口，历史数据已迁入 `data/archive/`，只读冻结、不再维护。

> **2026-12-21 路径更新**：`store_info.csv` 已迁到 `data/production/`，由 Tableau 直写，见 [dataset_registry.py](../../data/contracts/dataset_registry.py) 和 [store_info_to_csv.py](../../data/updater/store_info_to_csv.py)。下文保留 2026-12-16 时点的迁移记录。

本页记录**管理归属与生命周期**；活跃数据集的读取、校验清单以 [dataset_registry.py](../../data/contracts/dataset_registry.py) 为单一来源，更新操作见 [数据集获取与更新操作手册](../数据获取/dataset_operations.md)，外部关系与运行状态见 [external-relations.md](external-relations.md)。三者范围不同，不互相替代。刷新后的新鲜度快照写入 `data/production/dataset_registry.json`；它由刷新入口生成，不是静态登记源。

## 1. 活跃管理归属

### 本项目负责：Tableau-HS 采集 → 原始 → 标准化

| 资产 | 原始层 / 落点 | 标准化 / 读取入口 |
|---|---|---|
| 订单 | Tableau `core_metric_observation/11` → [tableau-hs/orders](../../data/production/tableau-hs/orders) | [order_data.parquet](../../data/production/order_data.parquet) |
| 订单历史重建输入 | original 中 [order_data_2023.csv](</Users/zihao_/Documents/coding/dataset/original/order_data_2023.csv>)、[order_data_2024.csv](</Users/zihao_/Documents/coding/dataset/original/order_data_2024.csv>)、[order_data_2025.csv](</Users/zihao_/Documents/coding/dataset/original/order_data_2025.csv>)、[order_data_2026_0428.csv](</Users/zihao_/Documents/coding/dataset/original/order_data_2026_0428.csv>)；**仅历史重建，不参与日常刷新** | [rebuild_order_data_parquet.py](../../data/updater/rebuild_order_data_parquet.py)；2023–2025 在 [tableau-hs/orders](../../data/production/tableau-hs/orders) 已有仓库内副本，仓外独有项为 `order_data_2026_0428.csv` |
| 选配 | Tableau 年度快照与滚动导出 → [tableau-hs/configuration](../../data/production/tableau-hs/configuration) | [config_attribute.parquet](../../data/production/config_attribute.parquet) |
| 下发线索 | Tableau `core_metric_observation/assign` | [assign_data.csv](../../data/production/assign_data.csv) |
| 试驾 | Tableau `core_metric_observation/7` | [test_drive_data.csv](../../data/production/test_drive_data.csv) |
| 交付-库存 | Tableau `vin-table` → [tableau-hs/delivery](../../data/production/tableau-hs/delivery) | [delivery_inventory.parquet](../../data/production/delivery_inventory.parquet) |
| 门店主数据 | Tableau `store_info_1` | [store_info.csv](../../data/production/store_info.csv) |
| 门店下发线索 | Tableau `leads_assign_city_store2_1` | [store_daily_leads.csv](../../data/production/store_daily_leads.csv) |
| 订单-手机号 / OneID 映射 | Tableau 手机号视图 → `tableau-hs/orders/order_phone_map.csv`（导出含 `buyer_one_id`） | [order_phone_map.parquet](../../data/production/order_phone_map.parquet) |
| 锁单归因 | Tableau `1h/sheet10` → [tableau-hs/attribution](../../data/production/tableau-hs/attribution) | [lock_attribution_data.parquet](../../data/production/lock_attribution_data.parquet) |
| TP&MIX 六表 | 六张 Tableau 视图 → [TP&MIX-ways/raw_csv](<../../data/production/TP&MIX-ways/raw_csv/>) | [TP&MIX-ways/parquet](<../../data/production/TP&MIX-ways/parquet/>) |
| 区域上险量 | Tableau `_17942928090430/1` → [regional_registration/raw_csv](../../data/production/regional_registration/raw_csv) | 原始月度快照与 [matches](../../data/production/regional_registration/matches) |
| ATP 价格视图 | Tableau `core_metric_observation/Price` 手工导出 | [price_data_view.csv](../../data/production/tableau-hs/orders/price_data_view.csv)；ATP 年度报告读取 |

### 本项目负责：飞书采集 → 原始 → 标准化

| 资产 | 采集 / 原始 | 标准化 / 读取入口 |
|---|---|---|
| 竞争 PK 正反向排名 | 飞书多维表格只读分页拉取 | [competition_pk_weekly.csv](../../data/production/competition_pk_weekly.csv)，`step_id="manual"`，不参与自动刷新 |

### 本项目负责：外部数据源

| 资产 | 当前落点 | 当前入口与治理备注 |
|---|---|---|
| Tesla 月报 | [tesla_monthly_wholesale_retail_export.csv](../../data/production/market/cpca/tesla_monthly_wholesale_retail_export.csv) | 人工整理，乘联会月报口径；未纳入 dataset_registry |
| SAIC 集团订单日报 | [saic观星台集团订单日报](</Users/zihao_/Documents/coding/dataset/original/saic观星台集团订单日报/>) | 研究脚本读取原始 Excel；未形成 Service 级采集与登记 |

ATP 价格视图按数据来源归入 Tableau-HS 订单域，不属于外部市场价格信息。本轮确认 Tesla 月报、SAIC 集团订单日报的责任归属在本项目，不改变现有采集方式；`dataset_registry` 尚未覆盖的资产按现状继续使用。

### mashang-data 负责采集、加工、标准化，本项目 export 并使用

| 资产 | mashang-data 出口 / 资产 | 本项目消费入口 |
|---|---|---|
| CPCA Weekly | [briefing.v1.json](</Users/zihao_/Documents/github/mashang-data/exports/cpca/briefing.v1.json>) | [cpca_briefing_loader.py](../../data/loaders/cpca_briefing_loader.py)；CPCA Weekly |
| MIIT 数据及照片 | [pilot_parameters.csv](</Users/zihao_/Documents/github/mashang-data/MIIT/data/vehicle_parameters/pilot_parameters.csv>)、[vehicle_energy_match.csv](</Users/zihao_/Documents/github/mashang-data/MIIT/data/cross_source_matches/miit_tipmix/vehicle_energy_match.csv>)、[vehicle_photos](</Users/zihao_/Documents/github/mashang-data/MIIT/data/vehicle_photos/>) | MIIT Monitor |

CPCA 已有独立只读出口契约；MIIT 当前仍由 MIIT Monitor 直接读取 `mashang-data/MIIT` 文件，尚无独立 export 契约。该缺口保留为后续治理项；本轮不改变消费链路。

## 2. 退出管理并历史归档（2026-12-16）

以下资产退出活跃管理。2026-12-16 Phase 2 已将 73 个数据文件和 5 个支持文件迁入 `data/archive/`；`data/production/` 不再包含这些独立历史资产，文件内容未修改。逐文件清单、SHA-256 与校验见 [数据归档索引](data-archive.md)、[迁移报告](data-archive-migration-2026-12-16.md) 和 [data-archive-manifest.json](data-archive-manifest.json)。

| 资产 | 当前归档位置 | 原位置 | 说明 |
|---|---|---|---|
| 主理数据 | [data/archive/主理信息表.csv](../../data/archive/主理信息表.csv)、[data/archive/主理信息表-全.csv](../../data/archive/主理信息表-全.csv)、[data/archive/门店日报_主理_当月.csv](<../../data/archive/门店日报_主理_当月.csv>) | `data/production/` 根目录同名文件 | 应用读取路径已迁至 archive，保留历史冻结标识；更新入口已移除 |
| A3 专题 | [data/archive/research/a3_flow](../../data/archive/research/a3_flow) | `data/production/research/a3_flow` | 研究脚本读取路径已迁至 archive |
| NEV-APEAL | [data/archive/research/nev_apeal](../../data/archive/research/nev_apeal) | `data/production/research/nev_apeal` | 应用读取路径已迁至 archive，保留历史冻结标识 |
| 人群画像（audience） | [data/archive/research/audience](../../data/archive/research/audience) | `data/production/research/audience` | 原支持脚本迁入 archive，并更新为 archive 输入路径 |
| 微信群聊（wechat） | [data/archive/wechat](../../data/archive/wechat) | `data/production/wechat` | VOC 应用读取路径已迁至 archive；`sync.py` 作为历史支持脚本迁入 |
| 官网配置 | [data/archive/official_config](../../data/archive/official_config) | `data/production/archive/official_config` | 保留为历史归档；无代码消费者 |
| FeedCoop 周度早源快照 | [data/archive/market/cpca_weekly](../../data/archive/market/cpca_weekly) | `data/production/market/cpca_weekly` | 支持 README 迁入；采集脚本默认输出改为 archive，不再有活跃 Makefile/Job 入口 |
| original 中的旧数据副本 | 未迁移，仍在 `/Users/zihao_/Documents/coding/dataset/original` | 同左 | 历史冻结，不维护；`store_info.csv`、SAIC 日报和订单历史重建输入不在此列 |
| Gasgoo | [data/archive/market/gasgoo](../../data/archive/market/gasgoo) | `data/production/market/gasgoo` | fetch/plot 支持脚本迁入 archive |
| 旧交付 raw | [data/archive/tableau-hs/delivery/delivery_inventory_data.csv](../../data/archive/tableau-hs/delivery/delivery_inventory_data.csv) | `data/production/tableau-hs/delivery/delivery_inventory_data.csv` | 当前无代码消费者，已退出管理 |

退出项的使用约定：

1. 不再新增或恢复刷新、登记、Jobs 调度与自动校验。
2. `data/archive/` 为历史冻结目录，只能作为历史证据读取；使用时应注明数据冻结时点，不得用于当前业务判断。
3. 仍引用冻结数据的应用和研究脚本已更新为 archive 路径，并保留历史冻结标识；不得静默回退到 `data/production/`。
4. 恢复维护须另行授权，并重新建立活跃登记、更新入口与验证。

## 3. 知识资料（非数据资产）

| 资料 | 位置 | 说明 |
|---|---|---|
| 智己大区分布 | [store_region_business_definition.md](../../knowledge/entities/store_region_business_definition.md) | 大区 × 城市的门店数量参考，原文件在 `original`；不接入代码、不作活跃 Data 登记，不计入 `dataset_registry` |

## 4. 本轮未改变的范围

未列入以上分类的资产保持不变，例如门店主数据、SAIC 集团订单日报、Tesla 月报、ATP 价格视图。`dataset_registry` 当前为 16 个登记数据集：15 个自动刷新项 + 1 个手工登记项（竞争 PK）。

## 5. 本轮落地记录

- `dataset_registry.py`、`update_all_datasets.py`、Jobs、Makefile、`data_path.md` 中的试驾活跃入口保持有效。
- 删除主理更新器及相关测试；试驾相关入口保留。
- ATP 价格视图按数据来源归入 Tableau-HS 订单域，不再列在外部数据源。
- 删除 FeedCoop 早源 Skill 与 OpenCode 发现链接；删除 Makefile 早源目标。
- 将 audience、wechat 归入退出管理；store_region 从数据登记转为知识资料；历史订单重建输入归入 Tableau-HS 订单域并标明仅历史重建。
- 仍在读取冻结数据的门店画像/经营观察、VOC、NEV-APEAL 输出已增加历史冻结标识；使用这些输出时不得表述为当前状态。
- 更新数据索引、操作手册、日常管道说明、关系清单和相关文档中的活跃描述。

## 6. Phase 2 物理归档（2026-12-16）

- `data/production/`：保留 44 个数据文件，其中 41 个活跃包文件和 3 个订单历史重建输入；`TP&MIX-ways/staging/` 的 54 个内部事务文件保持原状。另有运行时元数据 `data/production/dataset_registry.json`，由刷新入口生成，不属于数据文件。
- `data/archive/`：接收 73 个历史冻结数据文件和 5 个支持文件；与迁移前相比 78/78 个文件 SHA-256 一致。
- 16 个登记数据集范围不变；未调整 Tableau 活跃数据的物理结构，未拆分 TP&MIX-ways，未移动 `store_info.csv` 和 SAIC 原始 Excel。
- 归档目录与生产目录均不进入 Git；索引、逐文件哈希、迁移报告和回滚说明见 [data-archive.md](data-archive.md)、[data-archive-manifest.json](data-archive-manifest.json)、[data-archive-migration-2026-12-16.md](data-archive-migration-2026-12-16.md)。
