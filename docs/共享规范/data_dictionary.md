# 数据字典与指标查询

## Agent 入口

从仓库根执行。先按业务问题找指标和数据粒度，再按权限核对所需数据表。语义查询不刷新、不写文件，不返回样本值。

```bash
.venv/bin/python workspace/utility_scripts/data_dictionary.py --semantics
.venv/bin/python workspace/utility_scripts/data_dictionary.py --metric 锁单 --format json
.venv/bin/python workspace/utility_scripts/data_dictionary.py --metric 线索转锁单天数
.venv/bin/python workspace/utility_scripts/data_dictionary.py --dataset store_daily_leads --check-schema
.venv/bin/python workspace/utility_scripts/data_dictionary.py --check-schema --format json
```

- `--semantics` 只读定义。`--dataset`、`--metric`、`--check-schema` 均隐含此模式。指标名或别名精确匹配，可与数据集 ID 同时指定。没有登记指标的表仍可查用途。上险表在 measures 中列出度量，不能仅凭同名 sales 跨表相加。
- JSON 使用 Result Contract，数据集见 `result.tables[0].rows`。未检查显示 unchecked。显式检查只读所选 CSV 表头或 Parquet schema，无筛选则检查所有登记表，包括外部配置的门店主表。仅在有权访问时检查。缺列或文件不可读返回 partial_success 和非零退出码，未知指标或归属冲突返回 error。表头通过不保证数据新鲜、唯一或完整。另用 `make data-status` 和具体事件时间核实覆盖。
- [数据集登记](../../dataset/updater/dataset_registry.py) 维护位置、更新步骤、时间候选、用途和粒度。[上险定义](../../data/contracts/tp_and_mix_ways_schema.py) 单独提供六张月表的维度和度量。key_fields 表示检查字段，不保证为唯一键。
- [指标声明](../../knowledge/metrics/metrics.json) 中 distinct_by 是去重依据，source_fields 是派生字段所需的物理列。保留已有 agg 便于兼容。计算时须结合过滤条件、算子及[业务口径](../../knowledge/metrics/metric_definitions.md)。declared_fields 仅覆盖显式声明，不自动推断算子内部使用的所有字段。

| 业务问题 | 数据与判断 |
|---|---|
| 新增订单与锁单 | order_data 按 order_create_date 计创建，按 lock_time 统计去重锁单。二者不一定是同一批订单 |
| 全局门店渠道与单店经营 | assign_data 按日汇总渠道，store_daily_leads 按门店和日期拆分 |
| 线索转锁单天数 | first_assign_lock_time 是派生字段，取 lock_time 与 first_assign_time 之差，负值无效 |
| 上市、预售与代际 | 查 [业务定义](../../knowledge/rules/business_definition.json) 与[车型映射](../../knowledge/entities/vehicle_mapping.md)，上市日取 time_periods 对应代际的 end，不能以最早锁单替代 |

## 五类业务知识

沿用同一脚本。仅加载定义与文档，不读取业务数据，不执行所引用的脚本。默认终端列出名称与来源，指定查询词可看详情。JSON 在 result.tables[0].rows 中提供 kind、name、aliases、source、detail 和 boundary。source 的 # 后为定义键路径、报告 ID 或文档标题。

```bash
.venv/bin/python workspace/utility_scripts/data_dictionary.py --knowledge all
.venv/bin/python workspace/utility_scripts/data_dictionary.py --query LS8 --format json
.venv/bin/python workspace/utility_scripts/data_dictionary.py --knowledge entity --query 'LS6 T1'
.venv/bin/python workspace/utility_scripts/data_dictionary.py --knowledge metric --query 锁单
.venv/bin/python workspace/utility_scripts/data_dictionary.py --knowledge rule --query 上市日期
.venv/bin/python workspace/utility_scripts/data_dictionary.py --knowledge methodology --query 上市节奏
.venv/bin/python workspace/utility_scripts/data_dictionary.py --knowledge insight --query CM0
```

| 类别 | 定义来源与使用边界 |
|---|---|
| Entity 实体 | 车系、代际、产品路线使用 [业务定义](../../knowledge/rules/business_definition.json)。LS8 同名会列出两个范围，产品路线保留动力条件。未登记的名称不猜测 |
| Metric 指标 | [指标声明](../../knowledge/metrics/metrics.json) 的基础与派生指标。探索相关指标用 --query，精确反查数据集用 --metric |
| Rule 规则 | 选取业务定义中的时间、分类、产品属性等规则。监控只展示说明。正式上市日与分析用对比锚点分开 |
| Methodology 方法 | [分析范式](../业务能力/通用业务分析/analysis_playbook.md) 的锁单、异常、释放曲线摘要和[上市专题](../../workspace/registry/vehicle_launch_capabilities.json)的报告口径。脚本引用不代表已授权执行 |
| Insight 历史认知 | business_knowledge 的历史名单与事件备注。保留 updated_at、updated_source，不能据此推算当前表现或因果关系 |

未指定 --knowledge 时，--query 跨类检索。实体按名称和别名完整匹配，其他类别按名称或别名包含匹配，忽略空白和英文大小写。没有结果时返回 error。知识查询与数据集筛选、表头核对分开调用。

## 传统采样模式

未指定上述语义参数时保留原扫描模式，会读取样本数据。仅在授权范围内使用，输出可能包含个人信息，不应提交或外发。

```bash
.venv/bin/python workspace/utility_scripts/data_dictionary.py --input dataset --format csv
```

## 输出字段说明

| 字段 | 说明 |
|------|------|
| `file_path` | 文件绝对路径 |
| `file_name` | 文件名 |
| `file_type` | 文件格式 (parquet/csv/xlsx/json) |
| `row_count` | 行数（大文件可能为采样行数） |
| `column_name` | 字段名 |
| `dtype` | 数据类型 (int64/float64/object/datetime64 等) |
| `non_null_count` | 非空值数量 |
| `null_count` | 空值数量 |
| `sample_values` | 前 5 个样例值（逗号分隔） |

## 使用场景

1. **快速了解数据集结构**：运行 `python workspace/utility_scripts/data_dictionary.py --semantics` 查看登记数据集与口径
2. **确定查询字段**：在写分析脚本前先看数据字典确认字段名和类型
3. **数据质量检查**：通过 null_count 快速发现空值严重的字段

## 注意事项

- 采样统计不代表全表，物理字段核查优先用 --check-schema
- CSV 中的日期字段可能被读为字符串，使用 `pd.to_datetime()` 转换
- 建议每次数据集更新后重新运行数据字典

## 选配属性编码识别规则

`config_attribute.parquet` 中，`attribute_code` 标识属性，`value_code` 标识该属性下的取值。统计和跨车型/跨代际对比应以 **`(attribute_code, value_code)`** 作为配置身份键；中文 `Attribute` 和 `value` 是显示名，仅用于结果展示，不应用作唯一识别键。

- `value_code` 必须结合所属 `attribute_code` 及车型/代际业务语义解释。即使编码相同，也应先核验其含义是否一致，再进行跨车型汇总；例如 `OP-LASER` 下的 `Pro` 在不同代际可能代表不同配置。
- 编码缺失时，只能使用已核验、无歧义的受控别名映射补齐。无法唯一解析的记录应单独标记并披露覆盖情况，不得仅凭中文名称猜测合并。
- 计算订单选装率前，按 `order_number` 去重；分子按目标编码组合识别，分母按明确的订单筛选口径确定。
