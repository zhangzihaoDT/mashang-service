# Report Visual System

## Overview

mashang-service 当前提供两套报告视觉主题，共用同一套 HTML 组件与布局基线：

1. **默认 Raccoon 风格**：蓝金品牌配色，左上角使用 Raccoon 标识与“Raccoon Research”，适用于日常分析与研究报告。
2. **智己报告版**：企业级发布主题，使用陶土橙与暖灰配色，区别于默认 Raccoon 风格。左上角使用“IM”字标与“IMM Research”。当前 LS8Neo 上市深度研究报告是该主题的首个视觉参考实例。

报告组件与模板沉淀自两个成功案例：
- `pk_weekly_compare_ls8_ls9` — 表格型情报报告
- `竞争洞察A3人群流转` — 图表型情报报告

### 主题边界

- 默认主题定义在 `support/reports/templates/report_style.css`，保持 Raccoon 蓝金配色。
- 智己报告版是企业发布主题，不改变默认主题；专属 token 和图表颜色在报告生成层集中定义，避免分散的页面级硬编码。
- 主题名称为“智己报告版”；品牌区固定为左侧“IM”字标、右侧“IMM Research”。“IM”是字标，“IMM Research”是品牌文字，两者不得合并成“IM Research”。
- 视觉特征：白色页面底色、暖灰文字与边界、陶土橙作为主强调色，浅暖灰用于面板与表头；保持清晰、克制、适合企业级发布的研究报告排版。
- 色彩基准：主强调 `#D27048`，强调深色 `#B25B38`，正文 `#414140`，次级文字 `#7C827F`，边界 `#CBCCCA`，暖灰面板 `#ECEAE5`，浅行底 `#F7F6F3`；状态色沿用当前报告中定义的正负/警示语义。
- 智己报告版应作为独立主题定义在可复用样式或生成器主题层；不得覆盖默认 `report_style.css` 的 Raccoon token。后续新报告采用该主题时，须同时应用颜色、品牌区和组件样式，不能只替换页面标题或单一颜色。
- 当前已落地视觉参考：`workspace/outputs/reports/LS8Neo_上市第5天深度研究.html`。该文件是参考实例，不代表其生成脚本已经支持通用智己报告主题。
- **2026-12-24 车型上市复盘（两期图表）基线**：`workspace/outputs/reports/LS9M1_上市复盘_D7_对比LS9M0.html`，为「智己报告版（IMM Research）+ Raccoon V2.0-P2」。后续同类报告沿用；结构和图表约定见 [launch-review 报告基线](../../skills/launch-review/references/report_baseline.md)。同目录的 `_V2_P2.html` 是过渡版，不是基线。

## 智己报告版（IMM Research）数值格式约定

适用于采用智己报告版的 HTML 报告，正文、摘要卡、结论、表格、图表标签、图注和无障碍描述须一致执行。

- 所有带小数的展示值统一保留 **1 位小数**。使用原始精度计算，在最终展示时按常规四舍五入（half-up）呈现；不得先截断字符串，也不得用已经四舍五入的值继续计算。
- 适用范围包括百分比、百分点、均值、中位数、金额、店均锁单量、占比、同比和环比等。整数计数保持整数，不补 `.0`；日期、时间、编号、哈希和版本号不适用。
- 逐项保留 1 位后，合计或差值与展示项直接相加可能存在 ±0.1 的尾差。报告的数字口径须注明：「整数计数不补小数；比率、占比差、均值与中位数统一保留 1 位小数（四舍五入）；逐项保留 1 位后，合计与差值可能有 ±0.1 的尾差。」不得为消除尾差修改原始值。
- 个别指标的业务定义明确要求其他精度时，须在该报告口径中单独说明为例外，不得局部静默切换精度。

## CSS 组件库

所有可复用组件定义在 `templates/report_style.css`，通过 `<link rel="stylesheet" href="../../templates/report_style.css">` 引入。

### 页面外壳

| Class | 用途 |
|-------|------|
| `.report-page` | body class，纯白背景 + 标准字体 |
| `.report-container` | 居中容器，max-width: 1360px |
| `.report-title` | h1 标题，蓝色左侧强调线 |
| `.report-subtitle` | 副标题/数据源说明 |
| `.report-section` | 每个图表/表格的外层容器 |
| `.section-title` | 章节标题 h2，蓝色左侧线 |
| `.section-note` | 图表说明文字 |
| `.chart-box` | Plotly 图表的白色卡片容器 |

### 摘要卡片

```html
<div class="summary-grid">
  <div class="summary-card">
    <div class="summary-value">核心数字</div>
    <div class="summary-label">指标名称</div>
    <div class="summary-hint">补充说明</div>
  </div>
</div>
```

### 表格

```html
<table class="report-table">
  <thead><tr><th>...</th></tr></thead>
  <tbody>
    <tr><td class="num">数字</td></tr>
    <tr class="section-row">分组行</tr>
  </tbody>
</table>
```

