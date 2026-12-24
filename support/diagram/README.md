# Mashang Diagram V2.0

## 静态研究报告

从仓库根调用。标准输入是 JSON Chart Spec，默认单图 SVG，矩阵用语义化 HTML 表格，正式报告为单文件 HTML。只在要求分享时加 `--png`，使用原有固定 Chromium 和 2× 导出。不会自动生成交互脚本或 PDF。

```bash
.venv/bin/python -m support.diagram.registry \
  --input support/diagram/examples/indexed_funnel.json --output workspace/outputs/charts/funnel.svg

.venv/bin/python -m support.reports.launch_comparison \
  --baseline baseline.json --baseline-name LS9M0 --current current.json \
  --output workspace/outputs/reports/comparison.html
```

报告输入为两个同定义、同快照、同观察日数的 `launch_review` Result Contract 或 Job 包装。每期至少两天，先验证状态、时间窗、缺口与合计，再调用组件。只读契约，报告不查表。完整报告要求关键图表数据齐全，有可用值的 PARTIAL 随文展示原因。FAIL、无效数据、缺少日序列或窗口不一致时返回非零错误。历史输出缺少新字段时按原参数重新执行只读 Job，禁止拼接旧表。

正式报告默认沿用 Raccoon 主题；追加 `--p2` 可把 V2.0-P2 橙灰视觉体系（P2_COLORS、P2_TYPE、P2_FONT、P2_LAYOUT）应用到全部 15 张图及双列排名、矩阵表组件。P2 只切换图表皮肤，报告壳的章节蓝与 Raccoon 品牌头保持不变。构建回执 `theme` 字段标明 `default` 或 `p2`。

- 默认 `distribution` 内联 CSS、图表和品牌图片，同时保留同名 `.charts.json` 重绘数据。分发只需 HTML。开发用 `--build development` 引用公共资源。通用 `support.reports.render_html_report` 同样支持两个模式。
- 默认检查 upstream self_check（分发模式）、Chromium 离线请求、资源、图数、标题、字号、边界、文字碰撞及页面溢出。验收看 stdout JSON 的 `status`、`business_status`、`warnings`、`layout`。异常时复核画面。开发可传 `--no-check`，回执明确显示 unchecked，不能作为验收通过。浏览器检查失败时只将输出视为待修草稿。
- 窄屏用容器查询切换同一 SVG 内按 332px 重新排版的图层。矩阵和明细表可以横滚。无脚本，不使用远程字体。时间序列按同一组相对日对齐，锁单 D1 为上市自然日，全网走势另含上市前 8 天。

## Chart Spec

调用 `from support.diagram.registry import render_chart`，传 `render_chart(**spec)`。必填 title、source_note、chart_type、categories、series、metric。每个系列包含 key、role 和按 categories 对齐的 values。类别和系列键唯一。单图默认 standalone，可附 subtitle。报告用 embedded（图题与注释交给外层），搭配 report_style.css 时可传 responsive=True。独立输出保留 title、desc、来源和口径。数据来自已验证的业务结果，不能在模板手绘图形。原有 Result Contract CLI 仍执行自己的严格缺失检查。

| 业务问题 | chart_type | 约束 |
|---|---|---|
| 多序列走势 | compare_line | 有序类别，至少两条完整序列，沿用 Comparison Line |
| 单项对比 | kpi_comparison | 一个类别，百分比差使用 pp |
| 两点比较 | dumbbell | 同量纲双序列 |
| 主条形 + 参照标记 | bullet | current 为主条形并按其值降序排序，baseline 只画竖线参照；current 不得留空，baseline 允许 null |
| 同类结构、排名 | grouped_bar / grouped_ranked_bar | 按传入顺序，先按维度和主对象排名对齐，保留缺项 |
| 正负差异 | diverging_bar | 单列带符号原始差值，统一零轴 |
| 阶段规模 | indexed_comparison_funnel | 输入两期原始数量，index 基准 100%，逐行计算，零基期或缺失显示 — |
| 分箱对比 | comparison_histogram | 各系列为构成占比，bins 为递增下界，共享左闭右开区间，末箱无上界 |
| 分面频率分布 | faceted_frequency_distribution | 两期各占一个面板，共用分箱和纵轴刻度；每期占比合计 100%；medians 与 series 对齐 |
| 百分比堆叠 | stacked_100 | 每个类别内各系列相加约 100% |
| 交叉分析 | matrix_table | 每列另传 metric，顶层 metric.name 为行标题 |

