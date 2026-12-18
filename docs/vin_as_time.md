# VIN AS Time Analyzer（V1.1.0）

`operators/vin_as_time.py` · 测试：`tests/test_vin_as_time.py`

## 研究结论

全量 272,397 辆车、29 个序列的验证，建立了对 **LSJ VIN 编码时间特征**的可量化认知：
**宏观高度有序、微观频繁逆序、主要扰动集中在小时级，同时存在少量长尾异常**。
27 个可计算相关性的序列均呈强正相关（Spearman 0.9109–1.0000）；相邻流水号时间
逆序率 45.02%；逆序幅度中位 2.14 小时、P90 23.86 小时、最大 1,029.77 小时。

## 定位

VIN AS Time Analyzer 是**生产时间规律分析基础能力**：检查 AS 时间字段完整性，分析
VIN 编号序列与 AS 时间的相关性、顺序一致性，比较 AS 与 QC、入库等时间字段，并重建
月度/日度编号—时间分布。缺失 AS 时间的序列插值保留为可选能力，不再是主职责。

AS 指 `delivery_inventory` 的源字段 `real_as_offline_time`（上游中文字段名为
“车辆最早的生产完成时间”，现有报告也用作“实际下线”时间）。**AS 的业务语义尚未由
源负责人确认，高相关也不等于生产时间已确认，不构成本算子对生产日期语义的认证。**

| 能力 | V1.1 定位 | 方法 |
|---|---|---|
| 时间锚点完整性检查 | 核心 | `profile()` |
| VIN 与 AS 时间相关性分析 | 核心 | `analyze_sequence()` |
| 生产编号顺序一致性验证 | 核心 | `analyze_sequence()` |
| AS 与 QC 等时间字段对比 | 核心 | `compare_time_fields()` |
| 生产时间轴重建 | 核心 | `production_timeline()` |
| 缺失时间插值 | 可选 | `estimate()` / `validate_leave_one_out()` |

不调用外部服务或模型，不刷新数据。锚点与输入数据由调用方传入，算子不自行读取
本机最新文件；源 CSV 不进入代码库。

## 编号序列定义

所有相关性指标都在**同一 VIN 序列内**独立计算，绝不跨序列混算：

- `manufacturer`：VIN 第 1–3 位（WMI）；
- `vehicle_feature_code`：VIN 第 4–8 位（VDS 特征）；
- `year_code`：VIN 第 10 位；
- `plant_code`：VIN 第 11 位；
- `sequence_key = VIN[0:8] + VIN[9:11]`（制造商 + 车辆特征 + 年款 + 工厂）；
- `serial = VIN[11:17]` 的 6 位数字流水号；第 9 位校验位不参与序列键。

`VinASTimeAnalyzer` 的输入是行映射（至少含 `vin`）。CSV 用 `from_csv()`，Parquet 用
`from_parquet()`；未显式传 `time_fields` 时，按列名 `*_time` / `*_date` 自动识别时间列。
`DEFAULT_TIME_FIELDS` 列出 `delivery_inventory` 的 11 个时间字段。

## `profile()` — 完整性、覆盖范围与唯一性

返回：

- `total_rows`、`valid_vin_rows`、`invalid_vin_rows`、`valid_vin_rate`（按 17 位 VIN 及
  校验位校验；无效 VIN 行跳过分析）；
- `unique_vins`、`duplicate_vin_rows`、`duplicate_vin_examples`；
- `sequence_count`；
- `time_fields[field]`：`valid`、`missing`、`invalid`、`coverage_rate`（valid / 有效
  VIN 行数）、`min`、`max`、`complete`、`invalid_examples`；
- `invalid_vin_examples`。

缺失时间不抛错，记录为 missing 并计入覆盖率；格式非法时间为 invalid。估算锚点仅由
该时间字段可解析的行构建；冲突的重复锚点（同序列同序号、不同时间）会报 `ValueError`。

## `analyze_sequence(time_field=None, *, anomaly_limit=20)` — 相关性与顺序一致性

对每个序列返回 `sequence_key`（含四个组成字段）、`n_rows`、`n_time`、
`n_missing_time`、`correlation_n`，以及：

- `pearson`、`spearman`、`kendall_tau`：序号与时间（秒）的 Pearson、Spearman、Kendall
  tau-b。每项都带 `correlation_n`；n<3 或常量序列返回 `None`，原因见
  `correlation_reason`（`INSUFFICIENT_SAMPLE` / `CONSTANT_VALUES`）。
