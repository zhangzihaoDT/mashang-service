# 数据归档索引

2026-12-16 · 历史冻结数据已从 `data/production/` 迁入 `data/archive/`。本页是资产级索引；逐文件路径、大小和 SHA-256 见 [data-archive-manifest.json](data-archive-manifest.json)，迁移过程与回滚见 [迁移报告](data-archive-migration-2026-12-16.md)。

## 使用边界

- `data/archive/` 为历史冻结目录，不属于默认发现范围，不得用于当前业务判断。
- 归档文件只读冻结，不参与生产刷新、Jobs、生产校验或默认加载；不得恢复采集与更新入口。
- `data/archive/` 下的实际数据不进入 Git。
- 归档目录按 `data/production/` 的相对路径镜像；`data/production/archive/official_config/` 单独映射为 `data/archive/official_config/`。
- 本页与 manifest 记录的是 2026-12-16 冻结和迁移时点；数据覆盖时点未知的资产明确标为“未知”，不以文件修改时间替代。

## 资产索引

| 资产 | 数据文件 | 支持文件 | 原位置 | 当前归档位置 | 冻结日期 | 实际数据覆盖时点 | 仍存在的消费者 |
|---|---:|---:|---|---|---|---|---|
| 主理数据 | 3 | 0 | `data/production/` 根目录：主理信息表.csv、主理信息表-全.csv、门店日报_主理_当月.csv | [data/archive/](../../data/archive/) 同名文件 | 2026-12-16 | 未知（文件内无可核对覆盖日期字段） | [store_dealer_profile.py](../../apps/stores/store_dealer_profile.py)、[store_operation_observation.py](../../apps/stores/store_operation_observation.py)、[store_information_card.py](../../apps/stores/store_information_card.py)、[test_store_dealer_profile.py](../../tests/service/scripts/test_store_dealer_profile.py) |
| 微信群聊 | 1 | 1 | `data/production/wechat/` | [data/archive/wechat/](../../data/archive/wechat/) | 2026-12-16 | 2025-08-11 12:11 至 2026-05-25 17:31（`timestamp` 字段） | [voc_theme_analysis.py](../../apps/market/voc_theme_analysis.py)、[sync.py](../../data/archive/wechat/sync.py) |
| 人群画像（audience） | 9 | 1 | `data/production/research/audience/` | [data/archive/research/audience/](../../data/archive/research/audience/) | 2026-12-16 | 画像汇总按 2023–2026 年；lock-attr 原始文件时间字段覆盖 2021-11-11 至 2026-08-13 | [audience_evolution_eda.py](../../data/archive/research/audience/audience_evolution_eda.py)、[L6_M2_预售情况汇报分析框架.md](../业务能力/车型预售与上市/L6_M2_预售情况汇报分析框架.md) |
| A3 专题 | 18 | 0 | `data/production/research/a3_flow/` | [data/archive/research/a3_flow/](../../data/archive/research/a3_flow/) | 2026-12-16 | 有日期字段的 5 个文件覆盖 2025-06-01 至 2026-06-22；其余文件无日期字段，覆盖时点未知 | [competition_a3_flow.py](../../workspace/research_scripts/competition_a3_flow.py)、[L6_M2_预售情况汇报分析框架.md](../业务能力/车型预售与上市/L6_M2_预售情况汇报分析框架.md) |
| NEV-APEAL | 2 | 0 | `data/production/research/nev_apeal/` | [data/archive/research/nev_apeal/](../../data/archive/research/nev_apeal/) | 2026-12-16 | 2024 研究年；报告/样本含 2023、2024 交付样本（文件本身无统一日期字段） | [apps/nev_apeal](../../apps/nev_apeal/) 四个脚本 |
| FeedCoop 周度早源 | 2 | 1 | `data/production/market/cpca_weekly/` | [data/archive/market/cpca_weekly/](../../data/archive/market/cpca_weekly/) | 2026-12-16 | 2026-06-15 至 2026-06-21（`data_period`；`data_week=2026-W25`） | [cpca_weekly_early_signal.py](../../workspace/research_scripts/cpca_weekly_early_signal.py)、[README.md](../../data/archive/market/cpca_weekly/README.md) |
| Gasgoo | 34 | 2 | `data/production/market/gasgoo/` | [data/archive/market/gasgoo/](../../data/archive/market/gasgoo/) | 2026-12-16 | 2025-01 至 2026-05（文件名与表头月份） | [fetch_gasgoo_data.py](../../data/archive/market/gasgoo/fetch_gasgoo_data.py)、[plot_top50_threshold.py](../../data/archive/market/gasgoo/plot_top50_threshold.py) |
| 官网配置 | 3 | 0 | `data/production/archive/official_config/` | [data/archive/official_config/](../../data/archive/official_config/) | 2026-12-16 | 未知（配置资料，无覆盖日期字段） | 无代码消费者；仅历史文档引用 |
| 旧交付 raw | 1 | 0 | `data/production/tableau-hs/delivery/delivery_inventory_data.csv` | [data/archive/tableau-hs/delivery/delivery_inventory_data.csv](../../data/archive/tableau-hs/delivery/delivery_inventory_data.csv) | 2026-12-16 | 2026-01-05 至 2026-08-21（事件时间字段） | 无代码消费者 |

合计：**73 个数据文件 + 5 个支持文件 = 78 个迁移文件**。支持文件为 `wechat/sync.py`、`research/audience/audience_evolution_eda.py`、`market/gasgoo/fetch_gasgoo_data.py`、`market/gasgoo/plot_top50_threshold.py`、`market/cpca_weekly/README.md`。

## 相关入口

- 逐文件清单、大小与 SHA-256：[data-archive-manifest.json](data-archive-manifest.json)
- 迁移报告与回滚：[data-archive-migration-2026-12-16.md](data-archive-migration-2026-12-16.md)
- 生命周期与责任：[data-governance.md](data-governance.md)
- 数据资产索引：[data/README.md](../../data/README.md)