- theme 固定 raccoon。series 角色 current / baseline / reference / highlight。变化默认 direction，performance 须传 better=higher 或 lower，series 以对象着色。状态由 STATUS 独立管理。
- layout 可选 compact、standard、wide、tall、social、slide。条形按行数排高，social 与 slide 超高报错。shared_scale、shared_categories、shared_bins、zero_baseline 固定为 true，系列不得覆写。对比面板合并为同一画布，单一坐标变换。
- metric.unit 必填，precision 默认 1，计数传 0。metric_type 为 absolute、percentage_point（pp）、index（必填 base）、composition、independent_rate 或 conversion_rate。后三者传 unit=% 和 denominator 口径文本，值 12.3 表示 12.3%。composition 每系列容差 0.1 个百分点，堆叠按行。独立比率不求和。conversion_rate 每系列另传 numerator、denominator 数组，零分母只允许 null。null 显示 —，真实零保留；完整构成、折线须先解决缺失。使用原始精度计算，最后按十进制四舍五入展示。

`faceted_frequency_distribution` 的 `series` 必须是一条 `baseline` 加一条 `current`。`values` 为各分箱占比，`bins` 为递增下界（左闭右开，末箱无上界）。可选 `medians` 数组按 `series` 顺序给数值中位数或 null；给定值须在首界以上，按所属箱内的相对位置绘制虚线及“中位数”标签。`median_unit` 控制标签单位，`sample_sizes` 显示各面板有效样本 n，`x_label` 控制横轴说明。宽屏时两个面板并排，窄屏时上下堆叠。

`bullet`（子弹图）同样要求一条 `baseline` 和一条 `current`：`current` 是主条形，类别按当前值降序；`baseline` 只画竖线参照，不画第二条柱，缺失可为 null、不补零。`current` 不能有 null，数值标签只标主条形。适合“本期为主、基期为参照”的排名对比。

## 可选交互与视觉回归

waterfall 以单列首值为期初，其余为带符号变化，自动计算期末。heatmap 按全图最大值统一着色，空值留白。以下命令生成包含全部 V2 组件的演示页。仅使用演示数据。

```bash
.venv/bin/python -m support.diagram.gallery --output workspace/outputs/reports/gallery.html \
  --baseline support/diagram/examples/gallery_baseline.json
```

验收沿用固定 Chromium，按 1440、390 两种窗口宽度在内存截图，按组件比较散列值。基线在 macOS 本机生成。字体或平台不同可能导致差异，changed 列表须人工复核。去掉 --baseline 可生成候选回执，审阅后再更新基线。不会落盘 PNG。

仅用户要求交互时，单图命令加 `--echarts-js /path/to/echarts/dist/echarts.min.js` 并将输出改为 .html。只支持 compare_line、grouped_bar、grouped_ranked_bar、stacked_100 的 standalone 模式。使用开发环境单独提供的 npm echarts@6.0.0 原版文件，先按 SHA-256 验证再内嵌，支持缩放、图例筛选和悬停读数。库文件属于外部运行依赖，不进仓库，不自动安装。该模式含 JavaScript，不适用静态无脚本验收，禁止与 --png 混用。

## 兼容入口


## 能力定位

**领域无关的图表数据契约 + 确定性渲染原语。**

以下五个原有入口继续兼容。

