# Capability Consumption Matrix

> 由 `support/capabilities/registry.json` 生成。`Yes` 表示仓内可证明，`Partial` 表示存在条件或未全覆盖；`Verified` 仅指两个宿主独立新 Session 实际发现并完成登记的无副作用调用 smoke，不等于生产业务结果或外部授权。`Efficient` 仅指已登记且通过验收门槛的效率基准证据，不等于没有基准的能力不值得使用；七维定义见 `docs/architecture/capability-maturity-v1.md`。

| Capability | Implemented | Tested | Discoverable | Configured | Callable | Verified | Efficient | Evidence / boundary |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| `automotive-sales-query` | Yes | Yes | OpenCode:Yes; DSH:Yes | Yes | Yes | Yes | Yes | Canonical `skills/automotive-sales-query/SKILL.md`; host links generated from manifest; runtime: none; side effect: read-only; efficiency: agent-efficiency-v1-phase1-2026-12-17 (passed); negative tests: jobs/tests/test_automotive_sales.py::test_input_cannot_select_data_source |
| `branded_html_report` | Yes | No | OpenCode:Yes; DSH:Yes | Yes | Yes | Yes | No | Canonical `skills/branded_html_report/SKILL.md`; host links generated from manifest; runtime: none; side effect: local-output |
| `cpca-market-retail-poster` | Yes | Yes | OpenCode:Yes; DSH:Yes | Partial | Yes | Yes | No | Canonical `skills/cpca-market-retail-poster/SKILL.md`; host links generated from manifest; runtime: opencode.ai Console model access [runtime-only: not checked; authenticated model request is billable/external]; FEISHU_APP_RECIPIENTS_FILE [runtime-only-optional: not checked; notify defaults dry-run and allowlist is local only]; side effect: model-generation-pending-review; optional-notify-default-dry-run |
| `doubao-search` | Yes | Yes | OpenCode:Yes; DSH:Yes | Partial | Yes | Yes | No | Canonical `skills/doubao-search/SKILL.md`; host links generated from manifest; runtime: DOUBAO_SEARCH_GLOBAL_API_KEY [runtime-only: not checked; secret must remain outside Git]; VOLC_SEARCH_BASE_URL [runtime-only: not checked; external endpoint]; side effect: external-read |
| `feishu-notification` | Yes | Yes | OpenCode:Yes; DSH:Yes | Partial | Yes | Yes | No | Canonical `skills/feishu-notification/SKILL.md`; host links generated from manifest; runtime: FEISHU_APP_RECIPIENTS_FILE [runtime-only: local allowlist configured outside Git (self -> open_id); recipient IDs not committed]; FEISHU_APP_ID/FEISHU_APP_SECRET [runtime-only-secret: not read or checked]; FS_WEBHOOK_URL [runtime-only: canonical order-daily report Webhook target; URL and group are operator-configured outside Git and not read or checked]; approved message-send scope [external-admin: not checked; explicit send only]; side effect: external-write-explicit-send; note: Channel routing contract: standard order-daily report stays on feishu_webhook via the canonical observation entrypoint; feishu_app is limited to locally allowlisted ad-hoc messages. Routing guidance is documented; real external sends require separate authorization. |
| `launch-user-profile-insights` | Yes | Yes | OpenCode:Yes; DSH:Yes | Yes | Yes | Yes | No | Canonical `skills/launch-user-profile-insights/SKILL.md`; host links generated from manifest; runtime: none; side effect: read-only |
| `mashang-diagram` | Yes | Yes | OpenCode:Yes; DSH:Yes | Partial | Yes | Yes | Yes | Canonical `skills/mashang-diagram/SKILL.md`; host links generated from manifest; runtime: opencode external diagram-design checkout for non-project-owned types [external-checkout: not checked by CI; local checkout is workstation-dependent]; DSH global diagram-design skill (~/.agents) [runtime-only-external: audited 2026-12-17; same external checkout as the opencode symlink, not controlled by this repository]; Playwright 1.60.0 and bundled Chromium 1223 with Noto Sans CJK SC [pinned-local-runtime: pyproject.toml/uv.lock plus support/diagram/render_runtime.json; browser installation is an explicit setup step, never at render time]; side effect: local-output; efficiency: agent-efficiency-v1-phase1-2026-12-17 (passed) |
| `monthly-market-report` | Yes | Yes | OpenCode:Yes; DSH:Yes | Yes | Yes | Yes | No | Canonical `skills/monthly-market-report/SKILL.md`; host links generated from manifest; runtime: none; side effect: local-output |
| `official_document_render` | Yes | Yes | OpenCode:Yes; DSH:Yes | Partial | Yes | Yes | No | Canonical `skills/official_document_render/SKILL.md`; host links generated from manifest; runtime: system pandoc [runtime-only-optional: not checked; DOCX unavailable without executable]; WeasyPrint/PDF fonts [runtime-only-optional: not checked; PDF depends on platform libraries/fonts]; side effect: local-output; note: Existing smoke script passed locally (HTML/PDF/DOCX), including optional pandoc/WeasyPrint paths present on this workstation. |
| `order-analysis` | Yes | Yes | OpenCode:Yes; DSH:Yes | Yes | Yes | Yes | No | Canonical `skills/order-analysis/SKILL.md`; host links generated from manifest; runtime: none; side effect: read-only; note: Plugin discovery/config/schema/call entry checks only; no direct real-data order result asserted. |
| `vehicle-launch-deep-dive` | Yes | Yes | OpenCode:Yes; DSH:Yes | Yes | Yes | Yes | No | Canonical `skills/vehicle-launch-deep-dive/SKILL.md`; host links generated from manifest; runtime: none; side effect: read-only |
| `refresh-and-analyze` (retired) | Historical | N/A | No | N/A | No | N/A | N/A | Former Superagent refresh_snapshot/Ticket workflow unavailable in V3; not projected. |
| `automotive-order-analysis-plugin` | Yes | Yes | Codex marketplace | Partial | Yes | No | No | Installable via local Codex marketplace; runtime: Codex CLI, authorized local snapshot; no snapshot or credentials bundled. |
| `cpca-poster-opencode-command` | Yes | Yes | OpenCode command | Partial | Yes | Partial | No | OpenCode command contract; commands: .venv/bin/python -B -m jobs.cli --job cpca-market-retail-poster --format json |
| `diagram-design` upstream exception | External | External | opencode only | Partial | Yes | No | No | Read-only upstream Skill consumed by mashang-diagram; not a Canonical Skill in this repository. |
| `connectors` inventory family | Yes | Partial | AGENTS.md, connectors/ | Partial | Partial | No | No | Inventory source `connectors/`; not every entry is individually enrolled or behaviorally verified. |
| `apps-and-make-entrypoints` inventory family | Yes | Partial | apps/README.md, Makefile | Partial | Partial | No | No | Inventory source `apps/`; not every entry is individually enrolled or behaviorally verified. |
| `orders-and-sales-production-entrypoints` production family | Yes | Partial | skills/order-analysis, skills/automotive-sales-query, jobs-list, apps/README.md | Partial | Yes | No | No | All 23 Jobs checked against `jobs/config/jobs_config.json`; broad family still needs per-entry Agent behavioral verification. |

