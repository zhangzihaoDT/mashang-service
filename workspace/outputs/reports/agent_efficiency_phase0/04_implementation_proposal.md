# 04 · 最小实施范围与分阶段建设方案

> Agent Execution Efficiency Optimization V1 — Phase 0  
> 本文是实施提案；不修改生产实现。Phase 1 的范围需用户确认后启动。

## 1. 推荐的最小范围（结论）

建议把“真正需要做”的限定在 **五件事**，全部复用现有六类生产资料，不新增 Skill、绘图体系或评测平台：

1. **修能力消费**：把已实现的 `support.diagram.compare_line` 接入 `mashang-diagram` 路由、capability registry、README 与回归测试。
2. **补一个通用数据查询维度**：`brand_breakdown` 可选 `split_by=fuel_type`，返回品牌×车型×动力的 Result Contract；不写任何 XPeng 专属逻辑。
3. **建一个窄的确定性数据条形图**：`Ranked Bar`（排行/构成条形，可堆叠），放在现有 `support/diagram`；只服务“Result Contract 中已有数值”的绘制，不扩成通用图表平台。
4. **建立 Result Contract → 图表 → PNG 的最短消费路径**：薄 adapter 读取 `summary_json`，校验契约和 scope，生成图表、HTML/SVG、固定环境 raster 成 PNG；全程不二次读 Parquet。
5. **固化渲染/失败语义并补 benchmark 入口**：Playwright 与浏览器/字体成为显式、可检查的依赖；本地 delivery sink 下用现有 `eval` 框架跑 5 次对照。

明确**不做**：把 upstream 40 类型代码化；重新实现 Plotly 数据图；新增第二套主题或报告平台；把图表嵌入所有 `support/reports` 模板；写 `小鹏/腾势` 专用脚本；修改 DeepSeek Harness；恢复 Scheduler/DSH-superagent；Phase 0 发送/刷新/读取凭证/提交。

## 2. 必须修复的能力消费问题

### M0 · Comparison Line 路由漏接（最高优先）

**事实**：

- 实现在 `support/diagram/compare_line.py`，22 个测试在 `support/diagram/tests/test_compare_line.py`，示例为 `examples/comparison_line_ls8neo.json`。
- `skills/mashang-diagram/SKILL.md` 的路由表**没有** Comparison Line；其“其他任何类型 → upstream”规则会让任务走到只有视觉规范、没有项目渲染器的 `diagram-design`。
- `support/capabilities/registry.json` 的 `mashang-diagram` 只有 `support/diagram/dumbbell.py` 的 callable / smoke；虽然 `tested` 包含整个 tests 目录，不能替代可调用入口和 smoke。
- `support/diagram/README.md` 的“消费方记录”只有 Milestone Dumbbell。

**需要做**：

- 在 `mashang-diagram` 中增加项目自有类型 **Comparison Line（对比折线图）** 的明确分支和判定规则，放在“其他类型”之前：
  - 多个主体、同一组**有序类别**、同一度量 → `support.diagram.compare_line`；
  - 单条真实时间轴趋势/普通折线 → 仍走上游/对应类型，不误判；
  - 示例输入/输出与 `python -m support.diagram.compare_line --input ... --format html|svg|json`。
- 把 `support/diagram/compare_line.py`、必要的 `renderers/line.py` 入口加入 registry 的 callable 与 smoke；`tested` 可保留现有目录测试，并补路由可发现的验证。
- README 的“消费方记录”补 Comparison Line。`docs/architecture/capability-consumption-matrix.md` 由 `make capabilities-generate` 生成，不手改。
- 补一个路由合同回归测试，防止以后新增类型又把已实现能力漏在路由外；给 `compare_line` 加 self_check 集成测试（现有 Dumbbell 已有）。
- 外部 `diagram-design` 仍是只读 upstream。记录其实际存在两种入口（`.opencode` symlink 与 DSH 全局 `~/.agents` 指向同一 checkout）；更新 registry 的 exception/说明或运行前提，**不修改 DSH 宿主**。路由文本要明确“项目自有类型优先，不可直接进 upstream”。

**验收**：

- 新的 fresh Session 对“对比折线图”请求不再加载/委派 upstream 通用折线；使用 `support.diagram.compare_line`，且得到正确 SVG/HTML。
- `make capabilities-generate && make capabilities-check && make verify-scope && make verify` 通过；registry 中的 callable 与 smoke 实际可执行。
- 既有 Dumbbell 与全部 55 个 diagram 测试不回归。

### M1 · `brand_breakdown` 缺车型×动力通用拆分