> **① Milestone Temporal Dumbbell（里程碑时间哑铃图）**
> 比较两个主体在多个对应里程碑上的时间位置及时间差。
>
> **② Comparison Line（对比折线图）**
> 多个主体在同一组有序类别上的同指标对比，用「颜色 + 线形」双编码区分主体。
>
> **③ Ranked Bar（数据条形图）**
> 对已验证 Result Contract 的类别数值排名/构成做横向条形图，可选一维堆叠。
>
> **④ Trend Line（单序列时间趋势图）**
> 一个指标在真实日期/月份时间轴上的观测趋势；缺期断开，不补零、不插值。
>
> **⑤ Diverging Bar（正负变化条形图）**
> 多个类别的正值、负值、零值围绕统一零基准线展开，支持同比、环比、绝对增量与贡献。

- `Dumbbell Chart` — 结构类型：两点 + 连线 + 差值
- `Temporal` — 横轴是真实时间
- `Milestone` — 两个点不是连续测量值，而是关键事件/发布时间节点

不负责任何业务结论、事件事实核验或数据采集——那属于业务层或独立研究仓库。

## namespace 与入口

- Python:
  - `from support.diagram.dumbbell import build_chart, load_chart, render`
  - `from support.diagram.renderers.html import render_html, render_svg`
  - `from support.diagram.compare_line import build_chart, load_chart, render`
  - `from support.diagram.renderers.line import render_line_html, render_line_svg`
  - `from support.diagram.ranked_bar import build_chart, load_chart, render`
  - `from support.diagram.trend_line import build_chart, load_chart, render`
  - `from support.diagram.diverging_bar import build_chart, load_chart, render`
  - `from support.diagram.contract_chart import build_chart_from_contract`
- CLI:
  - `python -m support.diagram.dumbbell --input rows.json --format html`
  - `python -m support.diagram.dumbbell --input rows.json --format json`
  - `python -m support.diagram.compare_line --input rows.json --format html|svg|json`
  - `python -m support.diagram.ranked_bar --input chart.json --format html|svg|json`
  - `python -m support.diagram.trend_line --input chart.json --format html|svg|json`
  - `python -m support.diagram.diverging_bar --input chart.json --format html|svg|json`
  - `python -m support.diagram.contract_chart --chart-type ranked_bar|trend_line|diverging_bar --contract result.json --format html`
  - `python -m support.diagram.raster --html chart.html --png chart.png`
- 消费方统一从仓库根 import `support.diagram.*`。

## 类型一：Milestone Temporal Dumbbell（里程碑时间哑铃图）

### 数据契约（一行一个 milestone）

```text
milestone
entity_a
date_a
event_a
entity_b
date_b
event_b
delta_days   # 派生字段，date_b - date_a，不接受调用方输入
```

`delta_days` 永远由日期计算，保证图面与 JSON 契约一致。

输入 JSON 示例：

```json
{
  "title": "BEV / 端到端智驾方案落地时间差",
  "entity_a": "Tesla",
  "entity_b": "Huawei",
  "source_note": "示例数据",
  "rows": [
    {
      "milestone": "BEV 感知",
      "date_a": "2021-08-19",
      "event_a": "AI Day BEV",
      "date_b": "2022-05-07",
      "event_b": "ADS 1.0"
    }
  ]
}
```

示例文件：`examples/milestone_dumbbell_tesla_huawei.json`。

### 校验规则

- 至少一个 milestone 行
- milestone 非空且不可重复
- 日期支持 `YYYY-MM-DD` / `YYYY/MM/DD` / `YYYY.MM.DD`
- 两个主体名可从图表级或行级解析；行级多值冲突时报错
- 时间差方向固定为 `date_b - date_a`（负数表示 B 早于 A）

### 渲染设计

