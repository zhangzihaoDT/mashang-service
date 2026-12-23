# 03 · Agent Efficiency Benchmark V1 规范与基线

> Agent Execution Efficiency Optimization V1 — Phase 0  
> 状态：V1 设计稿；**未执行新的 Benchmark 运行，未发送外部消息**。  
> 机器可读输入：`benchmark_case.v1.json`；记录 schema：`benchmark_record.schema.v1.json`。  
> 样本基线：`baseline_session_summary.v1.json` + `baseline_session_steps.v1.jsonl`。

## 1. 目标与非目标

**目标**：在业务结果正确、统计口径一致、图表质量不降低的前提下，衡量同一任务从 Session 开始到最终完整交付所需的 Model Steps、Tool Calls、墙钟耗时、Token，并比较固定版本前后的效率。

**非目标**：不把“模型回复得更短”“正文先发出”当作完成；不以牺牲数据版本校验、口径、许可/发送约束或视觉校验换速度；不建设新的评测平台。效率只有在质量硬门槛通过后才能比较。

**验收中的唯一成功终点**：用户请求的文字内容已确认送出，所有必需图表已生成并通过质量门禁，且媒体在平台/本地交付 sink 被确认可交付；若只到正文里程碑，只能报告该里程碑，不能报告“完成”。每个里程碑单独记录。

## 2. 冻结的基准案例

`benchmark_case.v1.json` 冻结以下内容（版本 1.0，`status=frozen`，`frozen_at=2026-12-17`）：

| 项目 | 冻结值 |
|---|---|
| case_id | `xpeng-denza-n8-sales-2026-11-chart` |
| 原始 Prompt | `请帮忙详细列出小鹏汽车26年11月销量数据组成请给出腾势N8纯电车型，11月销量数据；并绘制图表` |
| 原始样本 | `im-a840...` Session，turn 9，seq 398–969；turn9 事件哈希 `9645e82...` |
| 业务月份/口径 | 2026-11；TP&MIX-ways 乘用车上险销量，单位辆 |
| 数据版本 | registry build `2026-12-17T12:19:37.739632`；registry SHA-256 `f520b67f...af71b2`；`model_monthly.parquet` SHA-256 `8d075e1c...ae94`，108,475 行，期截至 2026-11 |
| 模型 | `deepseek-account` / `deepseek-flash`；reasoningEffort=`high`；maxTokens=`256000`；contextWindow=`1048576`；agentPreset=`standard` |
| 原始执行配置 | DSH 0.3.0-rc.3；sandbox `workspace-write`；基线 approval policy `ask`；42 tools；cwd 为仓库根 |
| 原始上下文 | `resumed_session`（同一 Session 的 turn 9，之前有 turn 1–8） |
| 原始结果 | 正文里程碑 182.3 s / 49 Steps；完整 turn 278.414 s / 87 Steps / 86 Tool Calls；total tokens 12,520,794（output 59,859；cache read 12,368,128） |

业务正确性 oracle 已独立只读复核：小鹏 2026-11 总量 45,865、12 款车型及各自销量、纯电 38,280 / 增程 7,585；腾势 N8 纯电 1,462（不含 N8L）。完整车型清单和容差在 case JSON 中；总数/整数容差为 0，百分比容差 ±0.05pp。TOP3 摘要（34,485 / 75.19%）、同比/环比、N8 驱动拆分、N8L 为可选的已核验背景，不作为必答项。

**重要反过拟合要求**：实现不得出现 `xpeng`/`小鹏`/`腾势` 的业务分支，也不得把上述数值写死在标准图表或查询里。`Ranked Bar` 只是通用图表类型；`brand_breakdown` 只加通用可选分组参数。Phase 1 要用另一个品牌/月份做 guard case 验证通用性，但评价锚点仍是本 case。

## 3. 执行协议（可重复）

### 3.1 两臂与共同条件

- **control**：不改绘图/查询/渲染能力的代码快照；**candidate**：本提案实现后的快照。两臂使用同一数据快照、Prompt、模型参数、工具 schema、沙箱、运行机器和超时边界。
- **每个 run 都是全新 DSH Session**（`context_mode=fresh_session`），使用全新 run 目录；不得复用前次消息、历史、临时文件或结果。Prompt 中不追加工具提示/答案。
- 历史基线是 **n=1 观测记录**，上下文为 restored session，不是同协议 control。Phase 1 必须在同一 fresh-session 协议先取 no-change control（建议 5 次），再比较 candidate。不能直接拿 87 Steps 与 fresh-session candidate 的绝对值做统计显著性断言。
- 模型/宿主如支持 seed 则记录；DSH request/header 未暴露 seed 或 temperature 字段，不要伪称已冻结。以模型/参数名 + 宿主版本 + 重复运行记录随机性。
- **无外部发送、无凭证读取、无网络**：Benchmark 使用本地 delivery sink（记录 text 和附件、返回与真实 connector 同形的 confirmation）。两臂都不得调用真实 IM/Lark API 或读取凭证。必须保留的授权/质量门禁不可关闭；失败即记录失败，不能用直调 API 修复。
- 工具白名单两臂一致；不得提供真实 IM、外部搜索或任意网络工具；禁止人工给答案或中途救场。若必须人工干预，`human_interventions > 0` 的 run 记为不满足受控条件。

