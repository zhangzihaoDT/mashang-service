# 智己大区分布 — 知识资料

> 来源：外部本机文件 [store_region_business_definition_data.csv](</Users/zihao_/Documents/coding/dataset/original/store_region_business_definition_data.csv>)（UTF-16、Tab 分隔，最后更新 2026-03-31）
> 治理状态：2026-12-16 从 Data 路径登记改为知识资料；不接入代码、不作为生产数据刷新。

## 用途

用于核对大区名称、城市归属和门店数量分布的业务参考。

不作为当前门店在营状态、门店主数据或最新门店数量的权威来源；当前门店信息使用 [store_info.csv](</Users/zihao_/Documents/coding/dataset/original/store_info.csv>)，字段说明见 [门店信息 Schema](../../data/contracts/schema.md)。

## 结构

- 粒度：`parent_region_name × store_city`
- 行数：178
- 字段：

| 字段 | 说明 |
|---|---|
| `parent_region_name` | 大区名称，例如“二区-鄂桂湘” |
| `store_city` | 城市 |
| `store_name 不同计数` | 该大区/城市下门店名称去重数（快照） |

## 使用限制

- 文件为外部手工维护快照，未迁移到仓库；若需持续使用，应先确认维护人、更新频率，再迁入版本化知识文件。
- 原 `data/contracts/data_path.md` 的“智己大区分布”数据入口已移除；如需查询，按本页记录路径读取，不作为 Data 登记项。
- 需要按最新门店计算大区/城市分布时，应使用 [store_info.csv](</Users/zihao_/Documents/coding/dataset/original/store_info.csv>) 及 [store_info_loader.py](../../data/loaders/store_info_loader.py)，不得使用本快照替代。
