# Job Catalog

> 本文件由 `python -m jobs.catalog --generate` 从 `jobs/config/jobs_config.json` 生成，请勿手工编辑。
> 结构化发现：`python -m jobs.cli --list --format json`；单项执行契约：`python -m jobs.cli --describe JOB_ID --format json`。

## 先直接、再发现

1. Skill 的已知任务路由已经给出 Job（如 Query ID → `auto-*`）：直接按参数调用，**不要**先 `--list`、`--describe` 或读 README。
2. 只有参数、副作用或输出契约不确定时，运行一次 `python -m jobs.cli --describe JOB_ID --format json`。
3. 仍不知道用哪个 Job 时，才运行 `python -m jobs.cli --list --format json` 或阅读本目录。

## 路由规则

| 类别 | Job | 何时使用 | 何时不用 |
|---|---|---|---|
| 汽车上险查询 | `auto-market-overview` | 用户需要某月的全国市场总量、同比或新能源渗透率 | 需要品牌、车型、区域或价格带拆分时，改用对应的 auto-* 查询 |
| 汽车上险查询 | `auto-brand-sales` | 用户给出明确品牌和月份，询问该品牌销量 | 要看品牌排名用 auto-brand-ranking；要看分车型组成用 auto-brand-breakdown |
| 汽车上险查询 | `auto-brand-breakdown` | 需要某品牌某月的车型销量构成，或需要按动力拆分（split_by=fuel_type） | 只问品牌总量用 auto-brand-sales；只问排名用 auto-brand-ranking |
| 汽车上险查询 | `auto-model-sales` | 用户给出明确车型和月份，询问该车型销量 | 问排名用 auto-model-ranking；问分动力销量用 auto-model-energy-sales |
| 汽车上险查询 | `auto-model-energy-sales` | 需要某车型某月的分动力销量（需给出 energy） | 在不知道动力拆分时，先用 auto-model-sales；需要整体品牌结构时用 auto-brand-breakdown |
| 汽车上险查询 | `auto-model-ranking` | 需要某月车型销量排行（可用 limit 控制条数） | 需要单车型销量用 auto-model-sales；需要分动力车型销量用 auto-model-energy-sales |
| 汽车上险查询 | `auto-brand-ranking` | 需要某月品牌销量排行（可用 limit 控制条数） | 需要单品牌销量用 auto-brand-sales |
| 汽车上险查询 | `auto-geo-sales` | 用户问某月区域、省份或城市销量结构 | 问全国总量用 auto-market-overview；问跨月区域趋势用 auto-sales-trend（topic=geo） |
| 汽车上险查询 | `auto-price-segment` | 用户问某月价格带销量结构或 5 万/10 万档分布 | 问跨月价格带趋势用 auto-sales-trend（topic=price） |
| 汽车上险查询 | `auto-product-segment` | 用户问某月上汽细分市场销量结构 | 问跨月细分市场趋势用 auto-sales-trend（topic=product） |
| 汽车上险查询 | `auto-sales-trend` | 需要跨月趋势，或按主题查看某实体/市场的时间走势 | 只查单月某实体销量时，改用对应的单月查询；topic 必须属于允许的六个主题 |
| 汽车上险查询 | `auto-dataset-status` | 需要确认可用月份、数据覆盖或版本时；查询参数不确定时先查它 | 已经有明确月份和实体时不要重复调用；直接执行对应查询 |
| 订单分析 | `daily_lock_count` | 用户要某一自然日的全量锁单总量（默认口径） | 需要车系、车型、城市过滤或日期区间时，本 Job 的参数白名单不提供这些字段；改用已有 CLI/Operator 并说明该入口未登记 Job |
| 订单分析 | `launch_review` | 复盘单个代际从上市到观察日的核心指标和数据覆盖 | 跨代际等日龄对比、数据刷新或发送 |
| 库存分析 | `inventory_distribution` | 用户需要按库存范围查看库存总量、分车型、车型项目/迭代、动力配置、配置版本或完整配置分布；用户要核验 Model_Code 分类覆盖率、VIN 车系冲突或库存数据质量 | 需要刷新交付-库存数据时使用 data_refresh_delivery_inventory；需要订单锁单分析时使用订单分析 Job；需要新增或修改算子、规则或数据时，不走本 Job |
| 销售监控 | `monitor_sync` | 用户明确要「刷新订单并运行/发送销售监控」，即原 make monitor-sync 的流程 | 只要查看现有监控、不刷新数据时用 sales-monitor / sales-monitor-dry-run（尚未登记为 Job）；只需要刷新订单数据时用 data_refresh_order_data；未获发送授权时用 dry=1 |
| 生产数据刷新 | `data_refresh_daily` | 日常订单与下发线索刷新（Daily pipeline） | 只需要单表时用对应 data_refresh_* Job；需要全量其余数据集时使用对应独立入口并另行授权 |
| 生产数据刷新 | `data_refresh_tableau_hs` | 需要同时更新 Tableau HS 四张数据集时 | 只需单表时用对应的 data_refresh_* Job；上险月表用 update_tp_and_mix_ways_dataset |
| 生产数据刷新 | `data_refresh_order_data` | 只需要刷新订单 Parquet 时 | 要同时刷新下发线索用 data_refresh_daily |
| 生产数据刷新 | `data_refresh_assign_data` | 只需要刷新下发线索时 | 要同时刷新订单用 data_refresh_daily |
| 生产数据刷新 | `data_refresh_config_attribute` | 只需要刷新选配信息时 | 要一次刷新多张 Tableau HS 表用 data_refresh_tableau_hs |
| 生产数据刷新 | `data_refresh_lock_attribution` | 只需要刷新锁单归因时 | 要一次刷新多张 Tableau HS 表用 data_refresh_tableau_hs |
| 生产数据刷新 | `update_tp_and_mix_ways_dataset` | 需要刷新乘用车上险月度数据（TP&MIX-ways 六张月表）时 | 不要用于订单或其它生产数据表；它们由 data_refresh_* Job 负责 |
| 生产数据刷新 | `data_refresh_delivery_inventory` | 只需要刷新交付-库存时 | 要一次刷新多张 Tableau HS 表用 data_refresh_tableau_hs |
| 生产数据刷新 | `data_refresh_test_drive_data` | 只需要刷新试驾数据时 | 常规每日链不包含试驾数据；不要用 data_refresh_daily 代替 |