- 输出自包含 HTML（内联 SVG + 内联 CSS），唯一的远程资源是 Google Fonts 字体表。
- 无 JavaScript、无外部图片、无阴影，4px 网格。
- 横轴按真实日期比例映射，不为排版伪造等距。
- 视觉 token 是 `DumbbellTheme`（白底 / 深蓝墨 / raccoon 金焦点），可按需覆盖，不绑定业务语义。
- SVG 满足可访问性契约：`role="img"` + 前置 `<title>` + 前缀化 `id`。

## 类型二：Comparison Line（对比折线图）

多个主体在同一组**有序类别**（N0–N3、周次、月份、环节）上的数值对比。
重点不是单条序列的趋势，而是「谁在前、差距在哪一天/哪一步拉开」。

### 数据契约

```json
{
  "title": "LS8 NEO vs CM3 / LS8 / LS9 — 预售前 4 日累计小订",
  "categories": ["N0 末", "N1 末", "N2 末", "N3 末"],
  "series": [
    {"name": "LS8 NEO", "role": "own", "values": [3662, 4102, 4567, 4984]},
    {"name": "CM3", "values": [4687, 5014, 5485, 5959]},
    {"name": "LS8", "values": [6271, 7441, 8265, 9046]}
  ],
  "x_label": "第 N 日末",
  "y_label": "累计小订（单）",
  "source_note": "数据来源与口径",
  "markers": true
}
```

- `role="own"` 标记本品，只影响视觉强调（solid + 加粗 + 最上层），不携带业务语义；至多一个。
- `color` / `dash` 可逐条覆盖默认调色板（如客户已有品牌色）。
- 其余可选字段：`y_min` / `y_max` / `y_step`、`decimals`、`value_suffix`、`markers`（不填时 ≤ 8 个点自动显示标记点）。

校验规则：至少 2 个类别且不重复；至少 2 条序列、名称唯一；每条 `values` 长度必须等于类别数且为有限数值；`role` 只能是 `own` / `peer`。

### 视觉规则（沉淀经验）

1. **一个主体 = 一种颜色 + 一种线形**，颜色与线形双编码；四条以上同图时，仅靠颜色无法区分。
2. 本品固定 solid + 3.0px + 深蓝，且最后绘制压在最上层；对标主体按 clay/dash → sage/dashdot → mauve/longdash → steel/dash 轮换。
3. 图例画**线段样例**（带 dash），不画色块——读者先认线形，再认颜色。
4. 每条线在末端直接标数值，按最小 24px 间距避让，省掉图例与曲线之间的往返。
5. 点数 ≤ 8 显示标记点；更多点只保留线与末端点，避免点阵噪声。
6. 纵轴默认含 0（累计/存量类指标不截断）；确实需要放大差异时显式传 `y_min`，并在 `subtitle` 注明。

### CLI

```bash
python -m support.diagram.compare_line --input support/diagram/examples/comparison_line_ls8neo.json --format html
python -m support.diagram.compare_line --input rows.json --format svg
python -m support.diagram.compare_line --input rows.json --format json   # Result Contract
```

示例文件：`examples/comparison_line_ls8neo.json`（LS8 NEO 预售前 4 日累计小订实测数据）。

## 类型三：Ranked Bar（Result Contract 数据条形图）

### 数据契约

```json
{
  "title": "品牌销量构成",
  "subtitle": "按车型合计降序；按动力类型堆叠",
  "source_note": "来源与口径",
  "category_label": "车型",
  "value_label": "销量（辆）",
  "categories": ["A", "B"],
  "series": [
    {"name": "纯电动", "values": [10, 7]},
    {"name": "增程型电动", "values": [0, 2]}
  ],
  "highlight_category": "A"
}
```

- `categories` 至少 1 个、唯一且非空；`series` 至少 1 条、名称唯一、长度匹配；每个值必须是有限非负数值。`null` **不是 0**，会被拒绝。
- 可选一维堆叠；类别合计由 `series` 派生，不能由调用方另填一个冲突的合计。最多 6 个系列，超限应拆图，不能合并未知类别。
- 输入可以只有裸 chart payload；从业务结果消费时使用 `support.diagram.contract_chart`，不能忘记它的来源/契约校验。
- `--highlight first` 只给排名第一的类别一个 focal；`--highlight none` 关闭。这是视觉提示，不改变合计。

