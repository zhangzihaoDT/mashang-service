# Jobs · 受控执行

从项目根目录调用。只执行 [配置](config/jobs_config.json) 声明的命令并校验参数与副作用。业务定义和计算由六类资产维护。调用方负责身份与审批。独立运行不需要启动调度或 DSH。

## 使用

```bash
python -m jobs.cli --list
python -m jobs.cli --list --format json
python -m jobs.cli --describe daily_lock_count
python -m jobs.cli --describe daily_lock_count --format json
python -m jobs.cli --job daily_lock_count --job-param date=2026-11-03
python -m jobs.cli --job data_refresh_daily --format json
python -m jobs.cli --job daily_lock_count --job-param date=2026-11-03 --format json
```

`jobs_config.json` 是 Job 的 **Single Source of Truth**。`--list --format json`
给 Agent 结构化发现（`job_id`、`intent`、`side_effect`、`required_params` 等）；
`--describe JOB_ID` 给单项执行契约（参数、输入/输出契约、副作用、授权、超时、适用条件）。
完整目录见自动生成的 [Job Catalog](../docs/jobs/job_catalog.md)：由
`python -m jobs.catalog --generate`（或 `make capabilities-generate`）生成，不要手改。

**先直接、再发现。** Skill 的已知任务路由（例如 automotive-sales-query 的 Query ID →
`auto-*`、order-analysis 的 `daily_lock_count`）直接按 Job ID 调用，不要先 `--list` /
`--describe` / 读 README。只有任务或契约不确定时才用 `--describe JOB_ID`；仍不知道
用哪个 Job 时再用 `--list --format json` 或 Job Catalog。

`data_refresh_daily` 是受控生产写入：只在主 checkout 执行，内部直接调用
dataset updater（不再反向调用 make），随后读取 data-status 并比较刷新前后的
`order_data` / `assign_data` 状态。它拒绝 linked worktree、带共享执行锁和超时，
返回 success / no_new_data / failed / timeout / verification_failed / busy。
`make data-refresh-daily` 只是委托该 `jobs.cli` Job 的便捷入口。

### 生产刷新入口边界

- 9 个 `data_refresh_*` / `update_tp_and_mix_ways_dataset` 的受控入口是
  `python -m jobs.cli --job <job_id>`；`make data-refresh-*` 与
  `make update-tp-and-mix-ways-dataset` 委托同一 Job（不再直调 updater）。
- 反向不发生委托：`jobs.production` 只调用 `data/updater/*` 内部实现，不调用 make，
  因此不会形成 make ↔ jobs.production 的循环。
- `make data-refresh` / `make allupdate` 覆盖全量数据集（含订单手机号映射、门店等
  没有单个配套 Job 的数据集），是**需要明确授权的维护入口**，不要当作正常刷新路径。
  `data-refresh` 通过 `python -m jobs.production maintenance full` 复用与全部
  `data_refresh_*` Job 相同的生产写入锁并写 maintenance 运行记录；仍没有前后 hash
  核验与按 run id 幂等。

### monitor-sync Workflow Job

`make monitor-sync SERIES=... PHASE=... [DRY=1] [ALLOW_STALE=1] [REFRESH_TS=...]`
委托 `python -m jobs.cli --job monitor_sync`。该 Workflow Job 先执行已登记的
`data_refresh_order_data`，按 Job 回执的 `status` 判定是否继续（`no_new_data` 需经
order_freshness 验证；`failed` / `timeout` / `verification_failed` / `busy` 阻断），
再调用销售监控并保持 `DRY=1` 的预览卡输出。`dry=1` 仍会刷新订单数据，只是不发送卡片。
刷新回执必须匹配 `job_id` / 内层 `job` 身份、本次 Scheduler 的 `run_id`（含 `record_path`
约定）和本次执行时间窗；缺失或不一致即阻断。`ALLOW_STALE=1` 只豁免
`no_new_data_stale` 这一种新鲜度阻断，不豁免失败、超时、校验失败、busy、身份或时间错误。

`data_refresh_tableau_hs` 更新 `data/production/tableau-hs/` 的订单、选配、锁单归因和
交付库存导出及对应 Parquet。
它复用主 checkout 校验、刷新前后状态核验，并与 `data_refresh_daily` 共用写入锁。
该 Job 无可传入参数，刷新超时为 60 分钟。