## 总表

| Job ID | 名称 | 类别 | 意图 | 副作用 | 必填参数 | 超时(秒) |
|---|---|---|---|---|---|---:|
| `auto-market-overview` | 全国市场销量、同比、渗透率 | 汽车上险查询 | 查询指定月份全国乘用车市场总销量、同比与新能源渗透率。 | `read-only` | `request` | 120 |
| `auto-brand-sales` | 指定品牌销量 | 汽车上险查询 | 查询指定品牌在指定月份的销量。 | `read-only` | `request` | 120 |
| `auto-brand-breakdown` | 品牌分车型销量组成 | 汽车上险查询 | 查询指定品牌某月按车型拆分的销量组成。 | `read-only` | `request` | 120 |
| `auto-model-sales` | 指定车型销量 | 汽车上险查询 | 查询指定车型在指定月份的销量。 | `read-only` | `request` | 120 |
| `auto-model-energy-sales` | 指定车型分动力销量 | 汽车上险查询 | 查询指定车型某月、指定动力的销量。 | `read-only` | `request` | 120 |
| `auto-model-ranking` | 车型销量排名 | 汽车上险查询 | 查询指定月份车型销量排名。 | `read-only` | `request` | 120 |
| `auto-brand-ranking` | 品牌销量排名 | 汽车上险查询 | 查询指定月份品牌销量排名。 | `read-only` | `request` | 120 |
| `auto-geo-sales` | 区域市场销量 | 汽车上险查询 | 查询指定月份区域市场销量（可按区域/省份/城市等维度）。 | `read-only` | `request` | 120 |
| `auto-price-segment` | 价格带市场结构 | 汽车上险查询 | 查询指定月份价格带市场结构。 | `read-only` | `request` | 120 |
| `auto-product-segment` | 产品细分市场结构 | 汽车上险查询 | 查询指定月份产品细分市场结构。 | `read-only` | `request` | 120 |
| `auto-sales-trend` | 按主题查询月度销量趋势 | 汽车上险查询 | 按主题查询月度销量趋势（market/brand/model/geo/price/product）。 | `read-only` | `request` | 120 |
| `auto-dataset-status` | 数据覆盖时间与可用性 | 汽车上险查询 | 查看上险数据覆盖月份、版本与可用性。 | `read-only` | — | 120 |
| `daily_lock_count` | Daily Lock Count | 订单分析 | 查询指定自然日的全量锁单数。 | `read-only` | `date` | 120 |
| `launch_review` | 车型上市复盘 | 订单分析 | 按代际和完整观察日复盘上市、产品、转化、渠道和交付。 | `read-only` | `generation`, `as_of` | 180 |
| `inventory_distribution` | 库存结构查询（Inventory Distribution） | 库存分析 | 查询当前或历史时点的库存结构：库存范围、Model_Code 分车型/项目/动力/配置/完整配置分布及质量核查。 | `read-only` | — | 120 |
| `monitor_sync` | 刷新订单并运行销售监控 | 销售监控 | 通过 data_refresh_order_data 受控刷新订单数据，再按代际/阶段运行销售监控并（非 dry-run 时）发送飞书卡片。 | `production-write+external-notify` | — | 2700 |
| `data_refresh_daily` | Data refresh daily + status | 生产数据刷新 | 刷新订单数据（order_data）与下发线索（assign_data），并读取状态、比较刷新前后。 | `production-write` | — | 2100 |
| `data_refresh_tableau_hs` | Tableau HS refresh + status | 生产数据刷新 | 一次刷新订单、选配、锁单归因和交付库存四张 Tableau HS 相关数据集。 | `production-write` | — | 3900 |
| `data_refresh_order_data` | Refresh order_data + status | 生产数据刷新 | 刷新订单数据（order_data）单表。 | `production-write` | — | 2100 |
| `data_refresh_assign_data` | Refresh assign_data + status | 生产数据刷新 | 刷新下发线索（assign_data）单表。 | `production-write` | — | 2100 |
| `data_refresh_config_attribute` | Refresh config_attribute + status | 生产数据刷新 | 刷新选配信息（config_attribute）单表。 | `production-write` | — | 2100 |
| `data_refresh_lock_attribution` | Refresh lock_attribution + status | 生产数据刷新 | 刷新锁单归因（lock_attribution）单表。 | `production-write` | — | 2100 |
| `update_tp_and_mix_ways_dataset` | Refresh and verify TP&MIX-ways | 生产数据刷新 | 从 Tableau 更新并校验 TP&MIX-ways 上险六张月表及其 raw、registry、quality 与发布事务记录。 | `production-write` | — | 2100 |
| `data_refresh_delivery_inventory` | Refresh delivery_inventory + status | 生产数据刷新 | 刷新人交付-库存（delivery_inventory）单表。 | `production-write` | — | 2100 |
| `data_refresh_test_drive_data` | Refresh test_drive_data + status | 生产数据刷新 | 刷新试驾数据（test_drive_data）单表。 | `production-write` | — | 2100 |

