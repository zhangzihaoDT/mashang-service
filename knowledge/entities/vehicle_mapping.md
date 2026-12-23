# Vehicle Mapping — 车型映射规则

> 权威来源: `knowledge/rules/business_definition.json`、`data/contracts/schema.md`
> 本文是语义视图：规则变更先改 `business_definition.json`，再同步本文。

## 车系 (Series)

| 车系 | 系列分组 | 说明 |
|------|----------|------|
| LS6 | CM0 / CM1 / CM2 / CM3 | 智己 LS6 (含全新、新一代；全新一代即 CM3) |
| L6 | DM0 / DM1 / DM2 | 智己 L6 (含全新 / M2、Jimmy Choo) |
| LS8 | LS8 / LS8Neo | 智己 LS8（含 NEO 纯电版；LS8Neo 为独立代际） |
| LS9 | LS9 / LS9M1 | 智己 LS9（LS9M1 = 全新 LS9，52 Ultra / 66 Ultra 市场命名） |
| LS7 | — | 智己 LS7 |
| L7 | — | 智己 L7 |

## 系列分组匹配规则 (series_group_logic)

每条规则为 `{priority, condition}`：**priority 是纯优先级（precedence），仅用于重叠规则裁决**，
数值大的规则优先命中，同分按书写顺序，取首个命中（first-match-wins）。
跨车系、互不重叠的规则可共用同一档（纯 precedence，不是车型排名）。

```
CM3 (precedence=4): product_name LIKE '%M3%' AND product_name LIKE '%LS6%' OR product_name LIKE '%全新一代智己LS6%'
DM2 (precedence=3): product_name LIKE '%一代%' AND product_name LIKE '%L6%' OR product_name LIKE '%L6%' AND product_name LIKE '%M2%' OR product_name LIKE '%Jimmy Choo%' OR product_name LIKE '%JimmyChoo%'
CM2 (precedence=3): product_name LIKE '%新一代%' AND product_name LIKE '%LS6%' OR product_name LIKE '%上汽一亿台限定版%' AND product_name LIKE '%LS6%'
DM1 (precedence=2): product_name LIKE '%全新%' AND product_name LIKE '%L6%' AND product_name NOT LIKE '%一代%'
CM1 (precedence=2): product_name LIKE '%全新%' AND product_name LIKE '%LS6%'
DM0 (precedence=1): product_name LIKE '%L6%' AND product_name NOT LIKE '%全新%'
CM0 (precedence=1): product_name LIKE '%LS6%' AND product_name NOT LIKE '%全新%' AND product_name NOT LIKE '%新一代%'
LS8Neo (precedence=2): product_name LIKE '%LS8NEO%'
LS8 (precedence=1): product_name LIKE '%LS8%'
LS9M1 (precedence=2): product_name LIKE '%全新%' AND product_name LIKE '%LS9%'
LS9 (precedence=1): product_name LIKE '%LS9%'
LS7 (precedence=1): product_name LIKE '%LS7%'
L7  (precedence=1): product_name LIKE '%L7%'
其他 (precedence=0): ELSE
```

**注意**：
- CM3 必须高于 CM2/CM1（否则「全新一代智己LS6」会被 CM2 的「新一代」或 CM1 的「全新」宽泛规则抢先归入旧代际）；
  该 literal 同时含「一代」，但 L6 家族规则均要求含 `L6`，不会误命中 DM2。
- DM2 必须高于 DM1/DM0（否则 L6 M2 / Jimmy Choo 订单会被 DM1/DM0 宽泛规则抢先归入旧代际）。
- **DM2 的核心锚点是「一代」**：M2 代产品在订单数据里的正式命名是「全新一代智己L6 [Max/Pro Max/Ultra]」，
  不含 "M2" 字样；"L6 M2 Pro Max/Max/Ultra" 是试驾车/内部命名。故 DM2 = 一代 L6 家族 + M2 token + Jimmy Choo，
  且 DM1 必须排除「一代」以免把 M2 代基础版抢归旧代际。
