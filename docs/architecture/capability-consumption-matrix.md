# Capability Consumption Matrix

> 由 `support/capabilities/registry.json` 生成。`Yes` 表示仓内可证明，`Partial` 表示存在条件或未全覆盖；`Verified` 仅指两个宿主独立新 Session 实际发现并完成登记的无副作用调用 smoke，不等于生产业务结果或外部授权。`Efficient` 仅指已登记且通过验收门槛的效率基准证据，不等于没有基准的能力不值得使用；七维定义见 `docs/architecture/capability-maturity-v1.md`。

| Capability | Implemented | Tested | Discoverable | Configured | Callable | Verified | Efficient | Evidence / boundary |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| `automotive-sales-query` | Yes | Yes | OpenCode:Yes; DSH:Yes | Yes | Yes | Yes | Yes | Canonical `skills/automotive-sales-query/SKILL.md`; host links generated from manifest; runtime: none; side effect: read-only; efficiency: agent-efficiency-v1-phase1-2026-12-17 (passed); negative tests: jobs/tests/test_automotive_sales.py::test_input_cannot_select_data_source |
| `branded_html_report` | Yes | No | OpenCode:Yes; DSH:Yes | Yes | Yes | Yes | No | Canonical `skills/branded_html_report/SKILL.md`; host links generated from manifest; runtime: none; side effect: local-output |
| `doubao-search` | Yes | Yes | OpenCode:Yes; DSH:Yes | Partial | Yes | Yes | No | Canonical `skills/doubao-search/SKILL.md`; host links generated from manifest; runtime: DOUBAO_SEARCH_GLOBAL_API_KEY [runtime-only: not checked; secret must remain outside Git]; VOLC_SEARCH_BASE_URL [runtime-only: not checked; external endpoint]; side effect: external-read |
| `feishu-notification` | Yes | Yes | OpenCode:Yes; DSH:Yes | Partial | Yes | Yes | No | Canonical `skills/feishu-notification/SKILL.md`; host links generated from manifest; runtime: FEISHU_APP_RECIPIENTS_FILE [runtime-only: local allowlist configured outside Git (self -> open_id); recipient IDs not committed]; FEISHU_APP_ID/FEISHU_APP_SECRET [runtime-only-secret: not read or checked]; FS_WEBHOOK_URL [runtime-only: canonical order-daily report Webhook target; URL and group are operator-configured outside Git and not read or checked]; approved message-send scope [external-admin: not checked; explicit send only]; side effect: external-write-explicit-send; note: Channel routing contract: standard order-daily report stays on feishu_webhook via the canonical observation entrypoint; feishu_app is limited to locally allowlisted ad-hoc messages. Routing guidance is documented; real external sends require separate authorization. |
| `launch-review` | Yes | Yes | OpenCode:Yes; DSH:Yes | Yes | Yes | No | No | Canonical `skills/launch-review/SKILL.md`; host links generated from manifest; runtime: config_attribute [production-dataset: registered path and mtime, scoped order match and conflict counts]; order_data [production-dataset: registered path, mtime and refresh status]; order_phone_map [production-dataset: registered path, mtime and refresh status]; assign_data [production-dataset: registered path, mtime and refresh status]; test_drive_data [production-dataset: registered path, mtime and refresh status]; tp_mix_model_monthly [production-dataset: registered path, mtime and refresh status]; side effect: read-only |
| `mashang-diagram` | Yes | Yes | OpenCode:Yes; DSH:Yes | Partial | Yes | Yes | Yes | Canonical `skills/mashang-diagram/SKILL.md`; host links generated from manifest; runtime: opencode external diagram-design checkout for non-project-owned types [external-checkout: not checked by CI; local checkout is workstation-dependent]; DSH global diagram-design skill (~/.agents) [runtime-only-external: audited 2026-12-17; same external checkout as the opencode symlink, not controlled by this repository]; Optional echarts@6.0.0 dist/echarts.min.js [runtime-only-external: explicit local bundle and pinned SHA-256, only for interactive output]; Playwright 1.60.0 and bundled Chromium 1223 with Noto Sans CJK SC [pinned-local-runtime: pyproject.toml/uv.lock plus support/diagram/render_runtime.json; browser installation is an explicit setup step, never at render time]; side effect: local-output; efficiency: agent-efficiency-v1-phase1-2026-12-17 (passed); note: V2 static Chart Spec including dual_ranked_bar (independent/aligned), launch comparison distribution and offline checks. Project chart routes: Milestone Dumbbell, Comparison Line, Ranked Bar, Trend Line, Diverging Bar; unified contract_chart --chart-type entry shares Schema/Renderer/CLI/Raster/Theme. V1 Efficient evidence remains scoped to the original Ranked Bar flow and does not extend to V1.1 Trend Line or Diverging Bar. |
| `official_document_render` | Yes | Yes | OpenCode:Yes; DSH:Yes | Partial | Yes | Yes | No | Canonical `skills/official_document_render/SKILL.md`; host links generated from manifest; runtime: system pandoc [runtime-only-optional: not checked; DOCX unavailable without executable]; WeasyPrint/PDF fonts [runtime-only-optional: not checked; PDF depends on platform libraries/fonts]; side effect: local-output; note: Existing smoke script passed locally (HTML/PDF/DOCX), including optional pandoc/WeasyPrint paths present on this workstation. |
| `order-analysis` | Yes | Yes | OpenCode:Yes; DSH:Yes | Yes | Yes | Yes | No | Canonical `skills/order-analysis/SKILL.md`; host links generated from manifest; runtime: none; side effect: read-only; note: Plugin discovery/config/schema/call entry checks only; no direct real-data order result asserted. |
| `vehicle-launch-deep-dive` | Yes | Yes | OpenCode:Yes; DSH:Yes | Yes | Yes | Yes | No | Canonical `skills/vehicle-launch-deep-dive/SKILL.md`; host links generated from manifest; runtime: none; side effect: read-only |
| `cpca-market-retail-poster` (retired) | Historical | N/A | No | N/A | No | N/A | N/A | P2 2026-12-18 · docs/archive/skills/README.md |
| `launch-user-profile-insights` (retired) | Historical | N/A | No | N/A | No | N/A | N/A | P2 2026-12-18 · docs/archive/skills/README.md |
| `monthly-market-report` (retired) | Historical | N/A | No | N/A | No | N/A | N/A | P2 2026-12-18 · docs/archive/skills/README.md |
| `refresh-and-analyze` (retired) | Historical | N/A | No | N/A | No | N/A | N/A | P2 2026-12-18 · docs/archive/skills/README.md |
| `automotive-order-analysis-plugin` | Yes | Yes | Codex marketplace | Partial | Yes | No | No | Installable via local Codex marketplace; runtime: Codex CLI, authorized local snapshot; no snapshot or credentials bundled. |
| `diagram-design` upstream exception | External | External | opencode only | Partial | Yes | No | No | Read-only upstream Skill consumed by mashang-diagram; not a Canonical Skill in this repository. |
| `connectors` inventory family | Yes | Partial | AGENTS.md, connectors/ | Partial | Partial | No | No | Inventory source `connectors/`; not every entry is individually enrolled or behaviorally verified. |
| `apps-and-make-entrypoints` inventory family | Yes | Partial | apps/README.md, Makefile | Partial | Partial | No | No | Inventory source `apps/`; not every entry is individually enrolled or behaviorally verified. |
| `orders-and-sales-production-entrypoints` production family | Yes | Partial | skills/order-analysis, skills/automotive-sales-query, jobs-list, jobs/README.md, docs/jobs/job_catalog.md | Partial | Yes | No | No | 10 Jobs checked against `jobs/config/jobs_config.json`; broad family still needs per-entry Agent behavioral verification. |

