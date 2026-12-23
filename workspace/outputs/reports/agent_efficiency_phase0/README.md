# Agent Execution Efficiency Optimization V1 — Phase 0

> 审计日期：2026-12-17 · 只读研究与方案 · 未修改生产代码、未刷新数据、未外部发送、未提交/推送

## 先看结论

- 原始 Session 的 **182.3 s / 49 Steps 可以复现**，但它只到 S49 的正文 `im_reply` 确认；**完整 turn 是 278.414 s / 87 Model Steps / 86 Tool Calls**。
- 正文之后又用了 38 Steps、约 96 s、6,929,463 tokens（含 cache read），占全 turn 的 43.7% Steps、34.5% 时间、55.3% tokens。原因是 3 次 `im_send_file` + 2 次 `im_reply` 媒体发送失败后，临时读取本地凭证、直调 Lark API 完成发送。
- 全 turn total tokens 12,520,794（output 59,859；cache read 12,368,128）。按审计判断：51 个可避免步骤、10 个重复步骤、19 个可转确定性能力的步骤、10 个失败步骤（集合有重叠）。
- **最关键的现有能力缺口**：`support.diagram.compare_line` 已有 22 个测试和示例，但 `mashang-diagram` 路由表、capability registry callable/smoke、README 消费记录都没有它；其他类型一律去 upstream，结果这实现不可达。与此同时 upstream 只有 40 类视觉规范/示例，并没有可编程的数据图表渲染器。
- **基线图表不是复用既有能力**：`workspace/research_scripts/chart_xpeng_denza_202611.py` 是原始 Session 生成的未跟踪一次性脚本，含 XPeng 专属常量、直接读 Parquet、手写 SVG 和浏览器路径；旧 `tp_and_mix_ways_loader.py` 也不具备 `market.py` 的版本门禁。
- 渲染环境没有固定：`playwright` 1.60.0 未出现在 `pyproject.toml`/`uv.lock`；基线先遇默认 Chromium 缺失，后改用系统 Google Chrome。仓库不应复现这种漂移。
- 建议 Phase 1 最小范围：**修 Comparison Line 消费 → 给 `brand_breakdown` 加通用 `split_by=fuel_type` → 建一个窄的 Ranked Bar 和 Result Contract adapter → 固定 raster/失败语义 → 用现有 eval 框架做 5 次 benchmark**。不把 40 个 upstream 类型代码化，不写 XPeng 专属生产脚本，不新建 Skill/绘图平台/评测平台。

## 四份交付

| 文件 | 内容 |
|---|---|
| [01_session_execution_audit.md](01_session_execution_audit.md) | 逐 Step 审计：事件时间、耗时、usage、工具参数摘要、9 类分类、必要/重复/确定性候选/失败标记；正文、本地文件、媒体、turn 的时间边界；异常根因与治理风险 |
| [02_diagram_capability_audit.md](02_diagram_capability_audit.md) | `support/diagram` 两类型、主题/契约/校验/测试覆盖，upstream 40 类与实际消费路径，support/reports，operators/jobs/loaders，eval；Reuse / Extend / Build / Defer |
| [03_agent_efficiency_benchmark_v1.md](03_agent_efficiency_benchmark_v1.md) | 冻结 case、协议、指标定义、质量硬门禁、机器记录格式、现有 eval 挂接、建议的效率验收门槛 |
| [04_implementation_proposal.md](04_implementation_proposal.md) | 必须修复的问题、最短 Result Contract→图表路径、固定渲染环境/失败语义、文件级改动计划与分批验收标准 |

## 机器可读基线

- [baseline_session_summary.v1.json](baseline_session_summary.v1.json)：汇总、阶段、分类、里程碑、模型/数据版本、限制和治理观察。
- [baseline_session_steps.v1.jsonl](baseline_session_steps.v1.jsonl)：87 行逐 Step；已脱敏聊天 ID、消息/正文内容和凭证；保留 usage、事件 seq、参数摘要与 SHA-256、分类与标记。
- [benchmark_case.v1.json](benchmark_case.v1.json)：原始 Prompt、预期事实、容差、数据/模型/执行配置、artifact 与质量门禁。
- [benchmark_record.schema.v1.json](benchmark_record.schema.v1.json)：Phase 1 run 记录的 JSON Schema（顶层记录 + step 行定义）。
- [manifest.v1.json](manifest.v1.json)：Phase 0 文件清单与 SHA-256（含冻结 case 的当前 hash）。

## 复核约束与源证据

- 只统计 turn 9（seq 398–969，572 events）；turn 9 事件窗口 SHA-256：`9645e82d03bb8ecb3c4cef6f001fa46107e2df5ea1e175a7821c1c782d894b9f`。
- 原始数据版本：TP&MIX-ways registry build `2026-12-17T12:19:37.739632`，registry SHA-256 `f520b67f…af71b2`；`model_monthly.parquet` SHA-256 `8d075e1c…ae94`。业务事实已用只读 Parquet 独立复核（总量 45,865；N8 BEV 1,462；不含 N8L），没有刷新数据。
- 该基线是同一 Session 的 turn 9，存在此前上下文（`resumed_session`），不是 cold start；正式 Benchmark 必须用新 Session、同协议 control。
- 原始事件显示 S77–S83 查/用了本地 Lark 凭证并直调平台 API。本审计只记录该事实，**未复现、也不会在 Benchmark 中重放**。
- 审计没有修改任何生产代码；`workspace/outputs/reports/agent_efficiency_phase0/` 是新的研究交付目录。原 Session 生成的 `workspace/research_scripts/chart_xpeng_denza_202611.py` 与图表文件是本审计开始前已有的未跟踪产物，未动。
