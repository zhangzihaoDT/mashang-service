---
name: mashang-diagram
description: Project-owned diagram router for mashang-service. Use when a request needs a diagram, chart, or figure (图示/图表/可视化/画图) and you must decide between the project's own chart capability and the upstream diagram-design skill. Routes Milestone Temporal Dumbbell (里程碑时间哑铃图), Comparison Line (对比折线图), and Result-Contract data charts — Ranked Bar (数据条形图), Trend Line (单序列时间趋势图), Diverging Bar (正负变化条形图) — to support/diagram; routes Diagram V2 research reports and comparison charts to support.diagram.registry, and other visual types to the diagram-design skill, whose type references, visual rules, style-guide gate, and self_check remain the source of truth.
license: MIT
---

# mashang-diagram

项目自有的 **diagram 路由 Skill**。它不重画图形，也不复制 upstream；它决定**该由谁画**，然后交棒。

## 定位与边界

**Capability 决定「这是什么图、数据怎么算、几何怎么画」；Skill 决定「什么时候该用它、怎么放进研究报告、采用什么视觉皮肤」。**

```text
User intent
   ↓
/diagram → mashang-diagram（本 Skill）
   ↓
识别 visual type
   ├─ 自有类型 → support/diagram（Mashang Diagram Capability）
   └─ 通用类型 → diagram-design（upstream Skill，只读消费）
   ↓
diagram-design visual rules / self_check
```

- 本 Skill **不修改** upstream `diagram-design`（`.opencode/skills/diagram-design` 是 symlink）。
- 本 Skill **不内联**图表几何算法；几何属于 `support/diagram`。
- 视觉皮肤是**参数**，不是路由层的硬编码。路由不写死任何调色板。

## Diagram V2 报告与单图

已验证 Job 结果生成的研究报告使用自有组件。两个上市复盘契约直接调用 `support.reports.launch_comparison`，见 [上市复盘](../launch-review/SKILL.md)。默认单文件 HTML + 内联 SVG + 内部 Chart Spec JSON。先看 JSON 回执的业务状态、warnings、layout，异常再检查画面。无分享要求时不导出 PNG。

单图已有 Chart Spec 时执行 `.venv/bin/python -m support.diagram.registry --input spec.json --output chart.svg`。独立图用 standalone，内嵌用 embedded。单指标用 kpi_comparison，版本对比用 grouped_bar，按同名选项对齐的分组排名用 grouped_ranked_bar，配置偏好排名用 dual_ranked_bar（双列排名条形图，HTML，默认 independent 各列独立排序，同行不可相减，aligned 才可展示同名项 pp），按类别的有符号差用 diverging_bar，共享分箱用 comparison_histogram，双面板分箱频率及中位数用 faceted_frequency_distribution，构成用 stacked_100，阶段相对规模用 indexed_comparison_funnel，表格用 matrix_table（.html）。指标单位、分母和缺失规则见 [Diagram V2](../../support/diagram/README.md)。不在报告层实现几何。

贡献拆解用 waterfall，二维强度分布用 heatmap。组件样例与视觉基线由 `support.diagram.gallery` 生成。仅明确要求交互时，按 Diagram V2 文档给 registry 传 --echarts-js 和本地已校验的 echarts@6.0.0。缺库时报错，禁止在线回退。

## 最短路径（已有 Result Contract 的数值图优先）

若任务已给出品牌/实体、月份和明确查询意图，先按根协议读取一次所需数据登记信息，再按 `automotive-sales-query` 直接取得必要 Result Contract；成功后不要重复读同一字段，也不要枚举目录、跑 `dataset_status`、读源码或重读本 README/upstream 规则。然后：

1. 运行本节 Ranked Bar / Trend Line / Diverging Bar 的 `contract_chart` 命令（`--chart-type` 显式选择）；传 `--png` 时已包含 `self_check`、固定 Chromium 截图与 PNG 校验，无需再另跑 self_check/浏览器脚本。
2. `read_image` 复核一张最终 PNG（看标签/数字/裁切）；`present` 交付，再用同一契约的数据写最终正文。

**可以链式执行。** 在已经加载本 Skill、并确认字段的时候，把同一条 bash 里的查询 Job 输出直接接到 Adapter，例如
`…jobs.cli --job auto-brand-breakdown --job-param 'request=…' --format json > <contract.json> && … -m support.diagram.contract_chart --contract <contract.json> … --png <chart.png>`。不要等输出后再开一个 Step 去复制同一命令；中间不要为了看 JSON 形状而 `read` 契约文件。