## 逐项执行契约

### `auto-market-overview` · 全国市场销量、同比、渗透率

- **类别**：汽车上险查询
- **意图**：查询指定月份全国乘用车市场总销量、同比与新能源渗透率。
- **副作用**：`read-only`
- **授权**：只读；无需写入授权；调用方负责身份与本地数据访问授权。
- **超时**：120 秒
- **适用**：用户需要某月的全国市场总量、同比或新能源渗透率
- **不适用**：需要品牌、车型、区域或价格带拆分时，改用对应的 auto-* 查询
- **参数**：
  - `request`（str，必填，默认 `{}`）
- **输入契约**：request 为 JSON 对象字符串；必填 month（YYYY-MM）；market_overview 不接受 energy 预过滤。
- **输出契约**：summary_json 为上险查询 Result Contract（status/scope/result/errors/warnings）；成功后数据在 result.tables[].rows。外层是 Job 执行记录（job_id/status/returncode/summary_json/artifacts/error）。

### `auto-brand-sales` · 指定品牌销量

- **类别**：汽车上险查询
- **意图**：查询指定品牌在指定月份的销量。
- **副作用**：`read-only`
- **授权**：只读；无需写入授权；调用方负责身份与本地数据访问授权。
- **超时**：120 秒
- **适用**：用户给出明确品牌和月份，询问该品牌销量
- **不适用**：要看品牌排名用 auto-brand-ranking；要看分车型组成用 auto-brand-breakdown
- **参数**：
  - `request`（str，必填，默认 `{}`）
- **输入契约**：request 为 JSON 对象字符串；必填 brand、month；brand 别名由查询引擎解析。
- **输出契约**：summary_json 为上险查询 Result Contract（status/scope/result/errors/warnings）；成功后数据在 result.tables[].rows。外层是 Job 执行记录（job_id/status/returncode/summary_json/artifacts/error）。

### `auto-brand-breakdown` · 品牌分车型销量组成

- **类别**：汽车上险查询
- **意图**：查询指定品牌某月按车型拆分的销量组成。
- **副作用**：`read-only`
- **授权**：只读；无需写入授权；调用方负责身份与本地数据访问授权。
- **超时**：120 秒
- **适用**：需要某品牌某月的车型销量构成，或需要按动力拆分（split_by=fuel_type）
- **不适用**：只问品牌总量用 auto-brand-sales；只问排名用 auto-brand-ranking
- **参数**：
  - `request`（str，必填，默认 `{}`）