**事实**：`brand_breakdown` catalog 的默认 `dimensions` 只有 `model`；`_effective_dimensions` 只能用一个 `--dimension` 替换默认维度。于是小鹏单 Query 得到 12 款总量，却没有每款纯电/增程；基线 S10–S13 直接用 pandas 读底表。

**需要做**（通用能力，不写品牌分支）：

- `data/contracts/query_catalog.json`：为 `brand_breakdown` 声明可选 `split_by`（V1 只接受 `fuel_type`；默认不传，输出形状保持不变）；可新增一个保守的 `allowed_split_by` 字段或等价元数据。
- `operators/market/automotive_query.py`：增加可选 `--split-by`；渲染结果时保留 `model` 并加入 `fuel_type` 的二维分组；仍用既有的 month/alias/preflight/version 校验；无法识别的 split 返回有类型的参数/筛选错误，不静默回退到单维。
- `jobs/automotive_sales.py`：把 `split_by` 加入该 query 的允许字段，验证非空字符串，继续把业务 Result Contract 放 `summary_json`。
- `skills/automotive-sales-query/SKILL.md`：把可选参数、样例、返回列（`model, fuel_type, sales`）写清，并说明 X 品牌/别名由引擎解析。
- 测试：`operators/market/tests/test_automotive_query.py` 增加 split 结果求和、别名、默认契约不变、非法 split；`jobs/tests/test_automotive_sales.py` 增加 wrapper 传递与非法参数。

**验收**：

- 不传 `split_by`：原有结果字段、行数、总量与所有既有测试不变。
- 传 `split_by=fuel_type`：XPeng 2026-11 返回 25 条 `model × fuel_type`，按车型汇总仍为 12 车型/45,865；纯电 38,280、增程 7,585。
- 另一个品牌/月份也能正确求和；实现代码无 XPeng、腾势、45,865、1,462 等常量。
- 数据版本/质量门禁仍由 `data/loaders/market.py` 冻结，新增行不重新读取额外数据源。

### M2 · 缺少“Result Contract → 数据条形图”的标准层

现有 `support/diagram` 的输入是裸 chart payload，不是 Result Contract；已有 `bar` 只在 upstream 视觉规范中，是 Agent 手写 SVG 的指导，不是可重放 renderer。基线于是产生一次性 `chart_xpeng_denza_202611.py`（硬编码月份/品牌/数值、直接读生产 Parquet、复制 upstream token）。

**只建一个窄类型：Ranked Bar / 数据条形图**（名称可按实现约定确定）：

- 输入契约（建议）：`categories`（有序）+ `series[{name, values}]`（至少 1 条；支持一维排行或一维堆叠构成，堆叠每项合计要与总计一致）；`title/subtitle/source_note/unit/value_suffix/decimals`；最多一个重点项（项目自有语义，不写业务品牌）；显示点数遵守既有复杂度预算，超限由 adapter 用通用 `top_n + other` 策略聚合并在脚注列出被聚合项。不是 40 类型框架，不含雷达/热力/仪表盘/任意布局。
- 渲染：复用 `DumbbellTheme` 的风格约定、静态 inline SVG、4px 网格、无 JS/外部图片、可访问 SVG 与本地 Noto 字体；若需要，复用已有 renderer 的公共转义/数值格式 helper，不复制 upstream 代码。
- CLI/API：新建 `support/diagram/bar.py` 遵循 `build_chart/load_chart/render` 与 `--input --format html|svg|json` 的既有形制；输入是标准 bar payload；输出 HTML/SVG/JSON contract。
- 新 `support/diagram/contract_adapter.py`（或同层模块）：
  - 接受 `jobs.cli` 的 `summary_json`（外层 status 与内层 status 均须 success）与一个**显式图表规格**（type=`ranked_bar`、分类字段、值字段、可选系列字段、top_n/标题）。图表类型仍需由 Agent/上层明确选择，adapter 不靠标题猜；
  - 只读取 contract 的 `result.tables` / `scope`；禁止读 Parquet/CSV/生产路径；
  - 校验列、非空、有限数值、合计与行数；复制 `scope` 的 time_window、source、registry/build hash 到图表来源说明；
  - 以确定性方式 pivot、排序、计算 top_n + other；`status=error`/partial 或口径不符即拒绝，不能出图；
  - 返回图表明细 scope 与 artifact 路径，不产生第二套 Result Contract 语义。