只有命令返回 error 或类型判断不确定时，才回退查 README、type reference 或 upstream。不要运行无依赖的 `ls`/日期/状态探索，也不要为打印契约结构另起一步；这些检查不提供额外事实，也会增加无效 Steps。Adapter 的成功输出 `scope`（如 `category_totals` / `grand_total` / `missing_periods`）已是可引用的汇总，直接用于正文，不要再次计算或查 Parquet；未要求占比时，不要主动再算占比。

一张图只覆盖需要比较的多类别数据。只问一个车型/一个数字（例如单车型销量）时，用正文/表格回答，不要为单个值另建图或额外 `read_image`。

原 V1 类「销量构成 / 车型销量 / 排名」请求仍走 Ranked Bar 最短路径：`brand_breakdown` 不传 `split_by` 即可得到车型合计，无需额外查询动力拆分；只有用户明确要求动力/能源拆分时才传 `split_by=fuel_type` 和 `--series-field`（并遵守严格缺失规则）。不要为了“看看组成”额外拿一个 sparse 拆分矩阵来撞 `MISSING_SERIES_VALUE`。

## 第一步：识别 visual type

从用户意图里抽出两件事：**这张图在比较什么**，以及**比较的轴是不是时间**。

| 用户意图 | 类型 | 路由 |
|----------|------|------|
| 两个主体在**多个对应里程碑**上的时间位置与时间差（如技术落地节奏、法规生效对比、发布计划对齐） | **Milestone Temporal Dumbbell** | → 自有：`support/diagram` |
| 多个主体在同一组**有序类别**（如 N0–N3、周次、月份、环节）上的同一度量对比 | **Comparison Line（对比折线图）** | → 自有：`support.diagram.compare_line` |
| 已有 Result Contract 的**数值排名/构成**（按车型、品牌等类别排序，可堆叠动力等系列） | **Ranked Bar（数据条形图）** | → 自有：`support.diagram.contract_chart` |
| 一个指标在**真实日期/月份时间轴**上的观测趋势（如月度销量、价格、渗透率、订单） | **Trend Line（单序列时间趋势图）** | → 自有：`support.diagram.contract_chart` |
| 多个类别的正负变化（同比、环比、百分点差、绝对增量、贡献） | **Diverging Bar（正负变化条形图）** | → 自有：`support.diagram.contract_chart` |
| 同量纲两点数值比较，关注差距（before/after、target vs actual） | Dumbbell（数值型，bar 变体） | → 自有 `support.diagram.registry` 的 `dumbbell` |
| 一个主值条形 + 一个辅助参照（本期为主、基期只做参照），按主值排序 | Bullet（子弹图） | → 自有 `support.diagram.registry` 的 `bullet` |
| 单主体事件沿时间轴铺开 | Timeline | → upstream `diagram-design`（`type-timeline.md`） |
| 其他任何类型 | 见 upstream 40 类型表 | → upstream `diagram-design` |

规则：

- 时间轴 + 成对事件节点 → 走自有 Milestone Temporal Dumbbell。
- 时间轴 + 单侧事件序列 → 走 upstream Timeline。
- 多个主体 + 同一组有序类别 + 同一度量 → 走自有 Comparison Line；横轴是类别，不是真实时间比例。
- 有已验证 Result Contract、要按数值排名或构成画条形/堆叠条形 → 走自有 Ranked Bar；不要手写 HTML/SVG，也不要把业务数据塞进 upstream 视觉规范。没有 Result Contract 的示意图/非数据图形仍走 upstream。
- 单个指标 + 真实时间轴 + 缺期需断线 → 走自有 Trend Line（横轴按日历时间比例，不是观测点序号）。
- 类别 + 有符号变化（含 0）→ 走自有 Diverging Bar（统一零基准线；`value_kind` 必须显式）。
- 量纲是数值而不是日期 → 走自有数值型 Dumbbell。
- 拿不准时，先读两边对应的 type reference，再选；不要凭标题猜。

## 自有类型：Milestone Temporal Dumbbell

详细规范见 [`references/type-milestone-dumbbell.md`](references/type-milestone-dumbbell.md)。

工作流：