- **输入契约**：request 为 JSON 对象字符串；必填 brand、month；可选 split_by=fuel_type 做动力拆分（与 dimension 互斥）；其余允许字段见 data/contracts/query_catalog.json。
- **输出契约**：summary_json 为上险查询 Result Contract（status/scope/result/errors/warnings）；成功后数据在 result.tables[].rows。外层是 Job 执行记录（job_id/status/returncode/summary_json/artifacts/error）。

### `auto-model-sales` · 指定车型销量

- **类别**：汽车上险查询
- **意图**：查询指定车型在指定月份的销量。
- **副作用**：`read-only`
- **授权**：只读；无需写入授权；调用方负责身份与本地数据访问授权。
- **超时**：120 秒
- **适用**：用户给出明确车型和月份，询问该车型销量
- **不适用**：问排名用 auto-model-ranking；问分动力销量用 auto-model-energy-sales
- **参数**：
  - `request`（str，必填，默认 `{}`）
- **输入契约**：request 为 JSON 对象字符串；必填 model、month。
- **输出契约**：summary_json 为上险查询 Result Contract（status/scope/result/errors/warnings）；成功后数据在 result.tables[].rows。外层是 Job 执行记录（job_id/status/returncode/summary_json/artifacts/error）。

### `auto-model-energy-sales` · 指定车型分动力销量

- **类别**：汽车上险查询
- **意图**：查询指定车型某月、指定动力的销量。
- **副作用**：`read-only`
- **授权**：只读；无需写入授权；调用方负责身份与本地数据访问授权。
- **超时**：120 秒
- **适用**：需要某车型某月的分动力销量（需给出 energy）
- **不适用**：在不知道动力拆分时，先用 auto-model-sales；需要整体品牌结构时用 auto-brand-breakdown
- **参数**：
  - `request`（str，必填，默认 `{}`）
- **输入契约**：request 为 JSON 对象字符串；必填 model、energy、month；energy 取值 BEV/PHEV/EREV/FCEV/NEV/OTHER（以表实际维度为准）。
- **输出契约**：summary_json 为上险查询 Result Contract（status/scope/result/errors/warnings）；成功后数据在 result.tables[].rows。外层是 Job 执行记录（job_id/status/returncode/summary_json/artifacts/error）。

### `auto-model-ranking` · 车型销量排名

- **类别**：汽车上险查询
- **意图**：查询指定月份车型销量排名。
- **副作用**：`read-only`
- **授权**：只读；无需写入授权；调用方负责身份与本地数据访问授权。
- **超时**：120 秒
- **适用**：需要某月车型销量排行（可用 limit 控制条数）
- **不适用**：需要单车型销量用 auto-model-sales；需要分动力车型销量用 auto-model-energy-sales
- **参数**：
  - `request`（str，必填，默认 `{}`）
- **输入契约**：request 为 JSON 对象字符串；必填 month；可选 limit（正整数，默认 10）。
- **输出契约**：summary_json 为上险查询 Result Contract（status/scope/result/errors/warnings）；成功后数据在 result.tables[].rows。外层是 Job 执行记录（job_id/status/returncode/summary_json/artifacts/error）。

### `auto-brand-ranking` · 品牌销量排名

- **类别**：汽车上险查询
- **意图**：查询指定月份品牌销量排名。
- **副作用**：`read-only`
- **授权**：只读；无需写入授权；调用方负责身份与本地数据访问授权。
- **超时**：120 秒
- **适用**：需要某月品牌销量排行（可用 limit 控制条数）
- **不适用**：需要单品牌销量用 auto-brand-sales
- **参数**：
  - `request`（str，必填，默认 `{}`）
- **输入契约**：request 为 JSON 对象字符串；必填 month；可选 limit（正整数，默认 10）。
- **输出契约**：summary_json 为上险查询 Result Contract（status/scope/result/errors/warnings）；成功后数据在 result.tables[].rows。外层是 Job 执行记录（job_id/status/returncode/summary_json/artifacts/error）。

### `auto-geo-sales` · 区域市场销量

