---
name: automotive-sales-query
version: "0.4"
scope: local_service_parquet_query
description: 查询本地 TP&MIX-ways 月度乘用车上险数据，支持市场总量、新能源渗透率、品牌与车型销量和排名、区域、价格带、细分市场及趋势。
---

# 汽车上险销量查询

## 数据源与授权

以 mashang-service 仓库的 `data/production/TP&MIX-ways/parquet/` 为默认权威数据源。查询引擎从固定路径读取本次所需的 Parquet 和 `data/production/TP&MIX-ways/registry/tp_and_mix_ways_tables.json`。Registry 提供构建版本和表元数据，实际可用月份以 Parquet 为准。

仓内可以按下文固定 `jobs.cli` 入口维护和验收；这只代表本仓 Job 可执行，不等于任一 Agent host 已获查询授权。外部宿主若已单独配置并授权 `auto-*` Business Job，可从其登记入口调用。示例：

```bash
.venv/bin/python -m jobs.cli --job auto-brand-breakdown \\
  --job-param 'request={"brand":"小鹏汽车","month":"2026-10"}' --format json
```

外部宿主若已单独配置并授权 `auto-*` Business Job，可以使用其登记入口；仓库不会自动恢复 DSH-superagent 或调度调用。文件可读性不代表外部宿主授权。遇到拒绝或数据缺口即报告。查询权限与数据刷新分别授权。

## 选择和执行查询

**最短路径优先。** 先按根协议读取一次 `data/production/dataset_registry.json` 确认相关数据新鲜度；成功后不要重复读同一字段。用户已给出品牌/车型和月份、查询意图明确时，直接调用最少的标准 Job 并把 JSON 写入契约文件；不要先跑 `dataset_status`、列目录、读源码或 `--list` 做额外环境探索。成功的 `summary_json` 自带数据覆盖、版本与口径；多个互不依赖的只读查询可放在同一次 bash 中，各自保存一个 Result Contract。失败时读取 `errors[code]` 并据此补齐参数，不要猜数或直读底表。

**先直接、再发现。** 上表的 Query ID 已给直接路由：Job ID 由 Query ID 加 `auto-` 前缀
并把下划线换成连字符得到；按必填参数直接调用，不要再 `--list`、`--describe` 或读 README。
只有任务不在表中、字段不确定或需要完整契约时，才用
`python -m jobs.cli --describe <job_id> --format json`；仍不知道选哪个 Job 时用
`python -m jobs.cli --list --format json`。`operators/market/automotive_query.py`
是 Job 的内部实现，常规执行统一走 `jobs.cli`，不要直接调用它。

| Query ID | 查询 | 必填参数 |
|---|---|---|
| `market_overview` | 全国上险总量、同比及新能源渗透率 | `month` |
| `brand_sales` | 品牌销量 | `brand`、`month` |
| `brand_breakdown` | 品牌分车型销量组成 | `brand`、`month` |
| `model_sales` | 车型销量 | `model`、`month` |
| `model_energy_sales` | 车型指定动力销量 | `model`、`energy`、`month` |
| `model_ranking` | 车型销量排名 | `month` |
| `brand_ranking` | 品牌销量排名 | `month` |
| `geo_sales` | 区域市场销量 | `month` |
| `price_segment` | 价格带市场结构 | `month` |
| `product_segment` | 产品细分市场结构 | `month` |
| `sales_trend` | 按主题查询月度趋势 | `topic`，以及 `month` 或 `start_month` 与 `end_month` |
| `dataset_status` | 六张表的实际覆盖月份及版本 | 无 |

Job ID 由 Query ID 加 `auto-` 前缀并把下划线换成连字符。月份格式为 `YYYY-MM`，趋势含起止月。缺少必要参数时结合已有会话补齐，仍有歧义时再澄清。已知别名如“小鹏汽车”由引擎解析。车型优先精确匹配，其次仅接受唯一后缀匹配。查询映射、筛选字段和分组维度见 [query_catalog.json](../../data/contracts/query_catalog.json)。