1. **整理数据契约。** 一行一个 milestone，字段：`milestone / entity_a / date_a / event_a / entity_b / date_b / event_b`；`delta_days` 由 capability 从日期派生，不要手填。
2. **决定 skin。** 默认沿用 `DumbbellTheme`（全局视觉识别）；如需项目报告皮肤，构造 `DumbbellTheme` 覆盖 token，而不是在路由层写死颜色。
3. **调用 capability 渲染。**

   ```bash
   python -m support.diagram.dumbbell \
     --input <rows.json> --format html \
     --output-root workspace/outputs
   ```

   Python API（需要自定义 skin 时）：

   ```python
   from support.diagram.dumbbell import build_chart, render
   from support.diagram.theme import DumbbellTheme
   chart = build_chart(payload).validate()
   html = render(chart, DumbbellTheme(paper="#FFFFFF"))
   ```

4. **跑 upstream 自检。** 生成的 HTML 必须通过：

   ```bash
   python .opencode/skills/diagram-design/scripts/self_check.py <generated.html>
   ```

5. **Skill 负责收尾：** 标题、副标题、说明文字、数据来源与口径、在报告中的版式位置。

## 自有类型：Comparison Line（对比折线图）

适用于多个主体在同一组**有序类别**上的同指标对比；契约、校验和线型/颜色规则见 `support/diagram/README.md` 的「类型二：Comparison Line」。不要把真实时间轴趋势或单条序列塞进此类型。

1. 准备 `categories`（至少 2 个且不重复）与 `series`（至少 2 条、名称唯一、长度一致）；可选 `role="own"` 最多一个，以及 `y_min/y_max/y_step/decimals/value_suffix/markers`。
2. 直接调用 capability，不手写 HTML/SVG：

   ```bash
   python -m support.diagram.compare_line \
     --input <payload.json> --format html \
     --output workspace/outputs/charts/<name>.html
   ```

   `--format svg` 输出独立 SVG，`--format json` 返回 Result Contract。
3. 生成的 HTML 必须通过 upstream `self_check.py`；保留标题、来源与口径说明。

## 自有类型：Ranked Bar（Result Contract 数据条形图）

输入必须是已验证的 **Result Contract**（或 `jobs.cli` 的 `summary_json` 包装）。Adapter 只读该契约的 `result.tables` 和 `scope`，不读取 Parquet/CSV；不要绕过它写一次性绘图或分析脚本。图表数据、正文和表格使用同一份契约。

1. 用既定查询 Job 得到 Result Contract，例如按动力拆分的品牌车型组成：

   ```bash
   python -m jobs.cli --job auto-brand-breakdown \
     --job-param 'request={"brand":"<品牌>","month":"YYYY-MM","split_by":"fuel_type"}' \
     --format json > <contract.json>
   ```

2. 直接调用 Adapter CLI（`--series-field` 仅在契约有拆分列时传；`--top-n` 仅在用户明确要求 Top N 时传，默认完整展示）：

   ```bash
   python -m support.diagram.contract_chart \
     --chart-type ranked_bar \
     --contract <contract.json> --category-field model --value-field sales \
     --series-field fuel_type --missing-series error --title "<标题>" --format html \
     --output workspace/outputs/charts/<name>.html \
     --png workspace/outputs/charts/<name>.png
   ```

   省略 `--series-field` 输出单系列排行；`--format svg|json` 分别输出独立 SVG / 图表 Result Contract。**缺失的类别×系列组合一律拒绝出图**：默认就是 `--missing-series error`（所有涉及系列拆分的标准调用都显式带上）；旧 `--missing-series zero-with-note` 已废弃并返回 `MISSING_SERIES_POLICY_REMOVED`，不会补零。`null`/未知数值/缺失记录不得画成 0；只有契约明确返回的真实零值可行。遇到 `MISSING_SERIES_VALUE` 不得自行补零或改用旧参数，应报告缺口并要求 Operator 在可证明零值语义时生成明确零值记录。若用户仍要图且同一契约的合计可用，可去掉 `--series-field` 画**明确标注为车型合计**的单系列图（保留 `--top-n`），并说明这不是动力拆分堆叠图；不要因为拆分图失败就跳过 `present`。完整拆分只在 Operator 给出完整矩阵或经证明的显式零值记录后重试。未知动力标签保留为独立系列，不合并到“其他”。完整规则见 `support/diagram/README.md`。

3. 加 `--png` 会用锁定的 Playwright/Chromium runtime 先过 upstream `self_check.py`，再截取 PNG 并校验尺寸/文件；不要另行安装浏览器或用系统 Chrome。检查来源/口径与「逐系列完整矩阵（缺失拒绝，明确零值保留）」是否清楚；PNG 失败时 Adapter 返回非零 error，不能声称完成。
4. 交付前用 `read_image` 做图像级可读性复核（标签/数值不遮挡、不裁切）；`self_check` 和 PNG 尺寸校验不替代这一步。正文、表格与图表都引用同一份已校验契约，不再直接读 Parquet。

