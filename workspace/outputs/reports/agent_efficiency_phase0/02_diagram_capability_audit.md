# 02 · 现有绘图与渲染资产盘点

> Agent Execution Efficiency Optimization V1 — Phase 0  
> 仓库：`mashang-service`，HEAD `c765630c31764e3bd1ef1aa9183df330f3584d91`（工作区已有他人修改，本审计以当前工作树为准）  
> 外部：`diagram-design` checkout HEAD `8d8b2993ee2256ee7dfc0eeb3b5713aba3b60792`（其 `SKILL.md` 工作树有修改）；本阶段只读，无实现变更。

## 1. 盘点结论

1. `support/diagram` **已经实现两种确定性图表**：Milestone Temporal Dumbbell 与 Comparison Line。它们都使用纯标准库、静态 inline SVG、`DumbbellTheme` 和相同 CLI/contract 形态。
2. **Comparison Line 已实现但未接入项目路由。** `skills/mashang-diagram/SKILL.md` 的路由表只有 Milestone Dumbbell，其余类型一律委派 upstream；`support/capabilities/registry.json` 的 callables / smoke 只有 `dumbbell.py`；`support/diagram/README.md` 的消费方记录也没有 Comparison Line。结果是“有实现、有 22 个测试、有示例文件”，但正常 Agent 会把它当成 upstream 的通用类型处理，实际被隐藏。
3. upstream `diagram-design` 是 **40 套视觉类型规范 + 自检脚本**，不是 40 个可直接调用的数据渲染器。它没有把数据绑定、几何、验证固化成 Python API；每次仍要 Agent 写 HTML/SVG。对 `bar` 这类需求，它只能提供设计规则，不能消除基线中的手写脚本/试错。
4. `support/reports` 是品牌化 Result Contract 的 HTML 报告壳（KPI、表格、说明），**不是图表能力**；`support/reports/plotly_theme.py` 只是可被研究脚本导入的 Plotly 配色/布局主题，没有 schema、统一渲染入口、输出契约或验收门禁。
5. 输入契约到图表的桥缺失：现有 `support/diagram` 只接收图表 payload，不接受 Result Contract；基线于是绕过 `jobs`/契约，直接用 `tp_and_mix_ways_loader.py` 读取整张 Parquet、自己 pandas 聚合、写一次性 HTML/SVG、自己找浏览器导出 PNG。
6. 渲染入口没有固定：`playwright` 1.60.0 在当前 `.venv` 可导入，但**未出现在 `pyproject.toml` 或 `uv.lock`**；默认 Playwright 浏览器不可用，基线最终用系统 Google Chrome 指定 `executable_path`。这不是可复现的渲染环境。
7. `operators/market` 的查询契约少了可复用的品牌×车型×动力拆分：`brand_breakdown` 默认只按 `model` 分组；`_effective_dimensions` 只允许单个 `--dimension` 覆盖。基线要“车型组成 + 纯电/增程”时必须自己读 Parquet。

## 2. 确定性图表能力：`support/diagram`

### 2.1 逐项盘点

| 项 | Milestone Temporal Dumbbell | Comparison Line |
|---|---|---|
| 实现 | `support/diagram/dumbbell.py` + `renderers/html.py` + `renderers/svg.py` | `support/diagram/compare_line.py` + `renderers/line.py` |
| 语义 | 两个主体在多个对应**里程碑**上的日期位置与时间差；横轴是真实日期 | 多个主体在同一组**有序类别**（N0–N3、周次、月份、环节）上的数值对比；不是真实时间刻度 |
| 输入契约 | rows: `milestone/date_a/event_a/date_b/event_b`；chart 级 `entity_a/entity_b/title/subtitle/source_note`；`delta_days` 由 `date_b - date_a` 派生 | `categories`、`series[{name, role, values, color?, dash?}]`、`title/subtitle/x_label/y_label/source_note`、`y_min/y_max/y_step/decimals/value_suffix/markers` |
| 校验 | 至少 1 个 milestone；milestone 非空且唯一；日期支持 3 种格式；实体名可从行或表级解析且不能冲突；时间差方向固定 | ≥2 个不重复 category；≥2 条不重名 series；每 series 长度匹配且值为有限数值；`role` 只能 own/peer 且至多一个 own；decimals 0–3；y_step>0；y 范围合法 |
| 视觉 | 时间轴真实比例；两实体/差值；4px 网格、无阴影/JS；可覆盖 `DumbbellTheme`；Noto Sans CJK SC 本地字体 | 颜色+线型双编码；own 为 solid 加粗且最后画；友商轮换 dash；末端数值避让 17px；≤8 点默认显示 marker；纵轴默认从 0 |
| 输出 | Python `build_chart/load_chart/render`；CLI `python -m support.diagram.dumbbell --input … --format html|svg|json`；HTML 为自包含文档，SVG 为单独文本 | 同样 API；CLI `python -m support.diagram.compare_line --input … --format html|svg|json`；默认输出根 `outputs/diagram/charts/` |
| 契约返回 | `status/capability/chart_type/scope/result/artifacts/errors`，派生 `delta_days` | 同上，`chart_type=comparison_line`，`scope` 含 category/series/value_range/own_series |
| 自动化测试 | 14 个测试 + schema 测试；生成 HTML 的 upstream self_check 集成测试 | 22 个测试（契约、样式函数、SVG 文本、CLI）；**没有 self_check 集成测试**；手工运行 upstream self_check 对本例通过 |
| 路由现状 | 已接入 `mashang-diagram` | **未接入**；只在 README/代码/测试里存在 |
| 示例 | `examples/milestone_dumbbell_tesla_huawei.json` | `examples/comparison_line_ls8neo.json` |