- 在 `mashang-diagram` 中把该类型列为项目自有数据图，其他上游类型继续委派；在 registry 登记 callable/smoke/tested；README 补类型和消费记录；补 `test_bar.py`、`test_contract_adapter.py` 与 self_check 集成。
- `support/reports` 暂不嵌入图表；先用独立 PNG/HTML 满足交付，后续再评估模板扩展。

**验收**：

- 从 `auto-brand-breakdown`（带 `split_by=fuel_type`）的 `summary_json` 直接出图，不调用 pandas 读 Parquet、不写专用脚本；结果读取的是契约中的同一数据版本。
- 12 款车型与纯电/增程拆分正确；TOP3/占比标签正确；任何 `other` 聚合都可由脚注复核。
- 同值输入 deterministic 生成同样 SVG/HTML（或对 HTML 作 hash 对比），无业务常量硬编码；另一个品牌/月份可复用。
- self_check、图像级复核、数据正确性断言全部通过；support/diagram 全测试通过。

## 3. 最短消费路径（目标态）

```text
User Prompt
   ↓（模型只选择 query 参数与 chart 类型；不手写数据/几何）
jobs.cli --job auto-brand-breakdown
          request={"brand":"小鹏汽车","month":"2026-11","split_by":"fuel_type"}
   ↓
jobs wrapper: status + summary_json
   ↓ validate both statuses; verify data snapshot
Result Contract（scope / result.tables / provenance）
   ↓ support.diagram.contract_adapter.build_ranked_bar(contract, chart_spec)
Ranked Bar chart payload (validated)
   ↓ support.diagram.bar.render()
self-contained HTML（inline SVG）
   ↓ support.diagram.raster.rasterize()（固定浏览器/字体）
PNG + artifact manifest
   ↓ delivery sink（真实环境才走已授权的 connector）
文字回复 + PNG（+ 可选 HTML/明细表）
```

并行但独立的第二条查询：

```text
auto-model-energy-sales → 腾势 N8 纯电 Result Contract → 文字事实（不强制再画一张图）
```

要点：

- 数据 **只读一次**：查询 engine 是唯一权威。adapter 和 renderer 不得直接读 Parquet、不得重算指标口径。
- 图表类型是显式选择（`ranked_bar` / `comparison_line` / `dumbbell` / upstream refs），不是运行模型自主“边看边画”的临时 HTML。
- 文字回复与图表都可追溯到同一份 Result Contract 的 scope/hash；如两个查询块（XPeng、Denza）拼接，保留各自 scope，不混用总数。
- 输入/输出契约及 artifact manifest 让测试可以逐字段断言，不再检查“模型最后写了什么就信什么”。

## 4. 渲染运行环境与失败语义

**问题证据**：`playwright` 1.60.0 未在 `pyproject.toml`/`uv.lock` 声明；基线 S39/S40 两次启动默认浏览器失败，S42 才指定本机系统 Chrome。不同机器换 Chrome 路径即可改变结果/耗时。上游 export 文档只覆盖“缺 Playwright”的提示，未定义完整失败语义。

**建议**：

1. **声明与锁定依赖**：把 `playwright` 作为显式依赖放进 `pyproject.toml` 并用 `uv lock` 固定版本/ Python wheel；browser 版本通过安装步骤固定并在启动时核对（而不是读取 `/Applications/Google Chrome.app` 路径）。已存在 `pillow`；不再引入 matplotlib/kaleido 作为第二渲染栈。CI 可以不跑浏览器集成，但运行环境 preflight 必须能报出缺失。
2. **字体与浏览器为运行资产**：使用本地 Noto Sans CJK SC；启动前验证字体可解析；禁止远程字体/网络图片。将 Python、Playwright、Chromium revision、字体文件哈希和 HTML/PNG hash 写入 artifact manifest，随 run record 归档。
3. **固定执行协议**：`.venv` 下 `uv sync --frozen`；浏览器安装/缓存由明确的 bootstrap 命令管理；不依赖用户系统 Chrome；CI/运行机相同锁定。若未来支持别的平台，提前声明可接受的 runtime、而不是静默回退。
4. **失败语义（建议错误码）**：
   - `RENDER_INPUT_INVALID`：schema/字段/合计不成立 → 不渲染；
   - `RENDER_RUNTIME_UNAVAILABLE`：import、浏览器或字体预检失败 → 不尝试系统浏览器，不降级为其它渲染器；
   - `RENDER_SELF_CHECK_FAILED`：HTML 未过 self_check/几何与可读性检查；
   - `RENDER_TIMEOUT`：只记录超时，不留“成功”假象；
   - `RENDER_FAILED`：浏览器启动/截图失败，返回已生成的中间证据但不能声称 PNG 完成。
   错误同时用非零退出 + JSON contract（`status=error`, `errors[code]`）；不把 partial 当 success。
