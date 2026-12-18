# 数据集获取与更新操作手册

从仓库根目录运行命令。更新与校验使用 [数据集注册表](../../data/contracts/dataset_registry.py) 中登记的数据集（`step_id="manual"` 的条目为外部手工导出，只登记与校验，不参与自动刷新）。上险及外部市场数据使用各自的入口；退出管理的资产见[数据供给与生命周期治理](../architecture/data-governance.md)。字段和指标定义见 [共享规范](../共享规范/README.md)。

| 操作 | 入口 | 范围与影响 |
|---|---|---|
| 查看当前数据 | 先读 `data/production/dataset_registry.json`；需要重算时运行 `.venv/bin/python data/updater/update_all_datasets.py --status-only`；按当前文件重建登记表用 `make data-registry` | 登记表为刷新后快照；status-only 只读重算，不写登记表；data-registry 只写本地元数据 |
| 每日刷新 | `.venv/bin/python -m jobs.cli --job data_refresh_daily`（`make data-refresh-daily` 为便捷入口） | 写入订单和全局下发线索；受控 Job 负责锁与前后核验 |
| 单数据集 / Tableau HS 刷新 | `python -m jobs.cli --list --format json` 找 `data_refresh_*`，`--describe JOB_ID` 看契约 | 写入对应数据集；不要直接调用 updater 替代 |
| 全量更新并校验 | `make allupdate` | **维护入口**：执行注册表对应的全量更新流程并校验；无单个配套 Job，须明确授权；复用同一把生产写入锁，但没有 Job 的前后 hash 核验与幂等回执 |
| 校验本地数据 | `make data-validate` | 只读，检查数据集完整性 |
| 每日观察同步 | `make data-pipeline` | 刷新后写入飞书，先按每日管道手册预检 |

登记数据集刷新后，`data/production/dataset_registry.json` 会原子更新，记录静态登记字段、行数、文件时间、数据最新时点、`refresh_status` 和本次刷新结果。统一编排、上险更新/重建/构建与竞争 PK 同步均会写入；`--status-only`、`make data-validate` 和 dry-run 不写。Agent 消费前直接读取该文件，不必逐个打开数据文件。

## 按业务数据更新

表中 `data/updater/<脚本>` 是 Job 直接调用的**内部实现**；已知任务按 Skill 路由直接
调用已登记 Job，只有任务或契约不确定时才用 `python -m jobs.cli --list --format json` /
`--describe JOB_ID`。仅在没有对应 Job 或经明确授权的维护场景，才直接运行下面的脚本；
执行前先核对该脚本的 `--help`，确认网络环境、输入路径与写入范围。`make data-refresh-*` 与
`make update-tp-and-mix-ways-dataset` 已委托对应 Job；`make data-refresh` / `allupdate`
是全量维护入口。

| 数据域 | 脚本 | 产物与处理方式 |
|---|---|---|
| 订单 | `order_data_to_parquet.py` | 导出近 60 日订单至 `order_data_2026.csv`，以已有 `order_data.parquet` 为底表合并 |
| 选配 | `order_config_to_parquet.py` | 读取年度配置快照与滚动导出，更新 `config_attribute.parquet`，保留属性与取值编码 |
| 全局下发线索 | `assign_data_to_csv.py` | Tableau 渠道汇总导出至 `assign_data.csv` |
| 试驾 | `test_drive_data_to_csv.py` | Tableau 试驾汇总导出至 `test_drive_data.csv` |
| 锁单归因 | `lock_attribution_data_to_parquet.py` | 导出当年 CSV，按年度整理后发布 `lock_attribution_data.parquet`。已有原始文件时可用 `--no-export` 整理 |
| 交付与库存 | `delivery_inventory_to_parquet.py` | Tableau 导出后更新 `delivery_inventory.parquet`。`--skip-export` 使用已有 CSV，`--full-refresh` 全量刷新 |
| 门店主数据 | `store_info_to_csv.py` | 写入 `STORE_INFO_CSV` 指定位置，默认位于仓库外 |
| 门店下发线索 | `store_daily_leads_to_csv.py` | 滚动窗口合并至 `store_daily_leads.csv` |
| 上险 | `update_tp_and_mix_ways_tableau.py` | 按独立数据包的增量发布契约运行，见 [上险数据集手册](tp_and_mix_ways_dataset.md) |
| 区域上险量 | `update_regional_registration.py` | 独立 Tableau 月度快照和车型匹配，见 [区域上险量手册](regional_registration.md) |

更新后运行 `make data-validate`，结合汇总核对该项退出状态、关键字段和数据最新时点。文件修改时间只能确认写入。全量编排默认继续处理后续步骤，出现失败时整体退出码非零。先确认失败步骤及已经写入的产物，再重试对应单项。

### 竞争 PK 正反向排名（飞书同步，不参与统一编排）

数据源是手工维护的飞书多维表格（base `业务数据记录`，表「竞争PK（正反向排名）」）。
本仓库对飞书**只读**，用 `data/updater/competition_pk_to_csv.py` 分页拉全表并镜像到
`data/production/competition_pk_weekly.csv`：`series` 是我方车系（L6/LS6/LS8/LS9），`车系` 是当周对比竞品，
`PK次数` 为量级（源表是文本，保留千分位），`PK正向排名`/`PK反向排名` 数值越小越强。