- LS9M1 必须高于 LS9（否则「全新LS9 52 Ultra / 全新LS9 66 Ultra」会被 LS9 的宽泛规则抢先归入老代际）；
  LS9M1 条件（含「全新」且含「LS9」）是 LS9 宽规则的真子集，二者同属 LS9 族，LS8Neo ⊂ LS8 同理。
- 旧字符串格式（直接写 `product_name LIKE ...`）仍被执行器兼容，视为 `{priority: 0, condition: <字符串>}`。
- 规则治理：`knowledge/rules/audit_series_group_overlap.py` 可审计重叠；
  重叠应只发生在族内（LS6/L6 家族），跨车系重叠应视为规则 bug。

## 车系-系列分组关系 (model_series_mapping)

```
LS6 → [CM0, CM1, CM2, CM3]
L6  → [DM0, DM1, DM2]
LS8 → [LS8, LS8Neo]
LS9 → [LS9, LS9M1]
```

## 业务术语别名 (generation_terminology_mapping)

业务口语 / 内部代称 → 代际（`series_group_logic` 键）。**单向映射**：键必须是已登记的代际，术语只作解析与展示别名，不进入 `series_group_logic` 的 `product_name` 匹配。

| 代际 | 业务术语 | 说明 |
|------|----------|------|
| LS8 | LS8 M0 | LS8 主车型（增程，不含 T1 纯电衍生车型） |
| LS8Neo | LS8 T1 | LS8 纯电技术路线衍生车型（LS8 NEO） |
| LS9M1 | 大F M1 | 大F 系（LS9 车系）M1 代 = 全新 LS9（52 Ultra / 66 Ultra） |
| LS9 | 大F M0 | 大F 系 M0 代 = 智己 LS9（不含全新 LS9） |

**注意**：
- LS8 车系：`LS8 M0` → `LS8`（增程）；`LS8 T1` → `LS8Neo`（纯电衍生车型）。LS9 车系为 `大F M1` / `大F M0`；匹配前术语去全部空白字符，`LS8T1` 与 `LS8 T1` 等价。
- LS6 的 `LS6 M2`（纯电）与 `LS6 T1`（增程）都属于生命周期分组 `CM2`，因此只用 `CM2` 会混合两种动力。按产品路线查询时必须同时应用 `generation=CM2` 与对应 `power_type`。
- M/T 是车系内的生命周期 / 技术路线称谓，不具备跨车系通用的动力含义：LS8 T1 是纯电，而 LS6 T1 是增程。具体映射见 `business_definition.json → product_route_terminology_mapping`。
- 旧「小F M0 / 小F M1」口径已废止，统一使用 `LS8 T1` / `LS8 M0`。
- 小F / 大F 各指向一个车系（小F = LS8 车系，大F = LS9 车系）；「小F」「大F」单独出现（不带具体代际术语）时对应车系总称 = `model_series_mapping` 的 LS8 / LS9 族，不得默认落到任一具体代际。
- 代际解析后，筛选走 `series_group_logic`，时间窗走 `time_periods`；产品路线别名必须保留映射中的动力过滤。原始订单动力仍按登记的版本 / 产品属性规则判断，不由 M/T 字母推断。
- 消费者不得自建术语映射；新增术语先在 `business_definition.json` 登记，再同步本表。

## 能源类型 (product_type_logic)

非 LS8 车系按「车系 + 明确规格」判定：先用 `series_group_logic` 经 `model_series_mapping`
回推车系，再在本车系的规格 token 中匹配（数字按完整数字段匹配，不做 `%52%` 子串匹配；
后面紧跟中文词的，如「66周年」，不算规格；文字 token 去空白后按词面匹配）。

