# support/diagram — Diagram Base Capability

## 能力定位

**领域无关的图表数据契约 + 确定性渲染原语。**

当前包含三个图表类型：

> **① Milestone Temporal Dumbbell（里程碑时间哑铃图）**
> 比较两个主体在多个对应里程碑上的时间位置及时间差。
>
> **② Comparison Line（对比折线图）**
> 多个主体在同一组有序类别上的同指标对比，用「颜色 + 线形」双编码区分主体。
>
> **③ Ranked Bar（数据条形图）**
> 对已验证 Result Contract 的类别数值排名/构成做横向条形图，可选一维堆叠。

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
  - `from support.diagram.contract_chart import build_chart_from_contract`
- CLI:
  - `python -m support.diagram.dumbbell --input rows.json --format html`
  - `python -m support.diagram.dumbbell --input rows.json --format json`
  - `python -m support.diagram.compare_line --input rows.json --format html|svg|json`
  - `python -m support.diagram.ranked_bar --input chart.json --format html|svg|json`
  - `python -m support.diagram.contract_chart --contract result.json --category-field model --format html`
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
4. 每条线在末端直接标数值，按最小 17px 间距避让，省掉图例与曲线之间的往返。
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

### Result Contract Adapter（最短消费路径）

```bash
python -m support.diagram.contract_chart \
  --contract <ResultContract.json> --category-field model --value-field sales \
  --series-field fuel_type --title "<标题>" --format html \
  --output workspace/outputs/charts/<name>.html
```

- 接受 `jobs.cli` 的 `summary_json` 包装或业务 Result Contract 本体；外包 `status` 与内层 `status=success` 都必须成立，`scope/result` 必须齐全。
- 只读取该 contract 的 `result.tables` 与 `scope`；不会打开 Parquet/CSV/生产路径。相同输入的产生值由契约决定；缺少字段、非数值、负值或错误状态都返回 typed error（非零退出 + JSON errors），不猜字段或默默修复。
- 默认排序：类别合计降序；**没有默认 Top N**。只有显式 `--top-n N` 才将尾部合并为“其他 N 款/项”，并在来源脚注记录；用户要求完整明细时必须全量显示。
- 缺失 `category × series` 单元格：默认 `missing-series=zero-with-note` 将其按 0 计入，**同时**在来源脚注写明数量、系列来自同一契约、未知类别不合并；也可传 `missing-series=error` 拒绝稀疏表。源表未返回的未知动力标签保留为独立系列，绝不并入其他。
- `--output` 指向最终交付文件；CLI 标准输出是 `status/scope/result/artifacts` JSON，不要求 Agent 写 Python 脚本。
- 需要 PNG 时，在同一条 Adapter CLI 命令加 `--png <name>.png`（默认 2x）。这会先写 HTML、通过 upstream self_check，再用固定 runtime 的 Chromium 截图并校验；HTML 生成成功但 PNG 失败时不会返回 `status=success`。

### 主题口径（不是新增第三套视觉体系）

项目自有的 `support.diagram`（Dumbbell / Comparison Line / Ranked Bar）沿用 `DumbbellTheme` 与既有 Raccoon palette：白底、`#174A7C` 深蓝、`#D79A36` 金色、本地 `Noto Sans CJK SC`，无外部字体。upstream `diagram-design` 在 `mashang-research` profile 下保留它自己的 shipped palette（`#f5f5f5` 纸面、`#2d3142` 墨色、`#eb6c36` 强调色）。路由按图表归属选系统：项目自有数值图走 `support.diagram`，其余设计型图走 upstream；Ranked Bar 复用 Comparison Line 已有的 series 色，不新造配色，不在路由层写死颜色。不得在临时脚本里混用两套 token。

## 固定 Raster Runtime 与失败语义

- 依赖在 `pyproject.toml` / `uv.lock` 中锁定：`playwright==1.60.0`；浏览器版本在 `support/diagram/render_runtime.json` 固定（Chromium revision 1223 / Chrome for Testing 148.0.7778.96），字体固定为本地 `Noto Sans CJK SC`。
- 环境准备（开发/安装时，不在业务执行中临时做）：`uv sync --frozen`，然后 `.venv/bin/python -m playwright install chromium`。
- 标准命令：

  ```bash
  python -m support.diagram.raster --html <chart.html> --png <chart.png> --scale 2
  # 或经由已校验的 Result Contract 一次完成：
  python -m support.diagram.contract_chart --contract <contract.json> \
    --category-field model --value-field sales --series-field fuel_type \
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
- `Ranked Bar` 与 Contract Adapter 提供 schema/validation、CLI、stack/零值/未知分类、TopN、错输入和 self_check 测试；`raster.py` 提供固定 runtime 成功与类型化失败测试（无浏览器的 CI 仅跳过需要真实浏览器的集成用例，不改变失败语义）。

## 适用 / 不适用

- 适用：
  - Dumbbell：两个主体在多个对应里程碑上的时间位置与时间差，如技术方案落地节奏、法规生效对比、发布计划对齐。
  - Comparison Line：多个主体在同一组有序类别上的同指标对比，如预售前 N 日小订、分环节转化率、跨代际累计曲线。
  - Ranked Bar：已验证 Result Contract 中的类别数值排名/构成（车型、品牌、区域等），可选一维堆叠；结果可复算、可读、不隐藏未要求的细节。
- 不适用（not for）：
  - 单条序列在真实时间轴上的连续趋势（Comparison Line 的横轴是有序类别，不是时间刻度）。
  - 单主体事件沿时间轴铺开（用 timeline）。
  - 未经 Result Contract 的示意性/设计型图形（继续走上游 `diagram-design`）。
  - 事件事实核验、数据采集、搜索（属于上层独立研究仓库）。
  - 业务口径与领域解释（属于 `workspace/` 或独立研究仓库）。

## 消费方记录

| 消费方 | 用途 | 状态 |
|--------|------|------|
| `skills/mashang-diagram/SKILL.md` | 路由 `Milestone Temporal Dumbbell`、`Comparison Line`、`Ranked Bar` 到本能力；Dumbbell type 规范见 `references/type-milestone-dumbbell.md` | 已接入 |
| `.opencode/skills/diagram-design/` | upstream：提供通用类型的视觉规则与 `self_check.py`（对生成 HTML 做自检） | 已接入（只读） |

## 演进约定

新增图表类型时，按本目录模式逐个沉淀（schema + renderer + CLI + tests + README 类型小节），
不提前搭建完整图表平台；只有在日常工作中重复出现时才升级为通用能力。