```bash
.venv/bin/python data/updater/competition_pk_to_csv.py --dry-run   # 预览 行数/新增/减少/跌幅
.venv/bin/python data/updater/competition_pk_to_csv.py             # 写盘（UTF-8-SIG，稳定排序）
.venv/bin/python data/contracts/validate_competition_pk.py --strict
```

安全阀：远端 0 行、整列字段缺失、或行数跌幅超过 `--max-drop-pct`（默认 20%）时中止且不覆盖本地，
确认后可加 `--force`。该数据集在 `dataset_registry.py` 中标记 `step_id="manual"`，
**不参与 `make data-refresh` / `make allupdate`**，只做路径登记（`data_path.md` 键「正反向对比」）与校验。

深检覆盖：`PK次数` 千分位与排名数值、`(series, 周起始日, 车系)` 重复键（数值冲突即 error）、
周断档（7 天步长推断）、单周榜单截断、新鲜度（最新周结束日 + `--stale-days`，默认 14 天）。
`--as-of` 用于按历史时点复算陈旧程度；`--format json` 供自动化消费。
源表字段/周标签写法变化会在此暴露。

### 选配数据

原始文件位于 `data/production/tableau-hs/configuration/`，年度快照命名为
`config_attribute_data_YYYY.csv`，滚动导出为 `config_attribute_data_update.csv`。
全量构建需要至少覆盖 2022–2026 年的快照，也会读取目录中后续年份的同名快照。
缺少所需文件、文件无法读取或没有有效行时，构建中止并保留现有 Parquet。
同一 `(Order Number, Attribute)` 保留滚动导出的记录，其次按年度从新到旧取值。

`Attribute Code` 写入 `attribute_code`，用于跨代际属性归并。
`Attribute Value` 写入 `value_code`，旧格式使用 `Value`。缺失的编码保存为空。
全量更新编排的选配步骤以增量模式运行，按订单号与属性名覆盖匹配行并保留历史记录。

## 历史重建与内部组件

- `rebuild_config_parquet.py` 与选配全量构建共用同一整理逻辑，直接使用本地快照与滚动导出写入配置 Parquet。使用前核对快照完整性并备份现有产物。
- `rebuild_order_data_parquet.py` 依赖指定年度文件，包括当前目录未见的 `order_data_2026_0428.csv`。先确认来源及完整性，再制定恢复步骤。
- `tableau_export.py` 和 `tableau_views.json` 提供导出与视图配置。 `dataset_registry.py` 提供更新和校验清单，`tp_and_mix_ways_raw_guard.py` 支持上险原始层发布。

## 资产分类与现有位置

| 类别 | 现有位置 | 使用方式 |
|---|---|---|
| 正式业务表 | `data/production/` 根目录的订单、选配、线索、试驾、归因、库存及门店运营产物 | 业务分析按已登记路径读取 |
| 原始与增量输入 | `tableau-hs/orders/`、`tableau-hs/configuration/`、`tableau-hs/attribution/`、`tableau-hs/delivery/` | 更新与重建使用，先区分历史快照和滚动覆盖文件 |
| 市场数据 | `market/cpca/`、`TP&MIX-ways/`、`regional_registration/` | 按来源与频率选用，乘联会、TIPMIX 和区域上险量各有独立契约 |

订单历史重建脚本从仓库外的 original 目录取源文件，输入属于 Tableau-HS 订单域，**仅用于历史重建，不参与日常刷新**。交付库存更新脚本使用仓库内 `tableau-hs/delivery/` 的 Tableau 导出 CSV。

## 退出管理（2026-12-16）

以下资产已停止活跃管理；2026-12-16 Phase 2 已将 73 个数据文件和 5 个支持文件迁入 `data/archive/`，不再更新、登记或校验：

- 主理数据、A3 专题、NEV-APEAL、人群画像（audience）、微信群聊（wechat）。
- 官网配置、FeedCoop 周度早源、Gasgoo、旧交付 raw。
- `original` 中不再维护的旧数据副本；`store_info.csv` 与 SAIC 集团订单日报仍是活跃依赖。

归档索引见[数据归档](../architecture/data-archive.md)，逐文件哈希见 [data-archive-manifest.json](../architecture/data-archive-manifest.json)。`store_region_business_definition_data.csv` 不再是数据登记项，已改为知识资料 [智己大区分布](../../knowledge/entities/store_region_business_definition.md)。逐项路径、仍存在的消费者和迁移报告见[数据供给与生命周期治理](../architecture/data-governance.md)与[迁移报告](../architecture/data-archive-migration-2026-12-16.md)。

ATP 年度报告使用 Tableau-HS 订单域的 `data/production/tableau-hs/orders/price_data_view.csv`。将 Tableau `core_metric_observation/Price` 视图手工导出到该路径，年度报告按订单编号与订单主表关联。

临时下载按仓库根目录定位。通用浏览器文件存入 `.local/downloads/browser/`，飞书文件存入 `.local/downloads/feishu/`。
