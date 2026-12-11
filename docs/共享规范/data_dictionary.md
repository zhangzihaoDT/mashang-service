# Data Dictionary — 数据字典

> 生成方式: `python scripts/data_dictionary.py`

## 生成命令

```bash
# 终端输出
python scripts/data_dictionary.py

# CSV 输出 (含全部字段详情)
python scripts/data_dictionary.py --format csv --output outputs/tables/

# JSON 输出
python scripts/data_dictionary.py --format json --output outputs/tables/

# 指定扫描目录
python scripts/data_dictionary.py --input dataset --format csv
```

## 扫描范围

脚本扫描以下目录（默认 `dataset/`），识别 `.parquet`、`.csv`、`.xlsx`、`.json` 文件：

| 目录 | 说明 |
|------|------|
| `dataset/` | 核心数据目录 |
| `data/` | 备用数据目录 |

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

1. **快速了解数据集结构**：运行 `python scripts/data_dictionary.py` 查看所有数据文件的字段清单
2. **确定查询字段**：在写分析脚本前先看数据字典确认字段名和类型
3. **数据质量检查**：通过 null_count 快速发现空值严重的字段

## 注意事项

- 大文件（>1000 行）只读取 schema 和前 1000 行样例，不加载全量
- CSV 中的日期字段可能被读为字符串，使用 `pd.to_datetime()` 转换
- 建议每次数据集更新后重新运行数据字典

## 选配属性编码识别规则

`config_attribute.parquet` 中，`attribute_code` 标识属性，`value_code` 标识该属性下的取值。统计和跨车型/跨代际对比应以 **`(attribute_code, value_code)`** 作为配置身份键；中文 `Attribute` 和 `value` 是显示名，仅用于结果展示，不应用作唯一识别键。

- `value_code` 必须结合所属 `attribute_code` 及车型/代际业务语义解释。即使编码相同，也应先核验其含义是否一致，再进行跨车型汇总；例如 `OP-LASER` 下的 `Pro` 在不同代际可能代表不同配置。
- 编码缺失时，只能使用已核验、无歧义的受控别名映射补齐。无法唯一解析的记录应单独标记并披露覆盖情况，不得仅凭中文名称猜测合并。
- 计算订单选装率前，按 `order_number` 去重；分子按目标编码组合识别，分母按明确的订单筛选口径确定。