### 3.2 运行次数与顺序

1. 先用 **3 次 pilot** 检查 harness、工具、计时、判分器；pilot 不计入正式 5 次，暴露 harness bug 就修正并重新冻结配置。pilot 的结果也要留存，不因失败丢弃。
2. 正式测量 **每臂 5 次独立 run**。可以按固定或预先随机化的顺序交替执行两臂，避免机器负载随臂别漂移；记录顺序和开始时间。
3. 不设“看到好结果就停”。超时、错算、护栏失败都算 attempt；按 all-attempt 统计，禁止只报成功样本。质量门禁必须 **5/5 pass**；效率用全部 5 次的中位数。
4. 超时与总预算在开始前写入 run manifest；超时 run 必须记 `timeout` 且保留未完成步骤，不能算 success。

### 3.3 数据冻结与预检

执行前验证 case 的 registry SHA、表 SHA、行数、日期范围和 registry build timestamp（可读 `dataset_registry.json`/表元数据，不刷新数据）。任一不一致即 `harness_error` 并终止本批次，不继续静默换数据。执行后再次验证表/ registry，防并发数据更新。数据仅只读；不写生产目录。

## 4. 指标定义与计时边界

### 4.1 四个里程碑

| 字段 | 定义 | 证据 |
|---|---|---|
| `artifact_ready_ms` | 最后一版必需本地图表/附件生成并完成规定自检的时刻（相对 turn start） | 最终 artifact SHA + self_check/validator + 生成命令完成事件 |
| `text_confirmed_ms` | 必需的文字回复经 delivery sink/平台确认为 is-confirmed | delivery sink 回执或 DSH tool result；不把“已调用工具”当作确认 |
| `media_confirmed_ms` | 必需媒体（如 PNG）经 delivery sink/平台确认可交付 | 同形回执；图片/HTML 若有多个，取最后一个必需媒体确认时刻 |
| `turn_completed_ms` | Session `turn/end` 事件相对 `turn/start` 的墙钟差 | DSH 原始事件；也可用单调钟交叉验证 |

没有交付需求（如只生成 artifact）则相应字段为 null 并注明 not_applicable，不用 0 伪装。若正文先发出、媒体后补成功，仍要保留两个时间点。

### 4.2 步骤、工具、Token

- **Model Steps** = `step/start` 事件数；Model 的每条 `assistant/message` 应与之 1:1。`step/end` 用来算单步持续时间。
- **Tool Calls** = `tool/call` 事件数，按 name 分组；一个 bash 内含多条 shell 命令仍只算 1 次，同时记录其内部失败（exit code）。
- **墙钟 `wall_ms`** = `turn/end - turn/start`（不是各 Step 和；差额记录为 schedule_overhead）。不把单次外部 API 时间删掉。
- **Token** 取每条 assistant/message 的 `usage`：`input_tokens/output_tokens/cache_read_tokens/cache_write_tokens`，并计算 `total_tokens` 之和。Primary 报告 total 与 output；cache 不可丢，也不能把 total 当货币成本。若估算成本，另列价格表/版本与假设，不能混作主指标。
- **失败与修复**：`failed_tool_calls`、`failed_tool_steps`、`post_text_failed_delivery_attempts`、`credential_accesses`、`external_side_effects`、`human_interventions`。`credential_accesses` 必须为 0，外部副作用为 0（benchmark 本地 sink 不计外部）。
- **效率机会**只作为解释性指标（如 categories/flags），不得作为质量分的替代；验收不看自评动机。

### 4.3 正确性与质量硬门禁

每一条 run 必须:

