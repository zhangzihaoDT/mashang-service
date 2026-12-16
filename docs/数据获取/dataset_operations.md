# 数据集获取与更新操作手册

从仓库根目录运行命令。更新与校验使用 [数据集注册表](../../data/contracts/dataset_registry.py) 中登记的数据集（`step_id="manual"` 的条目为外部手工导出，只登记与校验，不参与自动刷新）。主理、上险及外部市场数据使用各自的入口。字段和指标定义见 [共享规范](../共享规范/README.md)。

| 操作 | 入口 | 范围与影响 |
|---|---|---|
| 查看当前数据 | `.venv/bin/python data/updater/update_all_datasets.py --status-only` | 只读，查看文件、行数和可用的数据时点 |
| 每日刷新 | `make data-refresh-daily` | 写入订单和全局下发线索 |
| 全量更新并校验 | `make allupdate` | 执行注册表对应的全量更新流程并校验 |
| 校验本地数据 | `make data-validate` | 只读，检查数据集完整性 |
| 每日观察同步 | `make data-pipeline` | 刷新后写入飞书，先按每日管道手册预检 |

## 按业务数据更新

表中脚本从仓库根目录通过 `.venv/bin/python data/updater/<脚本>` 调用。执行单项前先核对该脚本的 `--help`，确认网络环境、输入路径与写入范围。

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
| 主理与名册 | `store_daily_zhuli_to_csv.py` | 更新 `门店日报_主理_当月.csv`，用 `--with-roster` 同时更新 `主理信息表.csv` |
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
| 市场数据 | `market/gasgoo/`、`market/cpca/`、`market/cpca_weekly/`、`TP&MIX-ways/`、`regional_registration/` | 按来源与频率选用，乘联会周度、TIPMIX 和区域上险量各有独立契约 |
| 专题样本 | `research/a3_flow/`、`research/audience/`、`research/nev_apeal/` | 追溯原研究范围和截点，专题同名订单及线索文件按样本处理 |
| 历史原始文件 | `archive/official_config/` | 归档 LS8、LS9 官网配置的原始 HTML 和 JSON |
| 群聊数据 | `wechat/` | 群聊历史数据与专用同步脚本 |

订单历史重建脚本从仓库外的 original 目录取源文件。交付库存更新脚本也使用仓库外的 Tableau 导出路径，`tableau-hs/delivery/` 内的 CSV 为本地留存。

ATP 年度报告使用订单域的 `data/production/tableau-hs/orders/price_data_view.csv`。将 Tableau `core_metric_observation/Price` 视图手工导出到该路径，年度报告按订单编号与订单主表关联。

临时下载按仓库根目录定位。通用浏览器文件存入 `.local/downloads/browser/`，飞书文件存入 `.local/downloads/feishu/`。
