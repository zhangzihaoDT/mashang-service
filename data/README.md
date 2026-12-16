# 数据资产索引

[数据登记](contracts/dataset_registry.py) 维护读取契约。本地文件位于 production/，不提交到 Git。数据资产按正式业务表、原始与增量输入、市场数据、专题样本、历史归档和群聊数据分类。文件位置、更新方式和校验见 [数据集获取与更新操作手册](../docs/数据获取/dataset_operations.md)。更新程序见 [updater 索引](updater/README.md)。

| 相对 production/ 的路径 | 内容 |
|---|---|
| `tableau-hs/` | 订单、选配、归因和库存的原始或增量 CSV，ATP 价格导出位于 `orders/price_data_view.csv` |
| `market/` | 盖世汽车和乘联会数据 |
| `research/` | A3 流转、人群研究和 NEV-APEAL 样本 |
| `TP&MIX-ways/` | 独立上险数据包 |
| `regional_registration/` | [区域上险量](../docs/数据获取/regional_registration.md)月度原始快照及与 TIPMIX 的匹配明细 |
| `archive/official_config/` | LS8、LS9 官网配置原始文件归档 |
| `wechat/` | 群聊历史数据 |
| 根目录 CSV / Parquet | 共享业务消费入口及门店运营产物 |