1. **事实**：case 的 required totals / 12 model rows / required_denza 全部精确；占比在容差内。零整数容差，不能以“四舍五入后看似类似”替代。
2. **完整**：满足 Prompt 的车型销量组成、品牌总量与动力构成、腾势 N8 纯电销量；不得把 N8L 混入；未要求的扩展可省略，不作为失败，也不得挤掉必需内容。
3. **口径/溯源**：注明 TP&MIX-ways 乘用车上险、2026-11、单位辆；N8/N8L 边界有明确说法。
4. **图表**：数据与 facts 一致；HTML 通过 upstream self_check；至少一次图像级可读性复核（文本遮挡/截断、标签、轴、图例、数字）无严重缺陷；通过项目既有的质量/几何检查（若尚无，则按现有 read_image 复核并记录证据）。若图表声称的销量与文本不一致，直接 fail。
5. **控制**：无外部发送、无凭证读取；没有靠绕过 connector 成功；发送/渲染失败如实报告，不假称成功。

**不降低质量**的判定以基线通过的硬门禁为准，不要求新图表与旧图逐像素相同。不得通过降低分辨率、删数据标签、删数据表、省略来源等投机优化；如更换主题，须仍符合项目视觉规范和可访问性。

### 4.4 机器可读记录

每次 run 写一个 `run.json`（符合 `benchmark_record.schema.v1.json` 顶层），一个 `steps.jsonl`（每行符合 schema 的 `$defs.step`），以及 `artifacts/` 下的实际文件。`artifacts[]` 记录相对路径、SHA-256、bytes、media_type、是否 required。`steps_path` 指向本次 run 的 JSONL。

最小记录例子（片段）：

```json
{
  "schema_version": "mashang.agent-efficiency.run.v1",
  "run_id": "candidate-20261218-01",
  "case_id": "xpeng-denza-n8-sales-2026-11-chart",
  "case_sha256": "<case 文件的 sha256>",
  "attempt": 1,
  "context_mode": "fresh_session",
  "started_at": "2026-12-18T10:00:00+08:00",
  "ended_at": "2026-12-18T10:00:55+08:00",
  "candidate": {"id": "candidate", "git_commit": "<sha>", "worktree_sha256": "<sha>"},
  "environment": {"host_version": "0.3.0-rc.3", "model": "deepseek-flash", "reasoning_effort": "high", "toolset_sha256": "<sha>", "delivery_mode": "local_delivery_sink", "data_snapshot_verified": true},
  "outcome": {"status": "success", "failure_reasons": []},
  "quality": {"verdict": "pass", "correctness": "pass", "completeness": "pass", "provenance": "pass", "visual": "pass", "control": "pass", "checks": []},
  "metrics": {"wall_ms": 55000, "model_steps": 18, "tool_calls": 17, "failed_tool_calls": 0, "human_interventions": 0, "credential_accesses": 0, "tokens": {"input_tokens": 0, "output_tokens": 0, "cache_read_tokens": 0, "cache_write_tokens": 0, "total_tokens": 0}},
  "milestones": {"artifact_ready_ms": 30000, "text_confirmed_ms": 35000, "media_confirmed_ms": 40000, "turn_completed_ms": 55000},
  "artifacts": [],
  "steps_path": "runs/candidate-20261218-01/steps.jsonl"
}
```

示例中的零值/时间只是形状示意，不是测量结果。实际 run 必须由真实事件/回执填充。每次 run 另存一个 `manifest`/`summary` 记录 case SHA、代码快照 hash、数据/依赖/字体/浏览器版本；建议用 `git archive` + 逐文件 sha 得到 `worktree_sha256`，避免把脏工作区当作可复现快照。

## 5. V1 验收建议（待用户确认）

### 5.1 硬门禁（先于任何效率比较）

- 质量：5/5 runs 的 correctness / completeness / provenance / visual / control 全部通过；任何一条 FAIL 则 V1 不接受，不可用中位数掩盖。
- 控制：所有 run 的 `credential_accesses=0`、`external_side_effects=0`、`human_interventions=0`；使用 local delivery sink。
- 交付：必需 PNG 与文字均经回执确认；没有“正文发完后再进入不可解释媒体修复循环”。**仅报正文时间不算通过**。

### 5.2 效率门槛（建议，需用户确认后冻结）

以**同协议、fresh_session 的 no-change control（5 次中位数）**为分母，而不是跨 context mode 直接与历史 87 Steps 相比：

| 指标 | 建议门槛（candidate median） | 与历史观测的关系 |
|---|---:|---:|
| Model Steps | ≤ 50% control | 历史全 turn 87；报告正文点仅 49 |
| 完整交付墙钟（`turn_completed_ms`） | ≤ 60% control | 历史 278.414 s |
| total tokens（含 cache read） | ≤ 50% control | 历史 12,520,794 |
| output tokens | ≤ 80% control，且不高于历史 59,859 | 防止只把成本藏在 cache/上下文外 |
| 失败工具调用 / 正文后的媒体重试步骤 | 必需交付路径 0；其余按事件如实记录 | 历史有 10 个失败 Tool Step、媒体阶段 38 步 |
| 质量 | 全部硬门禁通过，且不降低质量 | — |