- `adjacent_pairs`、`reverse_pairs`、`reverse_rate`、`max_reverse_hours`：同序列按
  serial 升序后的相邻记录（不要求编号连续），后一条时间早于前一条记为逆序；逆序率 =
  逆序对数 / 相邻对数；`max_reverse_hours` 为最大逆序时间差（小时）。
- **时间逆序幅度（Time Inversion Magnitude）**：`time_inversion_magnitude` 对同一序列内
  所有负向相邻对取 `(前一条时间 − 后一条时间)` 的小时数，返回 `n`、`mean_hours`、
  `median_hours`、`p90_hours`、`max_hours`；无逆序时 `n=0`，其余为 `null`。它描述
  逆序有多严重，不等同于逆序率。
- `serial_gap_1_pairs`、`serial_gap_1_reverse_pairs`、`serial_gap_1_reverse_rate`：
  只取 `serial` 差恰为 1 的相邻对，作为补充口径。
- `anomalies`：按逆序时间差降序的前 `anomaly_limit` 条，每条含
  `lower_serial_vin`、`upper_serial_vin`、`lower_serial`、`upper_serial`、
  `serial_gap`、`lower_time`、`upper_time`、`reverse_hours`；`anomalies_total` 为全部
  逆序对数，`anomalies_complete` 表示是否全部返回（`anomaly_limit=None` 返回全部）。
- 顶层 `summary` 汇总序列数、可算相关的序列数、总相邻/逆序对数和率、**全体逆序对的
  Time Inversion Magnitude 分布**，以及**按序列等权**的 Pearson/Spearman/Kendall 的
  最小值、中位数、最大值；不计算跨序列合并相关系数。

`note` 固定提示：相关性只在同一 VIN 序列内独立计算；高相关不确认 AS 业务语义或因果。

## `compare_time_fields(fields=None, *, base_field=None, examples=5)` — 时间字段对比

默认以 `time_field`（AS）为基准，对比其余所有时间字段；可用 `fields` 指定子集，
`base_field` 指定基准。每项返回：

- `base_field`、`field`、`n`（两侧都有效）、`missing_either`（至少一侧缺失的行数）；
- `mean_hours`、`median_hours`、`p90_hours`、`min_hours`、`max_hours`：差值
  `field - base_field` 的小时数分布；
- `negative`、`zero`、`negative_rate` 与 `negative_examples`（按差值最负排序）。

负值保留在分布中并单独计数。AS 至 QC 即 `real_qc_offline_time - real_as_offline_time`。
`compare_time_fields()` 返回 `base_field`、`row_count`、`comparisons` 与说明。

## `production_timeline(time_field=None, *, sequence_key=None, include_daily=True)` — 时间轴

按 `(period, sequence_key)` 聚合有效时间记录，返回 `monthly` 与（默认写入的）`daily`
列表，以及 `month_count` / `day_count`。每行含：`period`（`YYYY-MM` 或 `YYYY-MM-DD`）、
`sequence_key`、`count`、`min_serial`、`max_serial`、`min_time`、`max_time`。
`sequence_key` 可选过滤；`include_daily=False` 只算月度。跨序列不合并流水号范围。

## 可选插值（V1.0 保留）

`VinASTimeAnalyzer` 继承 `VinASTimeEstimator` 的 V1.0 方法：`estimate(vin)`、
`estimate_serial(serial, prefix, year_code, plant)`、`validate_leave_one_out()`。
`VinASTimeEstimator` 保留为锚点/插值兼容入口。

1. 同序列存在精确锚点：`OBSERVED`，不受质量门禁影响。
2. 否则找同序列最近的下界、上界锚点。
3. 起止时间非逆序时按
   `t = t_lo + (t_hi - t_lo) * (serial - s_lo) / (s_hi - s_lo)` 插值。
4. 默认拒绝：外推、未知序列、时间逆序、序号跨度 > 1,000、时间跨度 > 168 小时；
   `Policy` 可配置。输出 `Estimate` 含 `status`、`reason`、`observed_as_time`、
   `estimated_as_time`、上下界锚点以及版本、源字段、生效阈值。

`VinASTimeEstimator` 在只剩锚点插值需求时仍可直接使用严格入口；`VinASTimeAnalyzer`
的 `profile()` 允许缺失时间，用于数据分析。

## 使用