5. **原子与可复核**：先写临时文件，验证 PNG 签名、非空、尺寸/通道与 self_check 后再重命名成最终路径；最终文件记录 sha256/size；失败清除或标为 failed artifact，不进入“已交付”状态。
6. **重试与交付**：渲染失败不自动无限重试；最多一次受控的重新启动需在协议中明确，且原失败记录保留。媒体 Connector 失败时保留“正文已确认 / 媒体失败”的双状态，**不读本地凭证、不直调平台 API**；后续由有权限的运维/ Connector 修复和用户单独授权处理，不在 Bench 内绕过。

**验收**：在无预装浏览器/字体的受控环境返回 typed error；在固定 runtime 能成功导出规定 PNG，并且同一输入的 HTML/数据与尺寸一致；不存在系统 Chrome 路径硬编码、凭证访问或无效重试循环。

## 5. 文件级改动计划（进入 Phase 1 后）

> 下面是拟改动文件与目的，不是 Phase 0 已完成的修改。路径均为仓库相对路径。

| 批次 | 文件 | 改动/目的 | 验收重点 |
|---|---|---|---|
| **1A** | `skills/mashang-diagram/SKILL.md` | 在“其他”前加入 Comparison Line 判定与调用；明确项目自有类型优先；后续加 Ranked Bar | 路由文本无歧义；不复制 upstream |
| 1A | `support/diagram/README.md` | 消费方记录补 Comparison Line；补 new types/路由说明 | 文档与 registry 一致 |
| 1A | `support/capabilities/registry.json` | callable/smoke/tested 补 `compare_line.py`；登记 DSH 全局 upstream 例外/运行前提 | `make capabilities-check` 通过；可调用 smoke 可执行 |
| 1A | `support/diagram/tests/test_compare_line.py` | 加 self_check 集成；若需要补路由误判/真实类别轴判断测试 | 55+ tests；HTML self_check OK |
| 1A | 新 `support/diagram/tests/test_routing_contract.py` | 断言项目自有类型在路由文本、registry、callable 中成对存在 | 防止再次“实现但没接” |
| 1A | `docs/architecture/capability-consumption-matrix.md` | 仅通过 `make capabilities-generate` 生成 | 不手改矩阵 |
| **1B** | `data/contracts/query_catalog.json` | `brand_breakdown` 声明可选 `split_by=fuel_type` | 旧默认契约不变 |
| 1B | `operators/market/automotive_query.py` | 支持二维 model×fuel 分组、参数校验、错误码 | 同一粒度和版本门禁；无品牌硬编码 |
| 1B | `jobs/automotive_sales.py` | 允许/校验 split_by，透传内部查询 | wrapper 的 summary_json 正确 |
| 1B | `skills/automotive-sales-query/SKILL.md` | 记录新可选参数、返回列和示例 | Agent 可直接发现并用 |
| 1B | `operators/market/tests/test_automotive_query.py`、`jobs/tests/test_automotive_sales.py` | 新拆分结果/旧结果不变/非法参数/别名 | 新旧契约回归 |
| **1C** | 新 `support/diagram/bar.py`、`renderers/bar.py`、`schemas.py`（追加 Bar 契约） | Ranked Bar 的 build/validate/render/CLI/JSON contract；复用 theme | 同值同 HTML/SVG；无 JS/外部资源；self_check |
| 1C | 新 `support/diagram/contract_adapter.py` | `summary_json` + explicit chart spec → Bar chart payload；scope/provenance；TopN+Other | 不读 Parquet；error/partial 拒绝；通用品牌 |
| 1C | `support/diagram/tests/test_bar.py`、`test_contract_adapter.py` | schema、数值、堆叠、排序/聚合、来源、错误、XPeng 反硬编码 guard | 契约级断言 |
| 1C | `skills/mashang-diagram/SKILL.md`、`support/capabilities/registry.json`、`support/diagram/README.md` | 登记 Ranked Bar 及 callable/smoke/说明 | 入口可用；不破坏 upstream 路由 |
| **1D** | `pyproject.toml`、`uv.lock` | 声明并锁定 Playwright；python/lock 变更审查 | clean 安装可复现 |
| 1D | 新 `support/diagram/raster.py`（+ 运行 manifest/预检） | 固定浏览器/字体/截图、self_check、原子产物、typed errors | 缺浏览器/字体返回错误；不 fallback 系统 Chrome |
| 1D | 新 `support/diagram/tests/test_raster.py` | 成功（可选 CI skip）、缺失依赖、字体缺失、超时、无效 PNG | 失败不伪装成功 |
| **1E** | `eval/cases/agent_efficiency_cases.json`、新 schema、`eval/run_agent_efficiency.py` | V1 可重复 runner + 本 case 与本地 delivery sink | 记录逐 step、usage、milestones、quality、SHA |
| 1E | `eval/run_eval.py`、`eval/run_eval` 相关小修 | 增加 opt-in `agent_efficiency` suite；不改 CI/Core 默认 | 不把昂贵 agent 运行混进 CI |
| 1E | 新的运行记录说明/ignore 文件（按仓库既有惯例） | 输出可归档合规；脱敏；不提交生产数据/Credentials | 记录可复算 |