### 统一 Result Contract Adapter（最短消费路径）

```bash
python -m support.diagram.contract_chart \
  --chart-type ranked_bar \
  --contract <ResultContract.json> --category-field model --value-field sales \
  --series-field fuel_type --missing-series error --title "<标题>" --format html \
  --output workspace/outputs/charts/<name>.html
```

- 同一入口用 `--chart-type ranked_bar|trend_line|diverging_bar` 显式选择类型。`ranked_bar` 是保留旧调用的兼容默认值；Trend Line 用 `--time-field` + `--granularity date|month`，Diverging Bar 用 `--category-field` + 必填 `--value-kind percentage|percentage_point|absolute`。Adapter 不读取 Parquet/CSV。
- 接受 `jobs.cli` 的 `summary_json` 包装或业务 Result Contract 本体；外包 `status` 与内层 `status=success` 都必须成立，`scope/result` 必须齐全。
- 只读取该 contract 的 `result.tables` 与 `scope`；不会打开 Parquet/CSV/生产路径。相同输入的产生值由契约决定；缺少字段、非数值、负值或错误状态都返回 typed error（非零退出 + JSON errors），不猜字段或默默修复。
- 默认排序：类别合计降序；**没有默认 Top N**。只有显式 `--top-n N` 才将尾部合并为“其他 N 款/项”，并在来源脚注记录；用户要求完整明细时必须全量显示。
- **缺失 `category × series` 单元格始终拒绝出图**（默认且唯一支持的 policy：`missing_series='error'` / CLI `--missing-series error`，错误码 `MISSING_SERIES_VALUE`）。旧 `--missing-series zero-with-note` 已废弃，会返回 `MISSING_SERIES_POLICY_REMOVED` 而非补零。`null`、未知数值、缺失记录不得被图表层静默转换；**只有 Result Contract 明确返回的真实 0** 才作为 0 渲染，并计入 `explicit_zero_cells`。若业务确实存在完整矩阵，应由 Operator 在可证明零值语义时生成明确的零值记录，不得为了通过图表校验无条件补零。源表未返回的未知动力标签仍保留为独立系列，绝不并入其他。
- `--output` 指向最终交付文件；CLI 标准输出是 `status/scope/result/artifacts` JSON，不要求 Agent 写 Python 脚本。
- 需要 PNG 时，在同一条 Adapter CLI 命令加 `--png <name>.png`（默认 2x）。这会先写 HTML、通过 upstream self_check，再用固定 runtime 的 Chromium 截图并校验；HTML 生成成功但 PNG 失败时不会返回 `status=success`。
- Adapter 的失败均为非零退出 + JSON `errors`：`MISSING_SERIES_VALUE`（缺失组合）、`MISSING_SERIES_POLICY_REMOVED`（旧补零参数）、`INVALID_TIME`、`DUPLICATE_TIME`、`DUPLICATE_CATEGORY`、`MISSING_VALUE`、`INVALID_VALUE`、`INVALID_PARAMETER`、`CONTRACT_FIELDS_MISSING`、`CONTRACT_NOT_SUCCESS`、`INVALID_CONTRACT`；`--png` 透传 `RENDER_*` typed codes。

### 类型四：Trend Line（单序列时间趋势图）

适用于**一个指标**在真实日期/月份上的趋势，例如月度销量、渗透率、价格、订单。与 Comparison Line 的区别是：Trend Line 的 x 轴是真实时间，不是等距类别；单条序列的趋势不要塞进 Comparison Line。

```json
{
  "title": "月度销量趋势",
  "granularity": "month",
  "points": [
    {"period": "2025-01", "value": 10},
    {"period": "2025-02", "value": 12},
    {"period": "2025-04", "value": 20}
  ],
  "x_label": "月份",
  "y_label": "销量（辆）",
  "source_note": "来源与口径"
}
```