```bash
python -m jobs.cli --job data_refresh_tableau_hs --format json
```

单数据集刷新复用同一把写入锁，只比较所选数据集的刷新前后状态。例如只刷新配置：

```bash
python -m jobs.cli --job data_refresh_config_attribute --format json
```

可用单数据集 Job：`data_refresh_order_data`、`data_refresh_assign_data`、`data_refresh_config_attribute`、`data_refresh_lock_attribution`、`data_refresh_delivery_inventory`、`data_refresh_test_drive_data`。

全国乘用车市场零售简报海报使用 `cpca-market-retail-poster`。默认预检，显式 `render` 调用固定模型，成图经人工核对后发布。参数、状态、产物和权限见 [CPCA 海报 Job 契约](../docs/数据获取/cpca_market_retail_poster_job.md)。

## Execution Contract

`run_job(job_id, params)` 返回结构化结果：

| 字段 | 说明 |
|------|------|
| `status` | `ok` / `failed` / `error`，支持验收的 Job 可返回 `pending_review` |
| `returncode` | 子进程退出码 |
| `duration_s` | 执行耗时 |
| `command` / `cwd` | 实际执行命令与目录（无 shell 注入） |
| `params` | 通过白名单校验后的参数 |
| `summary_json` | `summary: json` 时解析的结构化摘要 |
| `artifacts` | 声明产物的存在性 / 大小 / 修改时间 |
| `error` | 失败原因（超时 / 非零退出 / 参数非法 / 未知 job） |

安全约束：

- argv 仅由 config 模板拼装；`{python}` / `{repo_root}` 与已声明参数是仅有的可替换 token。
- 参数经白名单校验（`date` / `pattern`），未知参数直接拒绝；用户文本不进入 shell。
- `cwd` 来自 config（相对仓库根解析）。

## 新增 job

在 `config/jobs_config.json` 的 `feature_jobs` 增加条目，声明 `argv_template`、`cwd`、
`params`（含类型/必填/pattern）、`summary`、`artifacts`、`timeout_seconds`，以及
`category`、`intent`、`side_effect`、`authorization`、`applicable_when`、
`not_applicable_when`、`input_contract`、`output_contract`；随后运行
`python -m jobs.catalog --generate` 并在 `support/capabilities/registry.json` 归属能力，
最后运行 `make capabilities-generate`、`make capabilities-check` 和 `make verify`。
无需改动 adapter。

## LS8 内饰订单 Mix

配置刷新只写入并比较 `config_attribute`。通用快照包含 `config_attribute` 和
`order_data`，`python -m jobs.ls8_mix --snapshot` 只读查询该快照。
查询按 LS8 车系（含 LS8Neo）上市以来的留存锁单统计，动力沿用版本字典。
各动力分母包含该组所有去重订单，缺少内饰和内饰冲突单列，未知动力单独报告。
配置表没有业务时间列，结果分别报告文件更新时间和可匹配的最新锁单时间。

## 刷新后分析

Superagent 的 `refresh_snapshot` 组合操作按固定 Job 清单执行刷新，
通过 `jobs.snapshot` 核对生产运行记录，并将所需数据集复制到 Ticket 的版本化只读目录。
快照数据集来自 registry，查询输入以本次返回的文件路径为准。编排见
`skills/refresh-and-analyze/SKILL.md`。

只读查询可直接接收 Superagent 返回的 `snapshot_path`，无需再次复制或刷新。例如从业务仓库根目录运行：

```bash
.venv/bin/python -m jobs.ls8_mix --snapshot "/absolute/path/to/snapshot.json"
```

其他算子可复用 `jobs.snapshot.read_snapshot_inputs` 从同一版本清单读取各自声明的数据集。
清单缺少所需数据集、文件路径越界或大小不符时拒绝查询。LS8 入口返回 Result Contract，
包含输入版本、业务截止时间、内饰覆盖时间、去重和分母校验以及查询耗时。

上市锁单监控沿用原有代际与锁单口径，也支持同一只读清单。该模式仅输出 JSON，无飞书通知：

```bash
.venv/bin/python -B apps/sales_monitor/vehicle_sales_monitor.py --snapshot "/absolute/path/to/snapshot.json" --series LS8Neo --phase launch --force-phase
```
