# 数据资产索引

[数据登记](contracts/dataset_registry.py) 维护读取契约。管理归属、生命周期和退出项以 [数据供给与生命周期治理](../docs/architecture/data-governance.md) 为准；历史归档索引见 [数据归档](../docs/architecture/data-archive.md)，逐文件迁移清单与哈希见 [data-archive-manifest.json](../docs/architecture/data-archive-manifest.json)。

## 运行时登记表

每次登记数据集刷新完成后，`data/production/dataset_registry.json` 会被原子更新。它合并了静态登记字段（路径、粒度、用途、时间列）和当前文件状态（行数、大小、`file_mtime`、`data_asof`、`refresh_status`），Agent 消费前直接读取即可，不必逐个打开数据文件。

- 写入方：`update_all_datasets.py`、`update_tp_and_mix_ways_tableau.py`、`build_tp_and_mix_ways_dataset.py`、`competition_pk_to_csv.py`；分别覆盖统一编排、上险更新/重建/构建和竞争 PK 手工同步。
- 只读命令 `make data-status`、`make data-validate` 和 dry-run 不写该文件；需要按当前文件状态单独重建登记表时运行 `make data-registry`。
- 顶层 `refresh` 记录本次引擎、scope、失败 step/数据集和刷新状态；`datasets` 为 16 个登记数据集的逐项快照。顶层 `generated_at` 为登记表生成时间。
- 逐项 `refresh_status` 取值为 `refreshed`、`unchanged`、`manual`、`failed`、`missing` 或 `observed`。`data_asof` 为空表示该数据集没有可用日期列，此时以 `file_mtime` 作为文件写入时点。
- 该文件是运行时元数据，不是业务数据集，不进入 Git。文件不存在或字段不完整时，用 `make data-status` 核对当前状态，或运行 `make data-registry` 按当前文件重建。

## 目录边界

| 路径 | 定位 | 发现边界 |
|---|---|---|
| `data/production/` | 活跃生产数据及必要的生产支持资料 | 按登记路径读取，是默认发现范围 |
| `data/production/TP&MIX-ways/staging/` | 上险数据的内部事务、回滚和备份文件 | 内部事务资料，不属于普通业务发现范围 |
| `data/archive/` | 已退出活跃管理的历史冻结数据及其支持文件 | 历史归档，不属于默认发现范围，不得用于当前业务判断 |
| `data/contracts/`、`data/loaders/`、`data/builders/`、`data/updater/` | 契约、读取、构建和更新代码 | 不是业务数据目录 |

`data/production/` 和 `data/archive/` 下的实际数据均不进入 Git。

## 活跃数据（production/）

| 相对 production/ 的路径 | 内容 |
|---|---|
| `tableau-hs/` | 订单、选配、归因和库存的活跃原始/增量 CSV；ATP 价格导出位于 `orders/price_data_view.csv` |
| `market/cpca/` | Tesla 月报（本项目负责的外部数据源） |
| `TP&MIX-ways/` | 独立上险数据包：raw、parquet、registry、quality；`staging/` 为内部事务层 |
| `regional_registration/` | [区域上险量](../docs/数据获取/regional_registration.md)月度原始快照及与 TIPMIX 的匹配明细 |
| 根目录 CSV / Parquet | 共享业务消费入口及门店运营产物 |

## 历史归档（archive/）

2026-12-16 已将 73 个历史冻结数据文件和 5 个支持文件迁入 `data/archive/`，不再位于 `data/production/`。归档资产包括主理数据、微信群聊、人群画像（audience）、A3、NEV-APEAL、FeedCoop 周度早源、Gasgoo、官网配置及旧交付 raw。

归档目录只读冻结，不参与默认发现、生产更新、Jobs 或生产校验。资产级路径、冻结日期、实际数据覆盖时点和仍存在的消费者见 [数据归档索引](../docs/architecture/data-archive.md)；逐文件哈希见 [data-archive-manifest.json](../docs/architecture/data-archive-manifest.json)。

## 其他边界

- `original` 中的 `store_info.csv` 是已不再被活跃代码读取的旧副本；SAIC 集团订单日报是活跃外部数据源，`order_data_2023/2024/2025/2026_0428.csv` 是 Tableau-HS 订单域的历史重建输入，均不在 `data/archive/`。
- `store_region_business_definition_data.csv` 已从数据登记改为知识资料，见 [智己大区分布](../knowledge/entities/store_region_business_definition.md)。
- CPCA Weekly、MIIT 数据由 `mashang-data` 负责，Service 只消费其出口，不复制到本项目 `data/`。