## 自有类型：Trend Line（单序列时间趋势图）

适用于**单序列**在真实日期/月份时间轴上的一个指标趋势（月度销量、渗透率、价格、订单等）。x 轴必须按日历时间比例；不要把不等距日期当等距类别，也不要把多主体有序类别对比塞进 Trend Line（那是 Comparison Line）。契约见 `support/diagram/README.md` 「类型四」。

1. 输入使用已验证 Result Contract 的 `date_month` 类时间字段 + 数值字段，调用 Adapter 并显式指定时间字段和粒度（`month` 或 `date`；日期粒度按自然日）：

   ```bash
   python -m support.diagram.contract_chart --chart-type trend_line \
     --contract <contract.json> --time-field date_month --granularity month \
     --value-field sales --missing-series error --format html \
     --output workspace/outputs/charts/<name>.html --png workspace/outputs/charts/<name>.png
   ```

2. **缺期不补零、不插值、不连线**。Adapter 只保留契约中实际返回的点；缺月份/缺日期会在 `scope.missing_periods`、图面色带和来源脚注中披露。若结果有 `missing_periods` / `gap_spans`，正文必须说明缺期；不要擅自补全时间序列。重复时间、时间乱序、非法日期/粒度或 `null` 都会报错（Adapter 会把合法输入按时间排序；不会合并重复 period）。
3. `--format svg|json` 与 `--png` 沿用统一入口；交付前 `read_image` 检查缺期色带/断线和标签。保留数据的真实起始/结束与来源、口径，不把缺口说成 0 或连续观测。
   若输入本来就是裸 chart payload，也可直接 `python -m support.diagram.trend_line --input <payload.json> --format html|svg|json`（仍走同一 schema/renderer）。

## 自有类型：Diverging Bar（正负变化条形图）

适用于多个类别在同一指标上的正负变化（同比、环比、百分点差、绝对增量、贡献）。同一张图所有柱共享零基准线；正值、负值、明确的零值都会保留。

1. 输入必须有有符号数值列，并**显式声明指标口径**：

   ```bash
   python -m support.diagram.contract_chart --chart-type diverging_bar \
     --contract <contract.json> --category-field brand --value-field yoy_pct \
     --value-kind percentage --sort-order descending --missing-series error \
     --format html --output workspace/outputs/charts/<name>.html --png workspace/outputs/charts/<name>.png
   ```

   `--value-kind` 只能显式选 `percentage`（%）、`percentage_point`（百分点）、`absolute`（绝对数值）；Adapter 不会替你算同比/环比，也不会把三种口径互相换算。同比/环比只是语义，数值必须来自契约；自己的 value_label/title 说明清楚。
2. 正、负、0 都是真实观测：0 不下落为缺失，仍保留类别并显示 0 / 0%。排序用 `--sort-order descending|ascending|input` 确定；默认按带符号数值降序；正负颜色沿用项目视觉语义，不另造配色。`--format svg|json` 与 `--png` 沿用统一入口。
3. 可用 `support/diagram/examples/diverging_bar_yoy_contract.json` 的 Result Contract 验证；交付前 `read_image` 检查零基准线、正负两侧及数值标签。不要把 `--missing-series zero-with-note` 当成修复缺口的办法。
   裸 chart payload 可直接 `python -m support.diagram.diverging_bar --input <payload.json> --format html|svg|json`。

## 通用类型：委派 upstream diagram-design

对于任何非自有类型：

1. 读取 `.opencode/skills/diagram-design/SKILL.md`，以它为唯一事实来源，走它自己的 type 选择、style-guide gate、复杂度预算与 `self_check.py`。
2. 不要绕过它的 gate，也不要把自有类型塞进它的类型表。
3. 本 Skill 只保留「识别 + 交棒」职责，不复制它的 type references。

## 视觉与品牌口径

- 图表内容（数据、几何、可访问性）由 capability 保证。
- 报告版式、标题层级、卡片与皮肤，优先沿用 `docs/共享规范/report_visual_system.md` 与 `diagram-design` 的视觉规则。
- 路由层**不得写死** raccoon / 任何调色板；皮肤通过 `DumbbellTheme` 注入。

## 参考

- 自有类型规范：`references/type-milestone-dumbbell.md`；Comparison Line 契约见 `support/diagram/README.md`
- 数据能力：`support/diagram/README.md`
- upstream 类型：`.opencode/skills/diagram-design/references/type-*.md`
- 接入说明：`.opencode/integrations/diagram-design.md`
