# Agent Efficiency V1 benchmark harness

This is an opt-in layer of the existing `eval/` family, not a second eval platform.

## Files

- `../../cases/agent_efficiency_cases.json` — frozen primary case + different-brand guard case.
- `../../cases/diagram_capability_v1_1_cases.json` — opt-in Diagram Capability Extension V1.1 consumption cases: monthly Trend Line + signed Diverging Bar.
- `../../run_agent_efficiency.py` — one isolated attempt: copy source, run headless DSH, capture Session v4 events, score local delivery, write a record.
- `dsh_benchmark.patch.yml` — benchmark-only DSH profile overlay. It enables the existing DeepSeek account model route for inference, removes web/IM/agent-orchestration tools, and mounts the built-in local `present` tool as the media sink. It does not change the repository or the running web profile.
- `record.schema.v1.json` — JSON Schema for `run.json` records and `$defs.step`.
- `render_runtime.json` (in `support/diagram/`) — pinned Playwright/Chromium/font version used by the product raster capability.

## Protocol essentials

Each run is one **fresh DSH Session**, one new run directory, one exact case prompt. The source tree is copied to a workspace outside the answer repository; previous outputs, benchmark cases, and prior sessions are not copied into it. The copy contains an isolated data clone and a neutral runtime environment; it does not symlink to an answer-bearing repo path.

The runner invokes:

```bash
dsh --profile headless --patch <run-dir>/dsh_benchmark.patch.yml --json \
  --permission-mode workspace-write --approval-policy never "<case prompt>"
```

The local delivery sink is the built-in `present` event plus the final assistant text; no real IM, web, credential, or external-send tool is mounted. **Model inference is the one intentionally allowed external network dependency** (DeepSeek account provider, `https://api.deepseek.com`). The DSH file sandbox does not kernel-restrict shell networking, so the harness additionally records tool/web presence and network-like tool arguments; a 0 count is observed evidence, not a claim of kernel-level egress enforcement.

`quality.verdict=pass` requires exact required facts, required labels, source/provenance, a valid delivered chart artifact (PNG validity and/or HTML `self_check.py`), local text+media delivery, no credential access, no external tool network indicator, and no timeouts. All attempts, including failed ones, stay on disk. Pilot runs are kept separately from the five formal attempts.

## Run one attempt

From the project checkout:

```bash
python eval/run_agent_efficiency.py \
  --case-id xpeng-denza-n8-sales-2026-11-full --arm candidate --attempt 1 \
  --source-root <frozen-code-snapshot> \
  --runtime-venv <neutral-python-runtime> \
  --data-source <read-only-data-snapshot> \
  --run-dir <new-run-directory> --timeout 300
```

Do not reuse a run directory. Use a new target for each attempt.

Use `--cases-file eval/cases/diagram_capability_v1_1_cases.json --case-id <id>` for the V1.1
chart-consumption cases. The evaluated workspace never receives the case files.

## Aggregate through the existing unified eval entry

After the records exist:

```bash
python eval/run_eval.py --suite agent_efficiency \
  --agent-efficiency-records <records-root> --format json
```

This reads `record.v1.json` only; it does not run a model. `agent_efficiency` is deliberately excluded from `--suite all`, `default`, and `ci`.

## Quality rubric vs. prompt

The primary prompt asks for detailed 2026-11 XPeng sales composition, Denza N8 BEV sales and a chart. Its hard facts are the total, all 12 model totals, Denza N8=1,462 (excluding N8L), source/period, and a valid delivered chart. Optional baseline embellishments such as YoY/MoM, drive split, or an explicitly named PNG format are not made mandatory. The guard case explicitly requests a different brand and top-five model×powertrain split; that is where `split_by=fuel_type` and stack-label completeness are graded. PNG and the fixed raster runtime have their own product acceptance tests in `support/diagram/tests/test_raster.py`.

Diagram Capability Extension V1.1 adds two **consumption/quality probes**, not new controlled
efficiency evidence: `diagram-v1-1-trend-line-xpeng-monthly-2025-01-to-2026-11` uses the real
monthly sales contract and checks all 23 observations; `diagram-v1-1-diverging-bar-brand-yoy-2026-11`
uses the explicit example Result Contract and checks positive, negative, and zero percentages.
The existing `Efficient=Yes` evidence remains scoped to the Agent Execution Efficiency V1
Ranked Bar flow and must not be extrapolated to the new chart types.