- `granularity` **必填**：`month` 或 `date`。`month` 接受 `YYYY-MM` 及运营契约返回的月初日期 `YYYY-MM-01`（非月初日期拒绝）；`date` 接受现有日期格式并规范为 `YYYY-MM-DD`。`date` 的期望间隔是自然日。
- 至少 2 个时间点；时间必须严格升序、不可重复且格式合法；每个 value 必须是有限数值，`null` / 布尔 / 非数值拒绝（`TrendLineValidationError`）。
- **不补零、不插值**。按声明粒度推导缺口（`missing_gaps` / `missing_periods`），例如月份缺两个月就报告 `count=2`；渲染时每个缺期段用色带标识，**在缺口处断线**，不画跨缺口的连续折线，不伪造缺失月份。没有缺期的普通趋势是一段连续线。
- x 坐标按真实日历时间比例映射，**不按观测点序号等距伪造**；月份用月份序号、日期用日历 ordinal。默认 y 轴含 0，和 Comparison Line 的视觉、`nice_step` 与 `DumbbellTheme` 一致；可选 `y_min/y_max/y_step/decimals/value_suffix/markers`。
- HTML 含完整观测表与缺期说明，SVG/PNG/JSON 同样保留来源和缺期脚注；输出 `scope` 含 `granularity`、`point_count`、`start`、`end`、`gap_spans`、`missing_period_count`、`missing_periods`。

```bash
python -m support.diagram.trend_line \
  --input support/diagram/examples/trend_line_xpeng_monthly_sales.json --format html

python -m support.diagram.contract_chart --chart-type trend_line \
  --contract <contract.json> --time-field date_month --granularity month \
  --value-field sales --missing-series error --format html --png <chart.png>
```

示例：`examples/trend_line_xpeng_monthly_sales.json`（真实月度销量，23 个连续月）；`examples/trend_line_date_gap_example.json`（非等距日期与缺期色带）。

### 类型五：Diverging Bar（正负变化条形图）

适用于 positive / negative / explicit zero 的类别变化：同比、环比（单位必须显式选择）、百分点差、绝对增量、贡献分析。所有柱共享同一条零基准线，正值向右、负值向左。

```json
{
  "title": "品牌同比变化",
  "value_kind": "percentage",
  "categories": ["A", "B", "C"],
  "values": [12.4, 0, -4.2],
  "value_label": "销量同比变化",
  "sort_order": "descending"
}
```

- `value_kind` **必填**：`percentage`（%、比例差）、`percentage_point`（百分点差）、`absolute`（绝对数值）。Adapter/渲染器不会把百分比、百分点、绝对数值互相转换，也不从字段名推断；展示单位由 `value_kind` 与可选 `value_suffix` 明确（`--value-kind` CLI 必传）。不能用一个 `value_kind` 冒充另一个口径。
- categories 唯一非空；values 长度匹配且为有限数值，**允许正、负和 0**。零值也是真实观测：保留该类别并明确标出 `0` / `0%`，不是缺失。
- `sort_order`: `descending`（默认，按带符号值从大到小，稳定 tie 保留输入次序）、`ascending` 或 `input`（保留传入顺序）；排序在校验后确定。支持数值标签、来源与口径脚注。
- 正/负颜色取项目既有视觉语义：`DumbbellTheme.positive` `#2A9D8F` / `DumbbellTheme.negative` `#D95F59`（见 `docs/共享规范/report_visual_system.md`），不新增平行配色。
- HTML 含完整值表；SVG/PNG/JSON 共享同一 contract。输出 `scope` 含 `value_kind`、`value_suffix`、`sort_order`、正/负/零计数、value_range。

