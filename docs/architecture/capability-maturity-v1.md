# Capability Consumption Matrix — 七维成熟度口径

**版本**：v1（2026-12-17）。由 `support/capabilities/registry.json` 驱动的
[Capability Consumption Matrix](capability-consumption-matrix.md) 自本日起使用七个评价维度：

**Implemented · Tested · Discoverable · Configured · Callable · Verified · Efficient**

前六维沿用 2026-12-16 审计基线（[原始六维口径](v3-capability-consumption-audit-2026-12-16.md)）；第七维
**Efficient** 在本版正式纳入。原审计文档保留为历史基线，不追溯改写其六维结论。

## Efficient 的定义

> 在代表性的 Agent 消费链路中，该能力已有**已登记、可复现、质量等价且通过全部验收门槛**的正式效率基准证据。

这不是单函数 benchmark，也不是“代码跑得快”的静态判断。要成为 `Yes`，证据须同时满足：

1. 固定代码快照、数据版本、模型与工具集，使用全新 Session 的 Control / Candidate 对照；
2. Control 与 Candidate 使用同一 prompt-grounded 质量 rubric，双方质量等价且 Candidate 正式运行通过；
3. 达到批准的全部**相对**门槛与**绝对**上限；相对门槛对比质量等价 fresh-session Control，不能用历史 Session 代替；
4. 保留每条尝试（不得只挑成功样本），汇总、schema 与原始记录可追溯；
5. 在 `support/capabilities/registry.json` 的 `efficiency_evidence` 有 `status=passed` 的记录；其
   `summary_path` 指向可读、`acceptance.meets_release_gate=true` 的基准汇总，`protocol_path` 指向协议说明。

**状态**：

- `Yes`：已登记且通过全部门槛的正式证据。
- `Partial`：已登记证据，但未通过全部验收门槛；不构成效率成熟结论。
- `No`：截至当前没有已登记效率证据。**不等于该能力慢或不需要**，只表示未被量测。
- `N/A`：已退休/不能消费的历史行，不参与效率评价。

## 证据边界

当前唯一登记通过证据是 **Agent Execution Efficiency Optimization V1 — Phase 1**，由
`agent-efficiency-v1-phase1-2026-12-17` 登记：

- 覆盖 `automotive-sales-query` 与 `mashang-diagram` 的**联合消费流**：上险数据查询 → Result Contract →
  Ranked Bar 图表 → 本地交付；不是对单个函数或单次调用的延迟基准。
- 主 case 两个 arm 各 5 次全新 Session；Control 5/5、Candidate 5/5、不同品牌 guard Candidate 5/5 通过质量门禁。
- 主 case 中位数（Control → Candidate）：Model Steps 20 → 7（−65.00%）；Tool Calls 31 → 8（−74.19%）；
  完整交付耗时 97.636 s → 18.283 s（−81.27%）；Processed Tokens 1,043,161 → 161,776（−84.49%）；
  Output Tokens 24,814 → 3,117（−87.44%）。全部相对与绝对上限均通过。
- 汇总见 `workspace/outputs/reports/agent_efficiency_phase1/benchmark_summary.v1.json`；
  协议见 `eval/benchmarks/agent_efficiency/README.md`。
- 该证据只归因到上述两个已明确参与联合流程的能力；不外推至其他 Skill、外部 upstream 或未测流程。
  `branded_html_report`、`feishu-notification` 等仍为 `No`（未量测），直到有各自已验收的证据登记。
- **Diagram Capability Extension V1.1（2026-12-17）不新增效率证据。** 新增的 Trend Line 与
  Diverging Bar 仅完成了功能、契约与消费验证，尚未取得受控效率基准；`mashang-diagram` 的
  `Efficient=Yes` 仍只来自 V1 的 Ranked Bar 联合消费流，不得外推到这两个新增图表场景。
  `efficiency_evidence.not_evidence_for_chart_types` 明确记录了 `["trend_line", "diverging_bar"]`。

## 生成规则

- `support/capabilities/project.py` 的 `render_matrix` 从 `efficiency_evidence` 逐 capability 计算 `Efficient`，
  不手填列；`verify` 校验证 evidence 状态、能力引用、路径与汇总验收结果。
- 变更证据后运行 `make capabilities-generate`，再运行 `make capabilities-check` 与 `make verify`。
- 新维度只补评价口径与证据登记，不改变已有六维的生成规则，不新增平行成熟度体系。