`support/diagram/tests` 在本审计中运行 **55 passed**（collect：compare_line 22、dumbbell 14、schemas 19）。这是仓内既有测试数，不是本次新增。`compare_line` 示例另用 `.opencode/skills/diagram-design/scripts/self_check.py` 手工验证，返回 `OK`。

### 2.2 共享主题与渲染方式

- `support/diagram/theme.py`：`DumbbellTheme` 是普通可覆盖 dataclass；默认 `paper #FFFFFF`、`ink #174A7C`、`ink_strong #06213D`、`accent #D79A36`、白底蓝色系 + raccoon 金色系；字体是本地 `"Noto Sans CJK SC", sans-serif`。
- 两个 renderer 都是**纯函数、确定性字符串拼接、无 JavaScript、无外部图片**；`render_line.py` 没有网络字体。共享的只是主题字段与静态 SVG 思路，未抽取成公共 SVG primitive 层。
- `Comparison Line` 的 `OWN_STYLE` 与 `PEER_STYLES` 在 `renderers/line.py` 中硬编码颜色（与 Plotly palette 有一致的品牌色）；传入的 theme 覆盖背景/文字/网格等，但 own/peer 线色不会跟随主题自动变化，可由单条 series 的 `color/dash` 覆盖。
- 两个 CLI **只输出 HTML/SVG/JSON，不输出 PNG**；CLI 本身也不自动运行 upstream self_check。输出 PNG 是外部手工步骤。

### 2.3 复用的上游自检

- 自检脚本：`diagram-design/scripts/self_check.py`，无第三方依赖。检查 accessible SVG（role/title/desc/前缀 id）、单文件安全（禁外部资源/可执行属性/非规范 script）、motion 合同等。
- `support/diagram/tests/test_dumbbell.py` 把生成 HTML 传给 self_check；Comparison Line 没有这个集成测试。
- 自检**不是像素级/布局验收**：不验证业务数字、标签重叠、文本截断、字体渲染。基线自己做了 `read_image` 视觉复核并改了两次布局。
- upstream SKILL 提到的 `verify-geometry.py` 位于 upstream **仓库根** `scripts/`，未随 skill 的 `scripts/` 安装。基线 S26/S27 只在 skill 目录找，没找到。后续要有明确的几何校验入口或明确边界，不能靠 Agent 猜路径。

## 3. 外部 `diagram-design` 的实际消费路径

### 3.1 路径解析

| 入口 | 实际目标 | 可发现性 |
|---|---|---|
| `.opencode/skills/diagram-design` | `../../../diagram-design/skills/diagram-design`（外部 checkout） | OpenCode 可见；登记在 registry 的 `external_exceptions` |
| `~/.agents/skills/diagram-design` | 同一个外部 checkout 的 `skills/diagram-design` | **全局可发现**；原始 Session 的 skill 列表包含 `diagram-design`，`skill` 工具加载的 base dir 是 `~/.agents/...` |
| `.dsh/skills` | 只有项目 canonical skills 的投影；**没有 diagram-design** | 但 DSH agent 仍能通过全局 `~/.agents` 调用它 |

原始 Session 的实际读写路径是 `~/.agents/skills/diagram-design`：S17/S20/S21/S36 等读取该目录的 references/scripts；项目 `.opencode` symlink 与它指向同一物理目录、SKILL.md SHA-256 相同（`fdc1b5be…`），所以不是两份不同实现，但**发现和消费入口是两份**。