- **类别**：汽车上险查询
- **意图**：查询指定月份区域市场销量（可按区域/省份/城市等维度）。
- **副作用**：`read-only`
- **授权**：只读；无需写入授权；调用方负责身份与本地数据访问授权。
- **超时**：120 秒
- **适用**：用户问某月区域、省份或城市销量结构
- **不适用**：问全国总量用 auto-market-overview；问跨月区域趋势用 auto-sales-trend（topic=geo）
- **参数**：
  - `request`（str，必填，默认 `{}`）
- **输入契约**：request 为 JSON 对象字符串；必填 month；可用 region/province/city/dimension 等该表维度作为筛选或分组。
- **输出契约**：summary_json 为上险查询 Result Contract（status/scope/result/errors/warnings）；成功后数据在 result.tables[].rows。外层是 Job 执行记录（job_id/status/returncode/summary_json/artifacts/error）。

### `auto-price-segment` · 价格带市场结构

- **类别**：汽车上险查询
- **意图**：查询指定月份价格带市场结构。
- **副作用**：`read-only`
- **授权**：只读；无需写入授权；调用方负责身份与本地数据访问授权。
- **超时**：120 秒
- **适用**：用户问某月价格带销量结构或 5 万/10 万档分布
- **不适用**：问跨月价格带趋势用 auto-sales-trend（topic=price）
- **参数**：
  - `request`（str，必填，默认 `{}`）
- **输入契约**：request 为 JSON 对象字符串；必填 month；可用 price_band、price_grain、dimension 等该表字段。
- **输出契约**：summary_json 为上险查询 Result Contract（status/scope/result/errors/warnings）；成功后数据在 result.tables[].rows。外层是 Job 执行记录（job_id/status/returncode/summary_json/artifacts/error）。

### `auto-product-segment` · 产品细分市场结构

- **类别**：汽车上险查询
- **意图**：查询指定月份产品细分市场结构。
- **副作用**：`read-only`
- **授权**：只读；无需写入授权；调用方负责身份与本地数据访问授权。
- **超时**：120 秒
- **适用**：用户问某月上汽细分市场销量结构
- **不适用**：问跨月细分市场趋势用 auto-sales-trend（topic=product）
- **参数**：
  - `request`（str，必填，默认 `{}`）
- **输入契约**：request 为 JSON 对象字符串；必填 month；可用 segment、dimension 等该表字段。
- **输出契约**：summary_json 为上险查询 Result Contract（status/scope/result/errors/warnings）；成功后数据在 result.tables[].rows。外层是 Job 执行记录（job_id/status/returncode/summary_json/artifacts/error）。

### `auto-sales-trend` · 按主题查询月度销量趋势

- **类别**：汽车上险查询
- **意图**：按主题查询月度销量趋势（market/brand/model/geo/price/product）。
- **副作用**：`read-only`
- **授权**：只读；无需写入授权；调用方负责身份与本地数据访问授权。
- **超时**：120 秒
- **适用**：需要跨月趋势，或按主题查看某实体/市场的时间走势
- **不适用**：只查单月某实体销量时，改用对应的单月查询；topic 必须属于允许的六个主题
- **参数**：
  - `request`（str，必填，默认 `{}`）
- **输入契约**：request 为 JSON 对象字符串；必填 topic；时间必填 month，或同时给 start_month 与 end_month（YYYY-MM）；其余字段以该 topic 对应的表维度为准。
- **输出契约**：summary_json 为上险查询 Result Contract（status/scope/result/errors/warnings）；成功后数据在 result.tables[].rows。外层是 Job 执行记录（job_id/status/returncode/summary_json/artifacts/error）。

### `auto-dataset-status` · 数据覆盖时间与可用性

- **类别**：汽车上险查询
- **意图**：查看上险数据覆盖月份、版本与可用性。
- **副作用**：`read-only`
- **授权**：只读；无需写入授权；调用方负责身份与本地数据访问授权。
- **超时**：120 秒
- **适用**：需要确认可用月份、数据覆盖或版本时；查询参数不确定时先查它
- **不适用**：已经有明确月份和实体时不要重复调用；直接执行对应查询
- **参数**：
  - `request`（str，默认 `{}`）
- **输入契约**：request 为 JSON 对象字符串；无必填字段；不接受文件路径、清单或 SQL。
- **输出契约**：summary_json 为上险查询 Result Contract（status/scope/result/errors/warnings）；成功后数据在 result.tables[].rows。外层是 Job 执行记录（job_id/status/returncode/summary_json/artifacts/error）。

### `daily_lock_count` · Daily Lock Count

