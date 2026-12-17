---
name: mashang-diagram
description: Project-owned diagram router for mashang-service. Use when a request needs a diagram, chart, or figure (图示/图表/可视化/画图) and you must decide between the project's own chart capability and the upstream diagram-design skill. Routes Milestone Temporal Dumbbell (里程碑时间哑铃图), Comparison Line (对比折线图), and transactional Result-Contract data charts to support/diagram; routes every other visual type to the diagram-design skill, whose type references, visual rules, style-guide gate, and self_check remain the source of truth.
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

## 最短路径（已有 Result Contract 的数值图优先）

若任务已给出品牌/实体、月份和明确查询意图，先按根协议读取一次所需数据登记信息，再按 `automotive-sales-query` 直接取得必要 Result Contract；成功后不要重复读同一字段，也不要枚举目录、跑 `dataset_status`、读源码或重读本 README/upstream 规则。然后：

1. 运行本节 Ranked Bar 的 `contract_chart` 命令；传 `--png` 时已包含 `self_check`、固定 Chromium 截图与 PNG 校验，无需再另跑 self_check/浏览器脚本。
2. `read_image` 复核一张最终 PNG（看标签/数字/裁切）；`present` 交付，再用同一契约的数据写最终正文。

**可以链式执行。** 在已经加载本 Skill、并确认字段的时候，把同一条 bash 里的查询 Job 输出直接接到 Adapter，例如
`…jobs.cli --job auto-brand-breakdown --job-param 'request=…' --format json > <contract.json> && … -m support.diagram.contract_chart --contract <contract.json> … --png <chart.png>`。不要等输出后再开一个 Step 去复制同一命令；中间不要为了看 JSON 形状而 `read` 契约文件。

只有命令返回 error 或类型判断不确定时，才回退查 README、type reference 或 upstream。不要运行无依赖的 `ls`/日期/状态探索，也不要为打印契约结构另起一步；这些检查不提供额外事实，也会增加无效 Steps。Adapter 的成功输出 `scope.grand_total`、`scope.totals_by_series`、`scope.category_totals` 已是可引用的汇总，直接用于正文，不要再次计算或查 Parquet；未要求占比时，不要主动再算占比。

一张图只覆盖需要比较的多类别数据。只问一个车型/一个数字（例如单车型销量）时，用正文/表格回答，不要为单个值另建图或额外 `read_image`。

## 第一步：识别 visual type

从用户意图里抽出两件事：**这张图在比较什么**，以及**比较的轴是不是时间**。

| 用户意图 | 类型 | 路由 |
|----------|------|------|
| 两个主体在**多个对应里程碑**上的时间位置与时间差（如技术落地节奏、法规生效对比、发布计划对齐） | **Milestone Temporal Dumbbell** | → 自有：`support/diagram` |
| 多个主体在同一组**有序类别**（如 N0–N3、周次、月份、环节）上的同一度量对比 | **Comparison Line（对比折线图）** | → 自有：`support.diagram.compare_line` |
| 已有 Result Contract 的**数值排名/构成**（按车型、品牌等类别排序，可堆叠动力等系列） | **Ranked Bar（数据条形图）** | → 自有：`support.diagram.contract_chart` |
| 同量纲两点数值比较，关注差距（before/after、target vs actual） | Dumbbell（数值型，bar 变体） | → upstream `diagram-design`（`type-bar.md`） |
| 单主体事件沿时间轴铺开 | Timeline | → upstream `diagram-design`（`type-timeline.md`） |
| 其他任何类型 | 见 upstream 40 类型表 | → upstream `diagram-design` |

规则：

- 时间轴 + 成对事件节点 → 走自有 Milestone Temporal Dumbbell。
- 时间轴 + 单侧事件序列 → 走 upstream Timeline。
- 多个主体 + 同一组有序类别 + 同一度量 → 走自有 Comparison Line；横轴是类别，不是真实时间比例。
- 有已验证 Result Contract、要按数值排名或构成画条形/堆叠条形 → 走自有 Ranked Bar；不要手写 HTML/SVG，也不要把业务数据塞进 upstream 视觉规范。没有 Result Contract 的示意图/非数据图形仍走 upstream。
- 量纲是数值而不是日期 → 走 upstream 数值型 Dumbbell（bar 变体）。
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
     --contract <contract.json> --category-field model --value-field sales \
     --series-field fuel_type --title "<标题>" --format html \
     --output workspace/outputs/charts/<name>.html \
     --png workspace/outputs/charts/<name>.png
   ```

   省略 `--series-field` 输出单系列排行；`--format svg|json` 分别输出独立 SVG / 图表 Result Contract。未返回的系列单元格按 Adapter 的显式规则处理（默认在来源脚注写明按 0 计；`--missing-series error` 则拒绝）；未知动力标签保留为独立系列，不合并到“其他”。完整规则见 `support/diagram/README.md`。

3. 加 `--png` 会用锁定的 Playwright/Chromium runtime 先过 upstream `self_check.py`，再截取 PNG 并校验尺寸/文件；不要另行安装浏览器或用系统 Chrome。检查来源/口径和零值/缺失脚注是否保留；PNG 失败时 Adapter 返回非零 error，不能声称完成。
4. 交付前用 `read_image` 做图像级可读性复核（标签/数值不遮挡、不裁切）；`self_check` 和 PNG 尺寸校验不替代这一步。正文、表格与图表都引用同一份已校验契约，不再直接读 Parquet。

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