```python
from operators.vin_as_time import DEFAULT_TIME_FIELDS, Policy, VinASTimeAnalyzer

a = VinASTimeAnalyzer.from_parquet(
    "data/production/delivery_inventory.parquet", time_fields=DEFAULT_TIME_FIELDS
)
print(a.profile())
seq = a.analyze_sequence()             # 每个 VIN 序列独立
cmp = a.compare_time_fields()           # 默认 AS 对 QC/入库等字段
tl = a.production_timeline()            # 月度 + 日度
```

CSV 入口：`VinASTimeAnalyzer.from_csv("rows.csv")`。V1.0 插值 CLI 保持：

```bash
.venv/bin/python -m operators.vin_as_time --anchors anchors.csv \
  --serial 788545 --prefix LSJEH43C --year-code S --plant Z
.venv/bin/python -m operators.vin_as_time --anchors anchors.csv --validate
.venv/bin/python -m pytest tests/test_vin_as_time.py -q
```

`--input` 只需含 `vin` 列。本算子不进入 `operators/registry.json` 的订单聚合意图表：
它没有 `order_data` DataFrame 输入，也没有查询路由意图。

## 全量验收（2026-12-18，delivery_inventory）

20/20 单元测试通过（含 V1.0 插值兼容回归和 V1.1 分析接口）。
全量登记数据集 `delivery_inventory`：272,397 行，`data_asof` 2026-12-18 09:27:07，
`refresh_status=refreshed`。全部 272,397 个 VIN 通过校验且唯一；29 个序列（WMI 全部为
`LSJ`，10 个特征代码、7 个年款、2 个工厂的组合）。

**profile()**：AS 有效 272,395，缺失 2（LS9 缺失 0），非法 0，覆盖率 99.9993%；
时间范围 2021-12-02 17:08:59 至 2026-12-18 10:02:05。其他字段缺失/异常按 `profile()`
逐字段披露。

**analyze_sequence()**：27/29 个序列满足 n>=3 并可计算相关性；余下 2 个序列分别只有
1、2 条有效 AS（`INSUFFICIENT_SAMPLE`）。27 个可算序列：

| 指标 | 最小 | 中位数 | 最大 |
|---|---:|---:|---:|
| Pearson | 0.8745 | 0.9851 | 0.9981 |
| Spearman | 0.9109 | 0.9995 | 1.0000 |
| Kendall tau-b | 0.7654 | 0.9890 | 0.9977 |

同序列按 serial 排序的相邻记录共 272,366 对，其中 122,628 对时间逆序（45.02%）；
`serial` 差恰为 1 的 135,026 对中有 62,641 对逆序（46.39%）。逆序幅度
（Time Inversion Magnitude）在全部 122,628 个逆序对上：均值 11.41 小时、中位
2.14 小时、P90 23.86 小时、最大 1,029.77 小时；逐序列值见 `sequence_metrics.csv`。
**序列级相关系数很高，但局部相邻流水号的时间逆序并不罕见**，因此不能把流水号顺序当作严格生产顺序，也不能
把高相关当作 AS 语义确认。该结果覆盖 `delivery_inventory` 中全部 29 个序列（WMI 均为
`LSJ`）：在该数据集内不是 LS9 局部规律，但不能外推至其他制造商/未覆盖车辆。

**compare_time_fields()**：AS→QC 有效对比 272,256 条，均值 48.48 小时、中位 10.96 小时、
P90 99.41 小时，负值 0。其余字段也有负值（例如 `actual_in_inv_time` 69、
`actual_waybill_out_time` 51、`real_in_dc_time` 35、`order_binding_time` 2,326、
`real_out_vdc_time` 110、`attribute_dealer_date` 3），已通过 `negative` /
`negative_examples` 单独披露，需按字段语义核查。

**production_timeline()**：月度 `period×sequence` 分组 251 条，日度 3,292 条；逐组给出
车辆数与 serial 的最小/最大值。验证证据保存于
`workspace/scratch/vin_as_time_v11_20261218/validation_summary.json`、
`sequence_metrics.csv`、`monthly_timeline.csv`（只读验收产物，不是登记数据资产）。

## 边界

AS 业务含义、数据契约、质量阈值和外部验证仍须在生产采用前确认。当前未接入数据刷新、
Job、Skill 或定时任务，不新增 Skill、Job、登记数据或第三方依赖（相关性使用项目已有
SciPy）。V1.0 的 1,170 条 LS9 留一检验结果与旧验证见该次交付记录；V1.1 的性能和
相关性不是对插值精度的保证。
