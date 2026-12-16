# Capability Consumption Matrix

> 由 `support/capabilities/registry.json` 生成。`Yes` 表示仓内可证明，`Partial` 表示存在条件或未全覆盖；宿主真实新会话消费须单独验证。

| Capability | Implemented | Tested | Discoverable | Configured | Callable | Verified | Evidence / boundary |
|---|---:|---:|---:|---:|---:|---:|---|
| `automotive-sales-query` | Yes | Yes | OpenCode:Yes; DSH:Yes | Yes | Yes | No | Canonical `skills/automotive-sales-query/SKILL.md`; host links generated from manifest; runtime: none; side effect: read-only; negative tests: jobs/tests/test_automotive_sales.py::test_input_cannot_select_data_source |
| `branded_html_report` | Yes | No | OpenCode:Yes; DSH:Yes | Yes | Yes | No | Canonical `skills/branded_html_report/SKILL.md`; host links generated from manifest; runtime: none; side effect: local-output |
| `cpca-market-retail-poster` | Yes | Yes | OpenCode:Yes; DSH:Yes | Partial | Yes | No | Canonical `skills/cpca-market-retail-poster/SKILL.md`; host links generated from manifest; runtime: opencode.ai Console model access [runtime-only: not checked; authenticated model request is billable/external]; FEISHU_APP_RECIPIENTS_FILE [runtime-only-optional: not checked; notify defaults dry-run and allowlist is local only]; side effect: model-generation-pending-review; optional-notify-default-dry-run |
| `doubao-search` | Yes | Yes | OpenCode:Yes; DSH:Yes | Partial | Yes | No | Canonical `skills/doubao-search/SKILL.md`; host links generated from manifest; runtime: DOUBAO_SEARCH_GLOBAL_API_KEY [runtime-only: not checked; secret must remain outside Git]; VOLC_SEARCH_BASE_URL [runtime-only: not checked; external endpoint]; side effect: external-read |
| `feishu-notification` | Yes | Yes | OpenCode:Yes; DSH:Yes | Partial | Yes | No | Canonical `skills/feishu-notification/SKILL.md`; host links generated from manifest; runtime: FEISHU_APP_RECIPIENTS_FILE [runtime-only: not configured in audit session; do not read/commit recipient IDs]; FEISHU_APP_ID/FEISHU_APP_SECRET [runtime-only-secret: not read or checked]; approved message-send scope [external-admin: not checked; explicit send only]; side effect: external-write-explicit-send |
| `launch-user-profile-insights` | Yes | Yes | OpenCode:Yes; DSH:Yes | Yes | Yes | No | Canonical `skills/launch-user-profile-insights/SKILL.md`; host links generated from manifest; runtime: none; side effect: read-only |
| `mashang-diagram` | Yes | Yes | OpenCode:Yes; DSH:Yes | Partial | Yes | No | Canonical `skills/mashang-diagram/SKILL.md`; host links generated from manifest; runtime: opencode external diagram-design checkout for non-project-owned types [external-checkout: not checked by CI; local checkout is workstation-dependent]; side effect: local-output |
| `monthly-market-report` | Yes | Yes | OpenCode:Yes; DSH:Yes | Yes | Yes | No | Canonical `skills/monthly-market-report/SKILL.md`; host links generated from manifest; runtime: none; side effect: local-output |
| `official_document_render` | Yes | No | OpenCode:Yes; DSH:Yes | Partial | Yes | No | Canonical `skills/official_document_render/SKILL.md`; host links generated from manifest; runtime: system pandoc [runtime-only-optional: not checked; DOCX unavailable without executable]; WeasyPrint/PDF fonts [runtime-only-optional: not checked; PDF depends on platform libraries/fonts]; side effect: local-output |
| `order-analysis` | Yes | Yes | OpenCode:Yes; DSH:Yes | Yes | Yes | No | Canonical `skills/order-analysis/SKILL.md`; host links generated from manifest; runtime: none; side effect: read-only; note: Plugin discovery/config/schema/call entry checks only; no direct real-data order result asserted. |
| `vehicle-launch-deep-dive` | Yes | Yes | OpenCode:Yes; DSH:Yes | Yes | Yes | No | Canonical `skills/vehicle-launch-deep-dive/SKILL.md`; host links generated from manifest; runtime: none; side effect: read-only |
| `refresh-and-analyze` (retired) | Historical | N/A | No | N/A | No | N/A | Former Superagent refresh_snapshot/Ticket workflow unavailable in V3; not projected. |
| `automotive-order-analysis-plugin` | Yes | Yes | Codex marketplace | Partial | Yes | No | Installable via local Codex marketplace; runtime: Codex CLI, authorized local snapshot; no snapshot or credentials bundled. |
| `cpca-poster-opencode-command` | Yes | Yes | OpenCode command | Partial | Yes | No | OpenCode command contract; commands: .venv/bin/python -B -m jobs.cli --job cpca-market-retail-poster --format json |
| `diagram-design` upstream exception | External | External | opencode only | Partial | Yes | No | Read-only upstream Skill consumed by mashang-diagram; not a Canonical Skill in this repository. |
| `connectors` inventory family | Yes | Partial | AGENTS.md, connectors/ | Partial | Partial | No | Inventory source `connectors/`; not every entry is individually enrolled or behaviorally verified. |
| `apps-and-make-entrypoints` inventory family | Yes | Partial | apps/README.md, Makefile | Partial | Partial | No | Inventory source `apps/`; not every entry is individually enrolled or behaviorally verified. |
| `orders-and-sales-production-entrypoints` production family | Yes | Partial | skills/order-analysis, skills/automotive-sales-query, jobs-list, apps/README.md | Partial | Yes | No | All 23 Jobs checked against `jobs/config/jobs_config.json`; broad family still needs per-entry Agent behavioral verification. |

## Inventory counts

- Canonical Skills: 12; active/projectable: 11; retired/unavailable: 1.
- Host projections: `.dsh`: 11 active Skills; `.opencode`: 11 active Skills + 1 explicit upstream exceptions.
- Non-Skill Agent entries: 2; production/inventory families: 3; registered Jobs: 23.
- `Verified=No` indicates no independent new-session behavioral verification has yet been recorded; it is not inferred from symlink presence or unit tests.