`brand_breakdown` 可加可选 `split_by=fuel_type`：在默认 `model` 分组之外再按动力拆分，返回 `model, fuel_type, sales` 行。**不传时仍返回原来的 `model → sales` 契约。** `split_by` 不能与 `dimension` 同时传（返回 `INVALID_PARAMS`）；只接受 `fuel_type`。拆分只返回源表实际存在的行，不补零；**图表层同样不接受缺失组合**：传 `--series-field` 时必须显式 `--missing-series error` 并确认完整类别×系列矩阵；若返回 `MISSING_SERIES_VALUE`，应报告缺口或请 Operator 在可证明零值语义时生成明确零值记录，不能自行补零或静默合并未知类别。原子聚合以同一 Result Contract 的 `sales` 求和为准；各分项之和应等于该车型总额，不平即报错而不是绘图。

只在用户明确要求动力/能源拆分（或输出内容确实需要）时才传 `split_by=fuel_type`。用于车型合计、销量构成或排名时，默认的 `brand_breakdown` 单系列契约已足够，不要额外拉一份 sparse 拆分矩阵。

示例：

```bash
.venv/bin/python -m jobs.cli --job auto-brand-breakdown \
  --job-param 'request={"brand":"小鹏汽车","month":"2026-11","split_by":"fuel_type"}' --format json
```

外部宿主已登记并授权时的调用示例（不代表本仓库恢复了 DSH-superagent）：

```text
/job auto-brand-breakdown {"brand":"小鹏汽车","month":"2026-10"}
/job auto-model-energy-sales {"brand":"腾势","model":"N8","energy":"BEV","month":"2026-10"}
/job auto-dataset-status {}
```

独立维护或本地验收时，从 Service 仓库根目录运行：

```bash
.venv/bin/python -m jobs.cli --job auto-brand-breakdown \
  --job-param 'request={"brand":"小鹏汽车","month":"2026-10"}' --format json
.venv/bin/python -m jobs.cli --job auto-dataset-status \
  --job-param 'request={}' --format json
```

查询过程只读。不向 Job 传文件路径、清单或 SQL。

需要图表时，转到 `mashang-diagram` Skill 的图表快速路径：将上述 `summary_json` 文件交给标准 `support.diagram.contract_chart` CLI（`--chart-type ranked_bar|trend_line|diverging_bar`，可加 `--png`）；不要自己写 SVG/Playwright 脚本，正文、表格、图表都使用同一批 Result Contract。`sales_trend` 的 `date_month` + `sales` 可直接作为 `--chart-type trend_line --time-field date_month --granularity month` 的输入（缺月会披露并断线）。

## 解释结果

- Job 封装的 Result Contract 位于 `summary_json`。仅在 `status=success` 时报告销量，注明 TP&MIX-ways 乘用车上险口径、查询月份、筛选条件和数据覆盖截止月。需要溯源时引用 `scope.data_source` 中的表名、registry 构建时间或摘要。
- `sales` 按底表粒度求和，单位为辆。品牌聚合保留厂商、所有权、国产/进口拆分行，车型销量合并子车型、驱动和动力拆分行，排名以品牌和车型区分同名车型。价格带使用一套 5 万档或 10 万档。
- 新能源渗透率用互斥燃料类别计算。同比以去年同月为基数，基数缺失或为零时返回 `null`。支持的动力代码为 `BEV/PHEV/EREV/FCEV/NEV/OTHER`，以表的实际维度为准。
- `DATA_NOT_AVAILABLE` 表示请求月份或趋势区间有缺月。报告已核验截止月，销量保持缺失。`NO_MATCH` 表示该月有数据，但实体或筛选条件无匹配。`AMBIGUOUS_MATCH` 需要确认候选。
- `ACCESS_DENIED` 来自宿主授权。遇到 `LOCAL_DATA_UNAVAILABLE`、`DATASET_BUSY`、`DATA_VERSION_UNVERIFIED`、`PARQUET_INVALID`、`SCHEMA_INVALID` 或 `DATA_QUALITY_FAILED` 时，报告受影响的表或查询范围及具体阻塞。