| 车系 | 增程 (REEV) 明确规格 | 纯电 (BEV) 明确规格 |
|------|----------------------|--------------------|
| LS6 | 52、66、增程 | 76、83、92、100、103、纯电 |
| L6 | — | 75、76、93、100、纯电 |
| LS9 / LS9M1 | 52、66、Hyper、增程 | — |

**注意**：
- 同时命中增程/纯电保留未知。无命中仅查 product_power_fallback，已交付库存商品另见下方 P1.2；**不再使用「不含 52/66 即纯电」兜底**。
- P1.2 仅接受已交付、订单号有效且车系和代际一致的 delivered_inventory_power 完整商品名。全新智己L6 库存导入按 DM1 纯电。LS8/LS9 指定库存商品须按订单号关联同一分析快照选配，动力电池 OP-Battery 的 52/66 编码和显示值一致且无冲突才补增程。缺选配不推断，CM2 库存和 LS8 103 RWD 5座仍未知。只补动力，不补版本或电量。调用方可用 read_inventory_config 读取选配并传给 resolve_product_attributes 的 config 参数。
- LS9 Hyper（含全新 LS9 Hyper）明确登记为增程。
- P1.1 仅限 approved_products 中的代际和完整商品名，输入有 series 时还须车系一致。L6、L7、LS7 为纯电，LS9（含 LS9M1）为增程。CM0、CM1、CM3、LS8Neo 为纯电。CM2 仅新一代智己LS6 的 Pro、Max、Max+、Pro Max、Ultra 五个完整版本为纯电。新商品需另行审核。VIN 不参与判定。
- **LS8 / LS8Neo 的动力类型优先读取 `product_version_series`**，不走本表；93/103 是纯电电量段，不要再用「含 52/66 即增程」的旧规则。
- 数据集中无 `product_type` 字段；新代码优先调用 `resolve_product_attributes`，本表只作旧脚本兼容兜底。

## 驱动形式 (drive_type_logic)

| 驱动形式 | 匹配规则（当前覆盖 LS6 家族 CM0–CM3） |
|----------|----------------------------------------|
| 四驱 | `product_name` 含 `Ultra`（CM2/CM3）、`超强性能`（CM0/CM1 老款）或 `AWD` |
| 后驱 | LS6 且不含上述四驱标记（Max / Max+ / Pro Max / Pro / 限定版及全部增程） |

**注意**：
- 非 LS6 车系暂不分类（保持未命中）。
- 智己命名中 `Max+` / `Pro Max` **不**表示四驱；CM2/CM3 仅 `Ultra` 为双电机四驱，官方称其余为「超级后驱」。
- CM0/CM1 老款的四驱版型为「超强性能」（如 `LS6 Max 超强性能版`、`全新LS6 超强性能灵蜥智享版`），工程命名含 `AWD`（如 `LS6 M1 100AWD Max`）。
- 应用到 DataFrame：`operators.orders.drive_type.apply_drive_type_logic`。

来源：智己官网配置表 `immotors.com/website/vehicle_config/ls6m2`；太平洋汽车 / 易车「智己LS6 2026款」参数库。

## 座位数 (seat_count_logic)

| 座位数 | 匹配规则 |
|--------|----------|
| 五座 | product_name LIKE '%五座%' OR product_name LIKE '%5座%' |
| 六座 | product_name LIKE '%六座%' OR product_name LIKE '%6座%' |

## 产品版本 (product_version_logic)

Canonical 定义位于 `knowledge/rules/business_definition.json` 的
`product_version_logic.{series}`，每个版本为 `{priority, condition}`。
匹配前去除全部空白；按 priority 降序、同分按定义顺序首次命中。
LS8 当前定义 52 Max+、52 Lite、66 Ultra、93 RWD；LS8Neo 定义 NEO93 Max+、NEO103 Max+；
LS9 定义 Ultra 电池版本、线控版及 Hyper 版本；LS9M1 定义 52 Ultra、66 Ultra（全新 LS9 市场命名）。新增版本应维护共享定义，不在日报中添加匹配规则。
未知版本返回“未分类”，未知座位返回“未标座位”，保证统计闭合。

