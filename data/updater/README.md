# 数据更新程序

| 类别 | 入口 |
|---|---|
| 统一编排 | `update_all_datasets.py` |
| 单项更新 | 订单、选配、线索、试驾、归因、库存、门店与上险；主理更新已退出，见[数据供给与生命周期治理](../../docs/architecture/data-governance.md) |
| 区域上险量 | `update_regional_registration.py`（独立 Tableau 月度原始快照） |
| 飞书多维表格同步 | `competition_pk_to_csv.py`（竞争 PK 正反向排名；只读飞书，不参与统一编排） |
| 历史重建 | `rebuild_order_data_parquet.py`、`rebuild_config_parquet.py` |
| 公共组件 | [数据登记](../contracts/dataset_registry.py)、[Tableau 导出](../../connectors/tableau/tableau_export.py)、`tableau_views.json`、`tp_and_mix_ways_raw_guard.py` |

各脚本的输入、产物、适用范围和校验见 [数据集获取与更新操作手册](../../docs/数据获取/dataset_operations.md)。退出管理的资产见 [数据供给与生命周期治理](../../docs/architecture/data-governance.md)。

统一编排和独立刷新完成后会原子更新生产数据登记表 `data/production/dataset_registry.json`；读取方式和字段见 [数据资产索引](../README.md)。`--status-only`、`data-validate` 和 dry-run 不写登记表；需要按当前文件状态单独重建时运行 `make data-registry` 或 `update_all_datasets.py --write-registry`。