## Inventory counts

- Canonical Skills: 12; active/projectable: 11; retired/unavailable: 1.
- Host projections: `.dsh`: 11 active Skills; `.opencode`: 11 active Skills + 1 explicit upstream exceptions.
- Non-Skill Agent entries: 2; production/inventory families: 3; registered Jobs: 23.
- `Verified=Yes` requires both DSH and OpenCode independent new-Session evidence; `Partial` means one host or no safe callable smoke; `No` means no recorded evidence. It does not prove production data results or external authorization.
- `Efficient=Yes` requires a registered, accepted efficiency benchmark with a quality-equivalent fresh-session control and all approved thresholds met; `Partial` means registered evidence did not pass all gates; `No` means no recorded efficiency evidence (not a claim of slowness); retired rows are `N/A`.

## Efficiency benchmark evidence

- `agent-efficiency-v1-phase1-2026-12-17` / passed / automotive-sales-query, mashang-diagram / 2026-12-17
  - Agent Execution Efficiency Optimization V1 — Phase 1 primary case, quality-equivalent fresh-session control; 5/5 primary + 5/5 guard Candidate quality passes; all approved relative and absolute thresholds met. This is joint-flow evidence, not isolated per-call latency.
  - Summary: `workspace/outputs/reports/agent_efficiency_phase1/benchmark_summary.v1.json`

## Independent verification runs

- `dsh` / `session-4731acfb-e1b0-404d-90e0-fe0de08493f6` / 2026-12-16T15:53:49+08:00 / passed / observed 11; safe callable 11.
  - Fresh DSH headless Session (workspace-write, no writes observed). Discovered 11 active Skills including monthly-market-report; refresh-and-analyze absent. All 13 registered smoke commands exited 0; no .env/credential reads or external side effects.
- `opencode` / `ses_d822881ecffeYeXLvcU0pvRBub` / 2026-12-16T15:53:26+08:00 / passed / observed 12; safe callable 1.
  - Fresh OpenCode standalone Session (no writes observed). Discovered 11 active Skills including monthly-market-report; refresh-and-analyze absent; diagram-design treated as external exception. Read CPCA command contract; jobs.cli --list and daily_lock_count --help exited 0; no .env/credential reads or external side effects.