Workspace 脚本统一调用：

```python
from knowledge.rules.launch_dates import classify_product_names

# 输入已按车系筛选、含 product_name 的 DataFrame；结果保留输入索引。
classified = classify_product_names(orders, "LS8")
# 返回列：product_version、seat_count；可选传入已加载的 business_definition。
```

每日报表 LS8 按“版本 → 座位”展示，LS9 按版本横向展示、不显示座位。
本次仅日报切换到该入口，其他历史报告的独立分类尚未迁移。

### 版本动力字典 (product_version_series)

`business_definition.json → product_version_series` 是 **LS8 / LS8Neo** 动力类型的
单一事实来源：`product_name → series_group_logic（代际）→ product_version（版本）→ power_type（动力）`。
非 LS8 车系见上节 `product_type_logic` 的「车系 + 明确规格」规则。

| 车系 | 版本 | 动力 | battery_kwh |
|------|------|------|-------------|
| LS8 | 52 Max+ | 增程 | 未证实 |
| LS8 | 52 Lite | 增程 | 未证实 |
| LS8 | 66 Ultra | 增程 | 未证实 |
| LS8 | 93 RWD | 纯电 | 未证实 |
| LS8Neo | NEO93 Max+ | 纯电 | 未证实 |
| LS8Neo | NEO103 Max+ | 纯电 | 未证实 |

- **LS8 / LS8Neo** 的动力类型优先读取本表；新增版本先补字典，不要改 `product_type_logic`。
- JSON 中 `product_version_series.series` 把 NEO93/NEO103 挂在 `LS8` 键下（同一车系字典）；
  而 `product_version_logic` 用独立的 `LS8Neo` 代际组匹配 `NEO93 Max+` / `NEO103 Max+`。上表按代际分开展示以便对照。
- `battery_kwh` 为 `null` 表示未证实，不得用版本编号（52/66/93/103）回填。
- 除已批准的智己LS8 NEO 裸名和 P1.2 已核实库存仅补动力外，版本未登记时必须返回「未知」并告警，不得默认纯电。

#### LS8 口径补充

- **裸名 `智己LS8` 订单**：2026-10-29 审计时点，`product_name` 去空格等于 `智己LS8` 的订单全部未锁单，属预售占位定金单，不能回填具体版本；做版本/动力占比时需显式排除并标注，不得默认归入任一版本。
- **LS8 66 Ultra 占比**：分子按 `product_version == '66 Ultra'`，不能用 `product_name` 包含 "66" 判断（例如「66周年纪念版」会误计）；分母为 LS8 代际组（`series_group_logic == 'LS8'`），不含 `LS8Neo`；窗口起点为 `time_periods.LS8.end`（上市日），不是预售 `start`。
- **动力未知**：除已批准的 NEO 裸名和 P1.2 已核实库存外，版本字典未登记的 LS8/LS8Neo 版本返回「未知」并告警，不得默认归为纯电或增程。

### 产品路线术语 (product_route_terminology_mapping)

该映射用于将业务别名解析为完整选择器，不用于从原始 `product_name` 推断动力。

| 别名 | 车系 | 生命周期分组 | 动力 |
|------|------|--------------|------|
| LS6 M2 | LS6 | CM2 | 纯电 |
| LS6 T1 | LS6 | CM2 | 增程 |
| LS8 M0 | LS8 | LS8 | 增程 |
| LS8 T1 | LS8 | LS8Neo | 纯电 |

LS6 M2/T1 共用 CM2 上市生命周期，但查询某一路线必须附加动力过滤；LS8 M0/T1 对应不同上市分组，分别沿用各自 `time_periods`。不得仅凭 M/T 后缀跨车系推断动力。

## 电池容量 (battery_capacity_logic)