- **类别**：订单分析
- **意图**：查询指定自然日的全量锁单数。
- **副作用**：`read-only`
- **授权**：只读；无需写入授权；调用方负责身份与本地数据访问授权。
- **超时**：120 秒
- **适用**：用户要某一自然日的全量锁单总量（默认口径）
- **不适用**：需要车系、车型、城市过滤或日期区间时，本 Job 的参数白名单不提供这些字段；改用已有 CLI/Operator 并说明该入口未登记 Job
- **参数**：
  - `date`（date，必填）
- **输入契约**：date 必填，格式 YYYY-MM-DD；Job 固定调用 daily_lock_count --date <date> --format json，不暴露其他筛选。
- **输出契约**：summary_json 为 Result Contract（scope/result/artifacts/followup_context/errors/warnings），给出单日锁单量、口径与窗口。

### `launch_review` · 车型上市复盘

- **类别**：订单分析
- **意图**：按代际和完整观察日复盘上市、产品、转化、渠道和交付。
- **副作用**：`read-only`
- **授权**：只读本地登记数据，不刷新、不发送。
- **超时**：180 秒
- **适用**：复盘单个代际从上市到观察日的核心指标和数据覆盖
- **不适用**：跨代际等日龄对比、数据刷新或发送
- **参数**：
  - `generation`（pattern，必填，pattern `[A-Za-z0-9_]+`）
  - `as_of`（date，必填）
- **输入契约**：generation 为业务定义代际，as_of 为 YYYY-MM-DD 完整观察日，两项必填。
- **输出契约**：summary_json 为 Result Contract，result.modules 含五模块 21 项及状态（含活跃门店数及城市分级），profiles 含年龄和上牌城市等级。缺项返回 partial_success。

### `inventory_distribution` · 库存结构查询（Inventory Distribution）

- **类别**：库存分析
- **意图**：查询当前或历史时点的库存结构：库存范围、Model_Code 分车型/项目/动力/配置/完整配置分布及质量核查。
- **副作用**：`read-only`
- **授权**：只读；无需写入授权；调用方负责身份与本地数据访问授权。
- **超时**：120 秒
- **适用**：用户需要按库存范围查看库存总量、分车型、车型项目/迭代、动力配置、配置版本或完整配置分布；用户要核验 Model_Code 分类覆盖率、VIN 车系冲突或库存数据质量
- **不适用**：需要刷新交付-库存数据时使用 data_refresh_delivery_inventory；需要订单锁单分析时使用订单分析 Job；需要新增或修改算子、规则或数据时，不走本 Job
- **参数**：
  - `request`（str，默认 `{}`）
- **输入契约**：request 为 JSON 对象字符串；允许 scope（all/dc/domestic_dc/core，默认 core）、model、project、group_by（model/project/powertrain/trim/model_code，可字符串或数组）、as_of（YYYY-MM-DD，可选）；未知字段拒绝。
- **输出契约**：summary_json 为 Result Contract（status/script/scope/result/followup_context/errors/warnings）；result 含 summary、model_rows、project_rows、model_code_rows、quality_rows、group_rows、exception_rows。summary.classification_coverage 为按车辆数加权分类覆盖率（另附未加权 Model_Code 字典计数）；exception_rows 保留 VIN 车系冲突清单，不自动修正。

### `monitor_sync` · 刷新订单并运行销售监控

- **类别**：销售监控
- **意图**：通过 data_refresh_order_data 受控刷新订单数据，再按代际/阶段运行销售监控并（非 dry-run 时）发送飞书卡片。
- **副作用**：`production-write+external-notify`
- **授权**：写订单数据并可能发送飞书卡片：须明确授权；dry=1 只预览卡片也仍会刷新订单数据。
- **超时**：2700 秒
- **适用**：用户明确要「刷新订单并运行/发送销售监控」，即原 make monitor-sync 的流程
- **不适用**：只要查看现有监控、不刷新数据时用 sales-monitor / sales-monitor-dry-run（尚未登记为 Job）；只需要刷新订单数据时用 data_refresh_order_data；未获发送授权时用 dry=1
- **参数**：
  - `series`（str，默认 ``）
  - `phase`（str，默认 ``）
  - `dry`（pattern，默认 `0`，pattern `0|1`）
  - `allow_stale`（pattern，默认 `0`，pattern `0|1`）
  - `refresh_ts`（str，默认 ``）
- **输入契约**：series/phase 可空（逗号分隔代际/阶段）；dry=0|1（1=只预览卡片，仍刷新订单）；allow_stale=0|1（1=显式允许 no_new_data 的 stale 继续并传给 monitor）；refresh_ts 可空（ISO，默认刷新完成时刻）。环境变量 MOBILE=1 会传给订单刷新。
- **输出契约**：summary_json 为 Workflow Result Contract（沿用 vehicle_sales_monitor 的 scope/result/warnings/errors）；result.refresh 为 data_refresh_order_data 回执摘要，result.gate 为回执门控判定，result.cards 为 dry-run 预览卡片；外层为 jobs.adapter 执行记录。