## Job Catalog

> 由 `jobs/config/jobs_config.json` 自动生成；逐项契约见 `docs/jobs/job_catalog.md`（`python -m jobs.cli --describe JOB_ID --format json`）。

| Job ID | 类别 | 意图 | 副作用 | 必填参数 | 能力 |
|---|---|---|---|---|---|
| `auto-market-overview` | 汽车上险查询 | 查询指定月份全国乘用车市场总销量、同比与新能源渗透率。 | `read-only` | `request` | `automotive-sales-query` |
| `auto-brand-sales` | 汽车上险查询 | 查询指定品牌在指定月份的销量。 | `read-only` | `request` | `automotive-sales-query` |
| `auto-brand-breakdown` | 汽车上险查询 | 查询指定品牌某月按车型拆分的销量组成。 | `read-only` | `request` | `automotive-sales-query` |
| `auto-model-sales` | 汽车上险查询 | 查询指定车型在指定月份的销量。 | `read-only` | `request` | `automotive-sales-query` |
| `auto-model-energy-sales` | 汽车上险查询 | 查询指定车型某月、指定动力的销量。 | `read-only` | `request` | `automotive-sales-query` |
| `auto-model-ranking` | 汽车上险查询 | 查询指定月份车型销量排名。 | `read-only` | `request` | `automotive-sales-query` |
| `auto-brand-ranking` | 汽车上险查询 | 查询指定月份品牌销量排名。 | `read-only` | `request` | `automotive-sales-query` |
| `auto-geo-sales` | 汽车上险查询 | 查询指定月份区域市场销量（可按区域/省份/城市等维度）。 | `read-only` | `request` | `automotive-sales-query` |
| `auto-price-segment` | 汽车上险查询 | 查询指定月份价格带市场结构。 | `read-only` | `request` | `automotive-sales-query` |
| `auto-product-segment` | 汽车上险查询 | 查询指定月份产品细分市场结构。 | `read-only` | `request` | `automotive-sales-query` |
| `auto-sales-trend` | 汽车上险查询 | 按主题查询月度销量趋势（market/brand/model/geo/price/product）。 | `read-only` | `request` | `automotive-sales-query` |
| `auto-dataset-status` | 汽车上险查询 | 查看上险数据覆盖月份、版本与可用性。 | `read-only` | — | `automotive-sales-query` |
| `daily_lock_count` | 订单分析 | 查询指定自然日的全量锁单数。 | `read-only` | `date` | `order-analysis` |
| `launch_review` | 订单分析 | 按代际和完整观察日复盘上市、产品、转化、渠道和交付。 | `read-only` | `generation`, `as_of` | `launch-review` |
| `inventory_distribution` | 库存分析 | 查询当前或历史时点的库存结构：库存范围、Model_Code 分车型/项目/动力/配置/完整配置分布及质量核查。 | `read-only` | — | `inventory-distribution` |
| `monitor_sync` | 销售监控 | 通过 data_refresh_order_data 受控刷新订单数据，再按代际/阶段运行销售监控并（非 dry-run 时）发送飞书卡片。 | `production-write+external-notify` | — | `orders-and-sales-production-entrypoints` |
| `data_refresh_daily` | 生产数据刷新 | 刷新订单数据（order_data）与下发线索（assign_data），并读取状态、比较刷新前后。 | `production-write` | — | `orders-and-sales-production-entrypoints` |
| `data_refresh_tableau_hs` | 生产数据刷新 | 一次刷新订单、选配、锁单归因和交付库存四张 Tableau HS 相关数据集。 | `production-write` | — | `orders-and-sales-production-entrypoints` |
| `data_refresh_order_data` | 生产数据刷新 | 刷新订单数据（order_data）单表。 | `production-write` | — | `orders-and-sales-production-entrypoints` |
| `data_refresh_assign_data` | 生产数据刷新 | 刷新下发线索（assign_data）单表。 | `production-write` | — | `orders-and-sales-production-entrypoints` |
| `data_refresh_config_attribute` | 生产数据刷新 | 刷新选配信息（config_attribute）单表。 | `production-write` | — | `orders-and-sales-production-entrypoints` |
| `data_refresh_lock_attribution` | 生产数据刷新 | 刷新锁单归因（lock_attribution）单表。 | `production-write` | — | `orders-and-sales-production-entrypoints` |
| `update_tp_and_mix_ways_dataset` | 生产数据刷新 | 从 Tableau 更新并校验 TP&MIX-ways 上险六张月表及其 raw、registry、quality 与发布事务记录。 | `production-write` | — | `orders-and-sales-production-entrypoints` |
| `data_refresh_delivery_inventory` | 生产数据刷新 | 刷新人交付-库存（delivery_inventory）单表。 | `production-write` | — | `orders-and-sales-production-entrypoints` |
| `data_refresh_test_drive_data` | 生产数据刷新 | 刷新试驾数据（test_drive_data）单表。 | `production-write` | — | `orders-and-sales-production-entrypoints` |