```bash
python -m support.diagram.diverging_bar \
  --input support/diagram/examples/diverging_bar_yoy_example.json --format html

python -m support.diagram.contract_chart --chart-type diverging_bar \
  --contract support/diagram/examples/diverging_bar_yoy_contract.json \
  --category-field brand --value-field yoy_pct --value-kind percentage \
  --missing-series error --format html --png <chart.png>
```

### 主题口径（不是新增第三套视觉体系）

项目自有的 `support.diagram`（Dumbbell / Comparison Line / Ranked Bar / Trend Line / Diverging Bar）沿用 `DumbbellTheme` 与既有 Raccoon palette：白底、`#174A7C` 深蓝、`#D79A36` 金色、本地 `Noto Sans CJK SC`，无外部字体。upstream `diagram-design` 在 `mashang-research` profile 下保留它自己的 shipped palette（`#f5f5f5` 纸面、`#2d3142` 墨色、`#eb6c36` 强调色）。路由按图表归属选系统：项目自有数值图走 `support.diagram`，其余设计型图走 upstream；Ranked Bar 复用 Comparison Line 已有的 series 色；Diverging Bar 复用报告视觉体系的 `positive` `#2A9D8F` / `negative` `#D95F59`（已作为 `DumbbellTheme` token 暴露），不新造配色，不在路由层写死颜色。不得在临时脚本里混用两套 token。

## 固定 Raster Runtime 与失败语义

- 依赖在 `pyproject.toml` / `uv.lock` 中锁定：`playwright==1.60.0`；浏览器版本在 `support/diagram/render_runtime.json` 固定（Chromium revision 1223 / Chrome for Testing 148.0.7778.96），字体固定为本地 `Noto Sans CJK SC`。
- 环境准备（开发/安装时，不在业务执行中临时做）：`uv sync --frozen`，然后 `.venv/bin/python -m playwright install chromium`。
- 标准命令：

  ```bash
  python -m support.diagram.raster --html <chart.html> --png <chart.png> --scale 2
  # 或经由已校验的 Result Contract 一次完成：
  python -m support.diagram.contract_chart --contract <contract.json> \
    --category-field model --value-field sales --series-field fuel_type --missing-series error \
    --format html --output <chart.html> --png <chart.png>
  ```

- 流程：固定 runtime 预检 → 检查输入 HTML → upstream `self_check.py` → Playwright 捆绑 Chromium 截取第一个 `<svg>` → Pillow 校验 PNG 像素/尺寸 → 临时文件原子重命名。成功返回 PNG 的宽高、bytes、SHA-256、scale 与 runtime 证明。
- **失败语义**：`RENDER_INPUT_INVALID`、`RENDER_RUNTIME_UNAVAILABLE`（缺依赖/版本不符/缺 Chromium/缺字体）、`RENDER_SELF_CHECK_FAILED`、`RENDER_TIMEOUT`、`RENDER_FAILED`。均非零退出并输出 `status=error` 的 JSON errors；不降级到系统 Google Chrome，不自动安装依赖，不无限重试，不把部分结果写成成功。
- 浏览器只从 Playwright 固定缓存/绑定的 Chromium 启动；禁止硬编码 `/Applications/Google Chrome.app` 或其它本机路径。固定 runtime preflight 失败应在执行开始即报错，而不是执行临时 `pip install` / `playwright install`。
- `render_runtime.json` 是版本清单，不是秘密或授权配置。所有产出均在调用方指定路径写入；生产数据不会被读取或改变。

## outputs

- 默认输出根：仓库 `outputs/diagram/`（`charts/<slug>.html`），可用 `--output-root` 或 `--output` 覆盖。
- `outputs/diagram/` 已 gitignore（可再生产物）。

## tests

- 随包测试：`support/diagram/tests/`，离线全绿。
- 其中 `test_dumbbell.py` 会把生成的 HTML 交给
  `.opencode/skills/diagram-design/scripts/self_check.py` 做可访问性与单文件安全自检（skill 不存在时跳过）。