**不动的文件**：`support/reports/render_html_report.py` 与模板（先保持现状）；`support/reports/plotly_theme.py`；`data/loaders/tp_and_mix_ways_loader.py`（仅停止用它做新图表路径）；任何 DSH 安装目录/Profile 的实际配置（外部原因记入审计/registry exception，不在本仓库修改）；历史 baseline 产出脚本（保留证据，不把它当生产能力）。

## 6. 分批实施顺序与验收门禁

### Phase 1A：消费修复（建议先单独合并/评审）

- 先做 M0（Comparison Line 路由、registry、测试）；这一步不改变 query/render/模型配置，风险最低，直接修复“已实现但未消费”。
- Exit：路由合同测试与 registry check 过；fresh Session 的简单 compare line 请求可走项目实现；不回归 55 tests。

### Phase 1B：数据查询补齐（可与 1A 并行）

- 做 M1；先默认兼容，再加 split；保证所有旧调用与实际结果不变。
- Exit：数值、别名、版本门禁、双 Host 发现均过；新增查询不引入品牌逻辑。

### Phase 1C：标准图表与最短路径（依赖 1A/1B）

- 做 M2；先 Bar schema/renderer，再接 adapter，再在路由/registry 暴露；不要先接报告模板。
- Exit：从 Result Contract 一条路径出 HTML+PNG；正确性/质量门禁、反硬编码 guard 全部通过。

### Phase 1D：渲染环境/失败语义（依赖 1C）

- 做 M3；先 preflight 错误路径，再成功导出；固定 browser/font；把依赖写进锁文件。
- Exit：干净环境可重现渲染；缺依赖报可读错误，不系统 Chrome fallback，不 credential 泄漏。

### Phase 1E：Benchmark 与发布判定（依赖 1A–1D）

- 跑 no-change control + candidate 各 5 次（先 3 次 pilot）；记录所有 attempts；按 03 的硬门禁和相对效率门槛判定。正式记录、归档证据；未达门槛不宣称 V1 完成。
- Exit：所有 correctness/quality/control 门禁通过，效率达到用户确认的相对门槛；产生可复算的 run records，而不是只交付一份图表。

**推荐的确认范围**：先批准 **1A+1B+1C**（把问题真正消掉并接上最短路径），1D 与 1E 作为同一 V1 的后续验收门禁；若希望单一窄 slice 先落地，可把 1A 单独作为第一个可回滚变更。**defer** 的 40 类型代码化、报告模板图表嵌入、Plotly 标准管线不进入本次最小范围。

## 7. 风险、回退与度量

- **路由误判**：新路由只接受明确的类型/数据语义；保留“不确定时先读两类 reference 再选”的规则；为真实时间趋势等负例加测试。若误判，回退到已有 registry 路由文本/旧 upstream，不破坏新 query。
- **查询契约和旧消费者**：split_by 仅作为可选字段；默认不传时保持旧结果；必要时增加新字段/新查询但不改默认语义。出现契约不兼容时先停用 split 并告知，不静默降级。
- **新图表重复 upstream**：范围限于“有结构化数值输入、需要确定性输出和自检”的数据图；schematic/architecture/流程图等继续 upstream 规范。用设计评审确认不重写 upstream 40。
- **Playwright 依赖成本**：仅标准 raster 路径需要；CI 快速套件不依赖浏览器；先做可选集成测试与预检，缺失时的 typed error 不阻塞数据/图表 HTML 生成。
- **绕过授权**：任何发送失败/凭证检测进入控制 FAIL；必须回到已授权 connector 与正常错误处理，不能复制基线的直调 API 做法。
- **可量化的连续观察**：每个 release/实验记录 control 与 candidate 的 steps/tools/wall/token/quality；至少看 5 次全 attempts 与 median；对首次失败案例做 root cause，不以单次最佳运行宣布优化。