- 表头：浅灰底 + 深蓝文字 + 蓝色底边（无大面积深蓝）
- 斑马纹：`--zh-row-alt` (#FAFAFA) 极浅灰
- Hover：`--zh-row-hover` (#F3F6F8)
- 数字：`.num`（tabular-nums + 加粗）
- 排名：`.rank`（居中 + 浅灰文字）
- 正负 delta：`.delta-positive` / `.delta-negative`

### Badge

| Class | 背景 | 用途 |
|-------|------|------|
| `.badge` | 通用基类 | 半透描边 |
| `.badge-blue` | 浅蓝底 + 蓝边 | 常规标签 |
| `.badge-gold` | 浅金底 + 金边 | 重点标签 |
| `.badge-muted` | 浅灰底 + 灰边 | 次要标签 |
| `.badge-six-seat` | 浅金描边 | 6座标记，仅用于表格内 |
| `.badge-key` | 浅金描边 | 关键车型/事件标记 |

### Barcell（排名数据条）

```html
<div class="barcell"><div class="bar" style="width:60%;"></div><div class="txt">数据</div></div>
<div class="barcell"><div class="bar six" style="width:40%;"></div><div class="txt">数据</div></div>
```

- Track：极浅灰 #F8FAFC + 圆角
- Bar：左 3px 强调线 + 低透明填充
- `.bar`：蓝色（本品）| `.bar.six`：金色（事件）| `.bar.positive`：绿色 | `.bar.negative`：红色
- txt：加粗 + tabular-nums

## Plotly 图表主题

统一主题函数在 `utils/plotly_theme.py`：

```python
from support.reports.plotly_theme import ZH, apply_zh_theme, get_series_color

# 按业务角色取色
color = get_series_color('own')           # 本品
color = get_series_color('event')         # 事件车型
color = get_series_color('competitor', 0) # 普通竞品（轮循 steel/sage/mauve/sky_muted）
color = get_series_color('ash')           # 参考线

# 应用统一视觉
apply_zh_theme(fig)

# 双Y轴零线对齐
align_dual_zero(fig, y1=y1_data, y2=y2_data)
```

### 颜色语义

| Role | Hex | 使用场景 |
|------|-----|---------|
| `own` | #174A7C | 本品、主指标、主结论 |
| `event` | #D79A36 | 事件车型、关键冲击、重点高亮 |
| `steel` / `sage` / `mauve` / `sky_muted` | #4F6F82 / #7A8B76 / #7D6A8E / #6A93B8 | 普通竞品轮循 |
| `ash` | #9AA3AD | 参考线、均值、累计线 |
| `positive` / `negative` | #2A9D8F / #D95F59 | 正负变化 |

### 主题配置

| 属性 | 值 |
|------|-----|
| paper_bgcolor | #FFFFFF |
| plot_bgcolor | #FFFFFF |
| gridcolor | #EEF2F6 |
| axis linecolor | #C7CDD4 |
| yaxis zerolinecolor | #6B7280, width=2 |
| xaxis zeroline | False |
| yaxis zeroline | True |
| tickfont color | #5F6B7A |
| axis title color | #374151 |

## 约束规则

1. 报告优先使用 `report_style.css`，不在脚本内重复写整套 CSS。
2. 允许保留少量报告专属 CSS（仅 layout 或特殊业务样式），不重复定义全局 color token。
3. Plotly 图表调用 `apply_zh_theme`，颜色通过 `get_series_color(role)` 分配。
4. 颜色按业务角色分配，不按 series 顺序机械分配。
5. 表格明细优先 HTML table，趋势/关系/分布才用 Plotly。
6. 普通背景、斑马纹、表格分栏不得使用浅蓝（`--zh-blue-100`）。
7. 金色只用于重点、事件、警示、6座标记、关键进度条。
8. y=0 zeroline 对净流入/净流出/正负变化图表必须显著。
9. **静态资源路径约定**：报告落在 `workspace/outputs/reports/`，模板/资产在 `support/reports/templates/` 与 `assets/`，因此 `<link>/<img>` 必须用 **`../../templates/report_style.css`、`../../assets/brand/...`**（`report_base.html` 的 `static_prefix` 传 `../..`）。用 `../` 会指向不存在的 `outputs/templates/`，导致 CSS 不渲染——`market_state_observation` 曾踩此坑。
9. 超过 6 个系列时，高亮本品/事件车型，其余竞品降为低饱和灰蓝或透明度。
10. **图表列数没有“一行一张图”的硬约束**：IMM Research 中，同一指标组、同一阅读层的紧凑对比图（Grouped Bar、Dumbbell、Stacked 100 等）可使用两列网格，按从左到右、从上到下阅读；两列各自使用独立坐标轴，不暗示同轴比较。时间序列、漏斗、双面板图和宽表仍占整行；窄屏（≤1100px）退为单列。

## 品牌 HTML 报告渲染

从仓库根目录运行以下命令。

## 品牌资产

```
support/reports/assets/brand/
├── brand_palette.json
├── raccoon_avatar_light.png
└── zihao_signature_transparent.png
```

## 模板

```
support/reports/templates/
├── report_base.html         # Jinja2 基模板
├── report_style.css         # 品牌 CSS
├── report_generic.html      # 通用报告
└── forecast_report.html     # 预测报告专用
```

## 输出路径

```
workspace/outputs/reports/
```

## 渲染方式

```bash
# 从 Result Contract JSON 渲染
python support/reports/render_html_report.py \
  --input workspace/outputs/tables/result.json \
  --output workspace/outputs/reports/report.html

# 从 pipe 渲染（分析脚本 → 报告）
python apps/cli/orders/daily_lock_count.py --format json \
  | python support/reports/render_html_report.py
```