### 3.2 资产规模

- 40 个 `references/type-*.md` 视觉类型规范：architecture、bar、data-flow、db-schema、dependency、deployment、dp-integration、dp-security-matrix、er、fishbone、flowchart、gantt、high-level、it-state、journey、kanban、layers、line、loop、medallion、nested、org-chart、polar、process、pyramid、quadrant、radar、sankey、scatter、sequence、state、story-map、swimlane、timeline、tree、treemap、uml-class、venn、wardley、waterfall。
- 162 个 `assets/` 资源、4 个脚本：`self_check.py`、`mermaid_extract.py`、`drawio_extract.py`、`excalidraw_extract.py`；另有多份非 type 的通用 rule/reference。
- 这些是**规范/示例/检查器**，不是支持这些类型的确定性 Python 渲染 API。`bar` 只有 `type-bar.md` 设计规范与示例，没有 `render(bar_payload) → file`。

### 3.3 主题与运行依赖

- 本项目的 `mashang-research` profile 是 upstream 默认视觉系统 + 本地 Noto Sans CJK SC 字体；`paper #f5f5f5`、`ink #2d3142`、`accent #eb6c36` 与 `support/diagram` 的默认 `#FFFFFF/#174A7C/#D79A36` **不是同一组主题 token**。
- 基线最终 HTML 使用 upstream 主题（`PAPER #f5f5f5`、`INK #2d3142`、`ACCENT #eb6c36`），因为路由到了 upstream bar；它没有复用 support/diagram 的 theme。
- upstream `references/export.md` 的 PNG 流程依赖 Playwright + Chromium，默认 `p.chromium.launch()`；对“没有浏览器”只给安装提示，未定义机器可读失败码。**本仓库 `pyproject.toml`/`uv.lock` 没有声明 `playwright`**；当前 `.venv` 的 1.60.0 是环境遗留。Playwright 的默认 headless-shell/Chromium 在本机均启动失败，最终改用 `/Applications/Google Chrome.app/...` 才成功。
- upstream 的 `self_check.py` 无第三方依赖；字体和浏览器是运行时资产，不是 skill 包的一部分。

## 4. `support/reports` 与 Plotly

| 资产 | 作用 | 契约/入口 | 校验/测试 | 结论 |
|---|---|---|---|---|
| `support/reports/render_html_report.py` | Result Contract → Raccoon Research 品牌 HTML（KPI、表格、摘要、data scope）；错误 contract 直接拒绝 | `--input`/stdin → `--output`/默认；Jinja2 模板；`render_report(...)` | 本仓库测试目录未发现直接引用；无图表 slot | **Reuse** 作为报告壳；不作为图表引擎 |
| `support/reports/templates/*` | `report_generic/base/plain` + 5 个专题模板，共 8 个 HTML + CSS；有 `.chart-box` 样式但无实际 `<svg>/<canvas>/plotly` 注入 | Jinja2 | 未发现直接图表测试 | 暂不把新图表绑进模板 |
| `support/reports/plotly_theme.py` | 颜色（own/event/competitor/positive…）、背景、轴网格、零线、双轴零线对齐工具 | Python 函数，由调用方创建 Plotly figure 再 `apply_zh_theme(fig)` | 无独立测试；多个 research script 直接 import | **Reuse** existing study scripts；不作为标准结果契约/新图表管线 |
| `pyproject.toml` | plotly/kaleido/matplotlib/pillow 已声明；**playwright 未声明** | — | — | 标准渲染器若用浏览器需补依赖与 lock |

`support/reports` 的成功路径直接消费 `scope/result`，它的品牌色 `#174A7C/#D79A36/...` 与 `support/diagram` theme 接近，但与 upstream `diagram-design` 默认主题不同。图表主题的“哪个是权威”目前没有统一说明；建议由 `mashang-diagram` 的显式路由决定，而不是让临时脚本自选 token。

## 5. 数据查询、Job 与 Loader 相关资产

### 5.1 `operators/market/automotive_query.py`

- 12 个查询：`market_overview`、`brand_sales`、`brand_breakdown`、`model_sales`、`model_energy_sales`、`model_ranking`、`brand_ranking`、`geo_sales`、`price_segment`、`product_segment`、`sales_trend`、`dataset_status`。
- 六张 Parquet 表；参数白名单 + alias/model suffix resolve + month preflight + required table + `DATASET_BUSY`/数据版本检查；返回统一 Result Contract（`scope/result/artifacts/followup_context/warnings/errors`），`duckdb` 只读读 Parquet。
- `brand_breakdown` 的 catalog 定义只有 `dimensions: ["model"]`；`_effective_dimensions` 对一个 `--dimension` 采用“替换默认维度”的单值逻辑，**不能同时保留 model 并加入 fuel_type**。因此“品牌 × 车型 × 动力”这一通用拆分不是现有 query contract 能直接表达的；基线手动读 Parquet 是 capability gap 的补偿。
- 回归：operator 单测 7 个（`unittest`），Jobs 测试 4 个；`jobs/tests/test_automotive_sales.py` 还验证参数不能选择数据源。