## Inventory counts

- Canonical Skills: 9; active/projectable: 9; retired/unavailable: 4.
- Host projections: `.dsh`: 9 active Skills; `.opencode`: 9 active Skills + 1 explicit upstream exceptions.
- Non-Skill Agent entries: 1; production/inventory families: 3; registered Jobs: 25.
- `Verified=Yes` requires both DSH and OpenCode independent new-Session evidence; `Partial` means one host or no safe callable smoke; `No` means no recorded evidence. It does not prove production data results or external authorization.
- `Efficient=Yes` requires a registered, accepted efficiency benchmark with a quality-equivalent fresh-session control and all approved thresholds met; `Partial` means registered evidence did not pass all gates; `No` means no recorded efficiency evidence (not a claim of slowness); retired rows are `N/A`.

## Efficiency benchmark evidence

- `agent-efficiency-v1-phase1-2026-12-17` / passed / automotive-sales-query, mashang-diagram / 2026-12-17
  - Agent Execution Efficiency Optimization V1 — Phase 1 primary case, quality-equivalent fresh-session control; 5/5 primary + 5/5 guard Candidate quality passes; all approved relative and absolute thresholds met. This is joint-flow evidence, not isolated per-call latency. It covers only the V1 Ranked Bar flow (and its existing Comparison Line path); it is not evidence for Diagram Capability Extension V1.1 Trend Line or Diverging Bar and must not be extrapolated to them.
  - Summary: `workspace/outputs/reports/agent_efficiency_phase1/benchmark_summary.v1.json`

## Independent verification runs

- `dsh` / `session-4731acfb-e1b0-404d-90e0-fe0de08493f6` / 2026-12-16T15:53:49+08:00 / passed / observed 11; safe callable 11.
  - Fresh DSH headless Session (workspace-write, no writes observed). Discovered 11 active Skills including monthly-market-report; refresh-and-analyze absent. All 13 registered smoke commands exited 0; no .env/credential reads or external side effects.
- `opencode` / `ses_d822881ecffeYeXLvcU0pvRBub` / 2026-12-16T15:53:26+08:00 / passed / observed 12; safe callable 1.
  - Fresh OpenCode standalone Session (no writes observed). Discovered 11 active Skills including monthly-market-report; refresh-and-analyze absent; diagram-design treated as external exception. Read CPCA command contract; jobs.cli --list and daily_lock_count --help exited 0; no .env/credential reads or external side effects.