### `data_refresh_daily` · Data refresh daily + status

- **类别**：生产数据刷新
- **意图**：刷新订单数据（order_data）与下发线索（assign_data），并读取状态、比较刷新前后。
- **副作用**：`production-write`
- **授权**：生产写入：须独立、明确授权；仅主 checkout 执行，与其他生产 Job 共用写锁。
- **超时**：2100 秒
- **适用**：日常订单与下发线索刷新（Daily pipeline）
- **不适用**：只需要单表时用对应 data_refresh_* Job；需要全量其余数据集时使用对应独立入口并另行授权
- **参数**：
  - （无）
- **输入契约**：无参数；固定范围 order_data、assign_data。
- **输出契约**：summary_json 为 jobs.production 刷新回执（含 status/before/after/changed_datasets/record_path 等；order_data、data-refresh-daily、lock_attribution 为 V2 还有 outcome/dataset_results）。必须同时检查外层 Job status 与内层 status；内层可为 success/no_new_data/failed/verification_failed/timeout/busy/running。

### `data_refresh_tableau_hs` · Tableau HS refresh + status

- **类别**：生产数据刷新
- **意图**：一次刷新订单、选配、锁单归因和交付库存四张 Tableau HS 相关数据集。
- **副作用**：`production-write`
- **授权**：生产写入：须独立、明确授权；仅主 checkout 执行，与其他生产 Job 共用写锁。
- **超时**：3900 秒
- **适用**：需要同时更新 Tableau HS 四张数据集时
- **不适用**：只需单表时用对应的 data_refresh_* Job；上险月表用 update_tp_and_mix_ways_dataset
- **参数**：
  - （无）
- **输入契约**：无参数；固定范围 order_data、config_attribute、lock_attribution、delivery_inventory。
- **输出契约**：summary_json 为 jobs.production 刷新回执（含 status/before/after/changed_datasets/record_path 等；order_data、data-refresh-daily、lock_attribution 为 V2 还有 outcome/dataset_results）。必须同时检查外层 Job status 与内层 status；内层可为 success/no_new_data/failed/verification_failed/timeout/busy/running。

### `data_refresh_order_data` · Refresh order_data + status

- **类别**：生产数据刷新
- **意图**：刷新订单数据（order_data）单表。
- **副作用**：`production-write`
- **授权**：生产写入：须独立、明确授权；仅主 checkout 执行，与其他生产 Job 共用写锁。
- **超时**：2100 秒
- **适用**：只需要刷新订单 Parquet 时
- **不适用**：要同时刷新下发线索用 data_refresh_daily
- **参数**：
  - （无）
- **输入契约**：无参数；固定范围 order_data。
- **输出契约**：summary_json 为 jobs.production 刷新回执（含 status/before/after/changed_datasets/record_path 等；order_data、data-refresh-daily、lock_attribution 为 V2 还有 outcome/dataset_results）。必须同时检查外层 Job status 与内层 status；内层可为 success/no_new_data/failed/verification_failed/timeout/busy/running。

### `data_refresh_assign_data` · Refresh assign_data + status

- **类别**：生产数据刷新
- **意图**：刷新下发线索（assign_data）单表。
- **副作用**：`production-write`
- **授权**：生产写入：须独立、明确授权；仅主 checkout 执行，与其他生产 Job 共用写锁。
- **超时**：2100 秒
- **适用**：只需要刷新下发线索时
- **不适用**：要同时刷新订单用 data_refresh_daily
- **参数**：
  - （无）
- **输入契约**：无参数；固定范围 assign_data。
- **输出契约**：summary_json 为 jobs.production 刷新回执（含 status/before/after/changed_datasets/record_path 等；order_data、data-refresh-daily、lock_attribution 为 V2 还有 outcome/dataset_results）。必须同时检查外层 Job status 与内层 status；内层可为 success/no_new_data/failed/verification_failed/timeout/busy/running。

### `data_refresh_config_attribute` · Refresh config_attribute + status

- **类别**：生产数据刷新
- **意图**：刷新选配信息（config_attribute）单表。
- **副作用**：`production-write`
- **授权**：生产写入：须独立、明确授权；仅主 checkout 执行，与其他生产 Job 共用写锁。
- **超时**：2100 秒
- **适用**：只需要刷新选配信息时
- **不适用**：要一次刷新多张 Tableau HS 表用 data_refresh_tableau_hs
- **参数**：
  - （无）