### 5.2 `jobs/automotive_sales.py` 与 `jobs/cli.py`

- 固定、只读的 `auto-*` 入口；根据 catalog 校验字段，`--job-param request=<JSON>`，包装结果为 `job_id/module/status/returncode/command/.../summary_json`。`jobs.cli` 的 `--format json` 是外层执行记录，业务 Result Contract 在内层 `summary_json`。
- **没有图表参数或图表输出路径**；这是合理边界（Job 负责数据，图表由上层能力消费）。
- 错误 `returncode=1`/`status=error`；调用方必须检查外层和 `summary_json.status`。基线 S05 的 `'{}'` 错误就在 wrapper 层被捕获，没有被当成业务成功。

### 5.3 `data/loaders/market.py` vs `data/loaders/tp_and_mix_ways_loader.py`

- `market.py`：只在 service-local 模式读取固定 TP&MIX registry，检查 `build_status`、grain、文件指纹（dev/ino/size/mtime/ctime），查询前后重新校验，更新锁依赖 `dataset_registry.json`；这是 Query engine 的版本门禁。
- `tp_and_mix_ways_loader.py`：**旧的 pandas/duckdb 直接加载辅助**：读 registry 后直接 `pd.read_parquet`；不检查 build_status/grain/指纹/更新锁，也没有 Result Contract。基线自写图表脚本直接 import 它（S35），所以绕过了 `market.py` 的版本/质量门禁。后续 Result Contract → 图表的消费不能走这个 loader。

## 6. 已有 Eval 体系

| 资产 | 现状 | 对 Agent Efficiency 的可复用部分 | 缺口 |
|---|---|---|---|
| `eval/run_eval.py` | 聚合 parser/followup/numeric/reference/smoke/contract; `--suite`, `--output`, JSON 结果；现有多为订单/旧 CLI | case + result JSON 结构、suite 入口、CI-safe 运行方式 | 不记录 DSH Session 的 step/tool/usage/时间；不跑 Agent |
| `eval/run_numeric_eval.py` | 命令输出数值/字段断言 | 可直接复用的 correctness check 形制（`case_id/passed/checks`） | 主要针对 CLI，不是对话/产物质量 |
| `eval/run_followup_eval.py` | context parser/followup case dry-run | case schema 与回合上下文检查 | 非模型执行效率 |
| `eval/cold_start.py` | 对提交的 per-request token list 做冷启动中位数比较 | token 对比的统计思路 | 只接收外部提供的统计，不是 runner |

结论：**优先在现有 `eval` 下加一个可选的 `agent_efficiency` suite / runner 与 JSON Schema**，不要新建平台；但现有套件不能直接测 Session 效率，Phase 1 需要新增薄的 session 事件适配层和本地交付 sink。

## 7. 覆盖缺口与资产分类建议