| 容量 | 匹配规则 |
|------|----------|
| 52kwh | product_name LIKE '%52%' |
| 66kwh | product_name LIKE '%66%' OR product_name LIKE '%Hyper%' |
| 76kwh | product_name LIKE '%LS6%' AND product_name NOT LIKE '%52%' AND product_name NOT LIKE '%66%' AND product_name NOT LIKE '%103%' AND product_name NOT LIKE '%Ultra%' AND product_name NOT LIKE '%Pro Max%' |
| 103kwh | product_name LIKE '%LS6%' AND product_name LIKE '%Ultra%' OR product_name LIKE '%LS6%' AND product_name LIKE '%Pro Max%' OR product_name LIKE '%LS6%' AND product_name LIKE '%103%' |

## 车型上市时间窗口 (time_periods)

| 系列分组 | 预售开始 | 上市日 | 预计成熟 |
|----------|----------|--------|----------|
| L7 | — | 2022-04-17 | — |
| LS7 | — | 2023-02-10 | — |
| CM0 | 2023-08-25 | 2023-10-12 | 2023-11-12 |
| DM0 | 2024-04-08 | 2024-05-13 | 2024-06-15 |
| CM1 | 2024-08-30 | 2024-09-26 | 2024-10-08 |
| CM2 | 2025-08-15 | 2025-09-10 | 2025-10-16 |
| DM1 | 2025-04-18 | 2025-05-13 | 2025-06-15 |
| LS9 | 2025-11-04 | 2025-11-12 | 2025-12-04 |
| LS8 | 2026-03-26 | 2026-04-16 | 2026-05-31 |
| LS9Hyper | — | 2026-07-16 | 2026-08-31 |
| DM2 | 2026-08-18 | 2026-08-28 | 2026-10-08 |
| CM3 | 2026-09-10 | 2026-09-23 | 2026-10-23 |
| LS8Neo | 2026-10-29 | 2026-11-05 | 2026-12-13 |
| LS9M1 | 2026-12-10 | 2026-12-17 | 2026-12-31 |

> L7/LS7 为历史存量车型，无预售期；LS8Neo 已确认上市日为 2026-11-05，预售窗口按 `[2026-10-29, 2026-11-05)` 收口。其他仅登记 start、尚未确认 `end`（上市日）的代际，按 open-ended 预售窗口（`start + monitor.presale_open_ended_window_days`，默认 3 天）处理。详见 `time_window_rules.md`。
>
> LS9Hyper 是 LS9 的 Hyper 版本上市事件（只有 `end`/`finish`，无独立预售期）；`series` 值含 `LS9Hyper` 的记录默认归入 LS9 统计，只有需要单独看 Hyper 版本上市节奏时才独立使用。详见 `metric_definitions.md`。
>
> LS9M1（全新 LS9）是 LS9 车系的 M1 代际分组（业务术语「大F M1」）：市场命名为 `全新LS9 52 Ultra` / `全新LS9 66 Ultra`，预售 2026-12-10、上市 2026-12-17，`finish` 暂定 2026-12-31（权益结束日待业务复核）。按代际口径统计时 LS9 不再包含全新 LS9；按车系口径（`model_series_mapping` 的 LS9 族）统计时两者合并。

> **上市事件业务备注**（`business_definition.json` → `business_knowledge.launch_events`）：
> - **CM0（2023-10-12）**：上市当日发生 **APP 故障**，锁单被压制（D0 仅 11 单），需求顺延至次日（D1=2288 单）。
>   故 CM0 首日不是正常爆发力样本，上市节奏对比时应剔除或按 2023-10-13 等效锚定。

## 竞争车型 (6座主销车型)

来源: business_definition.json business_knowledge.main_selling_models_seats_6，更新于 2026年3月。

包含: 极氪9X、岚图泰山、理想L9、领克900、腾势N8L、蔚来ES8、问界M8/M9、银河M9、智己LS9、小鹏X9、零跑D19、ID.ERA 9X、大唐EV、乐道L90 等。