- **输入契约**：无参数；固定范围 config_attribute。
- **输出契约**：summary_json 为 jobs.production 刷新回执（含 status/before/after/changed_datasets/record_path 等；order_data、data-refresh-daily、lock_attribution 为 V2 还有 outcome/dataset_results）。必须同时检查外层 Job status 与内层 status；内层可为 success/no_new_data/failed/verification_failed/timeout/busy/running。

### `data_refresh_lock_attribution` · Refresh lock_attribution + status

- **类别**：生产数据刷新
- **意图**：刷新锁单归因（lock_attribution）单表。
- **副作用**：`production-write`
- **授权**：生产写入：须独立、明确授权；仅主 checkout 执行，与其他生产 Job 共用写锁。
- **超时**：2100 秒
- **适用**：只需要刷新锁单归因时
- **不适用**：要一次刷新多张 Tableau HS 表用 data_refresh_tableau_hs
- **参数**：
  - （无）
- **输入契约**：无参数；固定范围 lock_attribution。
- **输出契约**：summary_json 为 jobs.production 刷新回执（含 status/before/after/changed_datasets/record_path 等；order_data、data-refresh-daily、lock_attribution 为 V2 还有 outcome/dataset_results）。必须同时检查外层 Job status 与内层 status；内层可为 success/no_new_data/failed/verification_failed/timeout/busy/running。

### `update_tp_and_mix_ways_dataset` · Refresh and verify TP&MIX-ways

- **类别**：生产数据刷新
- **意图**：从 Tableau 更新并校验 TP&MIX-ways 上险六张月表及其 raw、registry、quality 与发布事务记录。
- **副作用**：`production-write`
- **授权**：生产写入：须独立、明确授权；仅主 checkout 执行，与其他生产 Job 共用写锁。
- **超时**：2100 秒
- **适用**：需要刷新乘用车上险月度数据（TP&MIX-ways 六张月表）时
- **不适用**：不要用于订单或其它生产数据表；它们由 data_refresh_* Job 负责
- **参数**：
  - （无）
- **输入契约**：无参数；固定范围 TP&MIX-ways 六张月表及关联登记/质量记录。
- **输出契约**：summary_json 为 jobs.production 刷新回执（含 status/before/after/changed_datasets/record_path 等；order_data、data-refresh-daily、lock_attribution 为 V2 还有 outcome/dataset_results）。必须同时检查外层 Job status 与内层 status；内层可为 success/no_new_data/failed/verification_failed/timeout/busy/running。

### `data_refresh_delivery_inventory` · Refresh delivery_inventory + status

- **类别**：生产数据刷新
- **意图**：刷新人交付-库存（delivery_inventory）单表。
- **副作用**：`production-write`
- **授权**：生产写入：须独立、明确授权；仅主 checkout 执行，与其他生产 Job 共用写锁。
- **超时**：2100 秒
- **适用**：只需要刷新交付-库存时
- **不适用**：要一次刷新多张 Tableau HS 表用 data_refresh_tableau_hs
- **参数**：
  - （无）
- **输入契约**：无参数；固定范围 delivery_inventory。
- **输出契约**：summary_json 为 jobs.production 刷新回执（含 status/before/after/changed_datasets/record_path 等；order_data、data-refresh-daily、lock_attribution 为 V2 还有 outcome/dataset_results）。必须同时检查外层 Job status 与内层 status；内层可为 success/no_new_data/failed/verification_failed/timeout/busy/running。

### `data_refresh_test_drive_data` · Refresh test_drive_data + status

- **类别**：生产数据刷新
- **意图**：刷新试驾数据（test_drive_data）单表。
- **副作用**：`production-write`
- **授权**：生产写入：须独立、明确授权；仅主 checkout 执行，与其他生产 Job 共用写锁。
- **超时**：2100 秒
- **适用**：只需要刷新试驾数据时
- **不适用**：常规每日链不包含试驾数据；不要用 data_refresh_daily 代替
- **参数**：
  - （无）
- **输入契约**：无参数；固定范围 test_drive_data。
- **输出契约**：summary_json 为 jobs.production 刷新回执（含 status/before/after/changed_datasets/record_path 等；order_data、data-refresh-daily、lock_attribution 为 V2 还有 outcome/dataset_results）。必须同时检查外层 Job status 与内层 status；内层可为 success/no_new_data/failed/verification_failed/timeout/busy/running。