| 缺口/资产 | 事实 | 建议 | 原因 |
|---|---|---|---|
| `support.diagram.compare_line` | 已实现、22 测试、example、手工 self_check 过；未被 mashang-diagram 路由、registry callable、README consumer 记录消费 | **Reuse + Extend wiring**（Phase 1 第一批） | 不重写实现，只补路由/登记/消费测试即可回收已有能力 |
| `mashang-diagram` route | 只列 Milestone Dumbbell；其他 → upstream 40 类型 | **Extend**：新增 Comparison Line 与项目自有数据条形规范；明确选择优先级 | 修复 capability consumption，不复制 upstream |
| `support.diagram` 的 Dumbbell | 已稳定路由，测试含 self_check | **Reuse** 不动 | 既有能力，避免回归 |
| upstream 40 类型 | 视觉参考/规范/示例，不是 runtime | **Reuse（按需读规范）**；**Defer** 大规模代码化，不做 40 个 renderer | 防止造平行绘图体系 |
| upstream 外部 checkout / 全局链接 | DSH 也发现 `diagram-design`；registry 只记录 opencode exception；版本未锁定 | **Extend record**：登记 DSH 全局例外/实际路径和版本；训练/提示靠路由约束；**不修改 DSH** | 发现入口重复；需要明确解析优先级 |
| `support/reports.render_html_report` | 品牌报告壳，无 chart 集成 | **Reuse** 报告壳；**Defer** 把图表嵌入报告模板 | 本阶段最短路径先产出独立图表；不把模板改动混进数据图表契约 |
| `support/reports.plotly_theme` + Plotly | 只是主题与零散研究脚本；无统一契约/测试 | **Reuse existing scripts**；**Defer** 作为标准管线 | 避免同时维护 Plotly 与静态 SVG 两个标准；保留作为研究工具 |
| `operators/market.brand_breakdown` | 单维 model；没有 model×fuel 的通用参数 | **Extend** 可选 `split_by=fuel_type` + tests + Skill docs | 基线正确性质量（纯电/增程）需要；不写 XPeng 分支 |
| `data/loaders/market.py` | 有版本/质量门禁 | **Reuse** 作为 Query engine 输入 | 不能再使用旧 loader 绕过 |
| `tp_and_mix_ways_loader.py` | 旧直接 pandas 读取，无门禁 | **Defer/暂停新消费**；不要给新图表用 | 直接读底表会重复别名/版本逻辑 |
| 标准 PNG raster + 视觉几何验证 | 无统一入口；Playwright 未声明，浏览器/字体漂移 | **Build** 一个标准 raster helper + 固定 runtime/failure semantics；复用 self_check 与图像复核 | 基线 39–46、50–81 的大量恢复步骤都由此产生 |
| 数据条形图（数值条形/堆叠棒） | upstream 只有 `type-bar.md` 规范，无确定性 renderer；基线手写 SVG | **Build** 一个窄的 `Ranked Bar`（见 04），放 `support/diagram` | 确有重复需求且能直接替代手写；不扩成通用图表平台 |
| Result Contract → chart adapter | 没有；`support.diagram` 需要手写 payload | **Build** 薄的 `support.diagram` adapter（只做选择/字段绑定/校验） | 最短消费路径；禁止读第二份数据源 |
| `eval` | 无 session/token efficiency；有 generic eval 框架 | **Extend** `run_eval.py` + cases/JSON schema；不另起平台 | 复用平台与记录习惯 |

## 8. 最终判断（Reuse / Extend / Build / Defer）

- **Reuse now**：`support.diagram.dumbbell`、`support.diagram.compare_line` 的既有实现与测试、`support.diagram.theme`、upstream `self_check.py` 与规范（按路由按需读）、`support/reports.render_html_report` 报告壳、`operators/market` 查询引擎与 Result Contract、`data/loaders/market.py` 的版本门禁、现有 `eval` 入口。
- **Extend now**：`mashang-diagram` 路由、capability registry/callable/smoke、README 消费记录、`brand_breakdown` 的可选 `split_by=fuel_type`、Skill 的查询文档、现有 eval wrapper/cases。
- **Build narrowly**：一个 Project-owned `Ranked Bar` 数据图表（schema/renderer/CLI/tests/self_check）、薄的 Result Contract adapter、固定 raster runtime 与 typed failure；不新建 Skill、不新建绘图体系、不新建评测平台。
- **Defer**：把 upstream 40 类型全部代码化；Plotly 成为第二条标准管线；大改 `support/reports` 模板/接入图表；通用 dashboard/布局引擎；任何 XPeng 专属报告脚本。

## 9. 复核命令与资产版本

- `support/diagram/tests`: `.venv/bin/python -m pytest support/diagram/tests -q`（55 passed；本审计运行）
- Comparison Line 手工 self_check：示例经 `python -m support.diagram.compare_line --input support/diagram/examples/comparison_line_ls8neo.json --format html --output <tmp>` 输出后，外部 `self_check.py` 返回 OK。
- 基线自有 HTML：`self_check.py workspace/outputs/charts/xpeng_denza_n8_202611_sales.html` 返回 OK。
- 基线自写脚本与产物：`workspace/research_scripts/chart_xpeng_denza_202611.py`（14,567 bytes）、HTML 13,041 bytes、PNG 229,026 bytes；这些是原始 Session 生成的未跟踪文件，不是本审计创建。
- 数据/运行时：Python 3.13.5、macOS 26.7.3 arm64、DSH 0.3.0-rc.3；Playwright 1.60.0、Pillow 12.2.0、Plotly 6.7.0、Kaleido 1.4.0、Jinja2 3.1.6、matplotlib 3.10.9；系统 Google Chrome 159.0.8154.59；本地 Noto Sans CJK SC。Playwright 未在项目依赖中，这一项是本审计发现的缺口而非可复用配置。