- 已纳入 `make test` / `make ci` 门禁。
- `Ranked Bar`、Trend Line、Diverging Bar 与 Contract Adapter 提供 schema/validation、CLI、stack/严格缺失值/显式零值、时间轴/缺期/重复日期、正负零与单位口径、排序、TopN、错输入和 self_check 测试；`raster.py` 提供固定 runtime 成功与类型化失败测试（无浏览器的 CI 仅跳过需要真实浏览器的集成用例，不改变失败语义）。

## 适用 / 不适用

- 适用：
  - Dumbbell：两个主体在多个对应里程碑上的时间位置与时间差，如技术方案落地节奏、法规生效对比、发布计划对齐。
  - Comparison Line：多个主体在同一组有序类别上的同指标对比，如预售前 N 日小订、分环节转化率、跨代际累计曲线。
  - Ranked Bar：已验证 Result Contract 中的类别数值排名/构成（车型、品牌、区域等），可选一维堆叠；结果可复算、可读、不隐藏未要求的细节。
  - Trend Line：单序列在真实日期/月份时间轴上的指标趋势（销量、渗透率、价格、订单等）；缺期色带标出并断线，不补零、不插值。
  - Diverging Bar：类别项的同比、环比、百分点差、绝对增量或贡献，正值/负值/明确零值围绕统一零基准线。
- 不适用（not for）：
  - 多主体对比但横轴是离散有序类别（用 Comparison Line，不用 Trend Line）；单序列趋势不要塞进 Comparison Line。
  - 单主体事件沿时间轴铺开（用 timeline）。
  - 未经 Result Contract 的示意性/设计型图形（继续走上游 `diagram-design`）。
  - 事件事实核验、数据采集、搜索（属于上层独立研究仓库）。
  - 业务口径与领域解释（属于 `workspace/` 或独立研究仓库）。

## 消费方记录

| 消费方 | 用途 | 状态 |
|--------|------|------|
| `skills/mashang-diagram/SKILL.md` | 路由 `Milestone Temporal Dumbbell`、`Comparison Line`、`Ranked Bar`、`Trend Line`、`Diverging Bar` 到本能力；Dumbbell type 规范见 `references/type-milestone-dumbbell.md` | 已接入 |
| `.opencode/skills/diagram-design/` | upstream：提供通用类型的视觉规则与 `self_check.py`（对生成 HTML 做自检） | 已接入（只读） |

## 演进约定

新增图表类型时，按本目录模式逐个沉淀（schema + renderer + CLI + tests + README 类型小节），
不提前搭建完整图表平台；只有在日常工作中重复出现时才升级为通用能力。

## 双列排名条形图（Side-by-Side Ranked Bar Chart）

结构与偏好分析使用 HTML 组件 dual_ranked_bar。每行是一个组、维度和类目的汇总计数。输入须覆盖该维度全部互斥的已知样本，禁止预先截取 Top N。每列每维度以计数之和为分母，条宽固定在 0%–100%，零分母和未返回项显示 —。同量保留输入顺序。

```python
from support.diagram.dual_ranked_bar import dual_ranked_bar
html = dual_ranked_bar(data=df, group="generation", facet="config_type",
                       category="config_name", value="order_count",
                       groups=["M0","M1"], rank_mode="independent", precision=1)
```

groups 默认按首次出现顺序确定基期和本期。independent 按各列名次对齐，禁止展示差值。aligned 以基期降序排列同名类目，本期独有项追加，show_delta=True 仅对双方有效的同名项展示本期减基期的 pp。show_rank、show_value、show_share 默认开启。colors 默认浅灰和浅橙。JSON 入口使用 chart_type=dual_ranked_bar、data 记录数组和上述字段映射，输出 .html，无需 categories 和 series。

Gallery 已采用 P2 橙灰主题，正式报告沿用原默认主题。详见 [P2 审计](visual-audit.md) 与 [视觉规范和复现命令](visual-foundation.md)。