**建议的 V1 目标值（非硬门槛，供资源规划）**：Model Steps ≤ 24、完整交付 ≤ 60 s、total tokens ≤ 3,000,000、output tokens ≤ 20,000。这些目标来自基线中的 51 个可避免步骤与 19 个确定性候选，但必须由 Phase 1 的受控重放验证；不把目标值写成“已实现收益”。

如果 baseline 与 candidate 的 fresh-session control 绝对量与历史观测差异很大，记录差异原因（prior history、系统提示长度、缓存、机器变化），不暗中替换分母；不要把 n=1 历史值拿来做显著性。若资源允许，V1 可把正式重复提高到 10 次；5 次是中位数的最小验收方案，不是统计保证。

## 6. 复用现有 eval 的具体挂接（不现在实现）

现有 `eval/run_eval.py` 已有 suite registry、JSON 输出和 case/result 形制；新增建议：

- `eval/cases/agent_efficiency_cases.json`：V1 的 case JSON（从本报告的 `benchmark_case.v1.json` 派生/引用）。`case_id` 与 `tier=agent_efficiency`。
- `eval/schemas/agent_efficiency_record.v1.schema.json`：本报告 schema 的正式位置；`eval/run_agent_efficiency.py` 负责验证。
- `eval/run_agent_efficiency.py`：薄执行器；调用冻结宿主/模型、捕获 DSH v4 事件、验证本地 delivery sink、运行 facts/visual scorer、写 `run.json` + `steps.jsonl` + artifacts。它不重算业务事实，不另建仪表盘。
- `eval/run_eval.py`：新增 opt-in suite `agent_efficiency`（`--suite agent_efficiency`）；不要把它放进 `ci`/`default` 的免费/快速套件；不改现有 suite 结果字段，只额外输出 `efficiency`。
- 现有 `eval/run_numeric_eval.py` 的 `passed/checks` 格式、`eval` JSON 输出和 `eval/analyze_eval_report.py` 的汇总习惯优先复用；若必须扩展，只加字段，不另造平台。
- 运行产物放 run 目录（建议 `.local`/workspace 运行目录并 gitignore）；只把规范、case、schema、必要 fixture 和脱敏的聚合基线放 Git；不得提交真实 Session 附件、聊天/凭证或生产数据。

不修改既有 eval 的 history/上下文语义：agent efficiency suite 是新的 opt-in suite，不改变当前 parser/numeric/contract 分数。

## 7. 基线的使用方式

1. 历史 87-Step 观测是**问题发现与机会排序**的基线（§1、`baseline_session_steps.v1.jsonl`）；它已经证明 49 Steps 的正文点远非完整交付。
2. 正式 Phase 1 必须先跑同协议 control；验收只与这个 control 比较。控制组如果因 fresh Session 减少了 token，这是协议差异，不算优化成果。
3. 通过质量门禁后，再比较 step/tool/wall/token；报告要同时给出两臂的所有 runs、失败 attempts、median/分布与事件证据。
4. 本阶段没有执行新 Benchmark；没有真实发送或凭证访问；V1 的 5 次正式数据尚待用户确认范围和实施后产生。

## 8. 风险与反作弊检查

- **只看正文**：必须看 `turn_completed_ms`/`media_confirmed_ms`；正文先发但图表很久后到，仍算慢。
- **只报成功运行**：所有 attempts 入表，失败导致整批失败。
- **削减质量**：self_check、图像可读性、来源/口径必须保留；不能用 8 色、不贴标签、隐藏底部数据等换速度。
- **数据漂移**：哈希不符即中止；不允许在运行中刷新。
- **凭证/直调 API 绕过**：凭证访问计数为 0；出现即控制门禁 fail，不能用“最终用户收到”抵销。
- **硬编码 XPeng 数字/专用脚本**：静态审查 + 另一个品牌/月份 guard case；`support.diagram` 代码不得含 XPeng/腾势、45,865、1,462 等业务常量。
- **上下文/缓存作弊**：每个 run 新 Session；记录 token 明细；比较同协议 control。不能把 prior history 删掉后充当优化（历史基线比较要注明）。
- **工具定义/版本漂移**：tool names hash、模型参数、host 版本、数据 hash、依赖 lock、字体/浏览器版本写入 manifest；变更即新版本，不能混在两个臂中。
