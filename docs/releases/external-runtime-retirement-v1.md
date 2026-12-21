# External Runtime Retirement V1.0

**日期：** 2026-12-21（Asia/Shanghai）

**范围：** 退役冗余的外部运行时基础设施，不迁移业务、不重构 Business Jobs、不新增调度框架。

**保护性约束：** 现有两条 DSH 原生自动化任务及其 Make/Job/飞书执行链保持不变；飞书连接器实现与 Sealos 线上部署不受影响。

## 结果

| 阶段 | 结果 | 要点 |
|---|---|---|
| P1 — Scheduler Retirement | 完成 | 移除项目内部常驻 Scheduler 代码、Make target 和过时 Plans；保留业务 Job/Make 能力与 12-17 历史验收记录 |
| P2 — Superagent Decommission | 完成 | 确认当前无其他项目依赖后，停止并移出 `local.dsh.superagent` LaunchAgent，删除 svc 当前注册 |
| P3 — External Relations Cleanup | 完成 | 清理过时 Plans 与文档路径；处理旧 launchd 标签并补查 crontab；更新架构文档、外部关系清单和文档索引 |

## P1 — Scheduler Retirement

### 已移除

- `jobs/scheduling/sales_scheduler.py`（常驻循环、`due_actions`、刷新/校验/监控调度链），以及 `jobs/scheduling/__pycache__/`。
- `Makefile` 的 `.PHONY` 项、`sales-scheduler` target 及帮助输出行（原 `SERIES ?= CM3`，支持 `PHASE`）。
- `workspace/plans/` 全套过时 Plans：`README.md`、`catalog.json`、`scheduler.sh`、`daily_ops.sh`、`daily_pipeline.sh`、`full_data_update.sh`、`monitor_sync.sh`、`presale_snapshot.sh`、`sales_monitor.sh`。
- Scheduler 专属测试、夹具和加载器（`tests/service/test_vehicle_sales_monitor.py` 中整段 scheduler 测试、`_load_scheduler`、`isolate_scheduler_logs`、相关 imports）。
- `support/verification/scope_contract.json` 的 `jobs/scheduling/**` 规则及对应测试用例、`resolve_verification_scope.py` 的 `jobs/scheduling/` 特例。
- `tests/service/test_root_cleanup.py` 现在把 `jobs/scheduling` 和 `workspace/plans` 列为已退役路径。

### 保留

- 底层业务能力：`data-refresh-daily`、`data-refresh-order-data`、`data-validate`、`observe-dry-run`、`observe-sync`、`sales-monitor`、`sales-monitor-dry-run`、`monitor-sync`、`presale-snapshot` 等 Make/Job 入口及对应实现未删。
- DSH 原生 schedule 的两条 mashang-service 任务：每日 08:50 日报、每日 09:00 LS9M1 监控（至 12-31）；其执行链均不经过已删除的 Scheduler。
- 历史验收：`docs/releases/v3-production-activation-2026-12-17.md`、`workspace/scratch/v3-production-activation-20261217/`、`workspace/scratch/p2-activation-20261217/` 和 `.local/logs/scheduler/` 的运行记录保留原样。

## P2 — Superagent Decommission

### 停用前的使用核对（2026-12-21）

- 当前 superagent profile/settings 的 GitHub Source 只登记仓库 `zhangzihaoDT/mashang-service`；未发现其他项目工作区入口。
- 当前打开的 Ticket 共 2 张，均为 mashang-service 主题；没有 mashang-data / mashang-knbase 的打开 Ticket 或活动 Job。
- 最后一次跨项目 CPCA 预检为 2026-12-10，涉及 `mashang-data` 和 `mashang-service`，已结束为 `preflight_passed`；不是运行中的请求。
- 对照 `mashang-data` / `mashang-knbase` 仓库，只有文档的接入说明，没有当前自动调度或服务配置依赖。
- `local.dsh.superagent` 的 business root 指向不存在的 `state/mashang-service.disconnected`；其旧本机 schedule 存储只有一条 ended 任务。

结论：历史上有跨项目使用，但当前没有其他项目依赖该宿主的打开任务或运行入口。停用不阻断当前两条 DSH 原生自动化、飞书连接器或 Sealos 部署。

### 停用动作与结果

- `~/.local/bin/svc disable dsh-superagent` 返回：已停止并禁止开机自启。
- LaunchAgent `local.dsh.superagent` 不再加载（`launchctl print` 返回找不到服务）；进程检查无 `--profile superagent`；PID 830 不再存在。
- `~/Library/LaunchAgents/local.dsh.superagent.plist` 已移出激活目录，审计留存到 `.local/state/external-runtime-retirement-v1/local.dsh.superagent.plist.removed`。
- `~/.config/svc/services.toml` 删除 `[services.dsh-superagent]` 注册；`svc status` 已不再列出该服务。原配置备份在 `.local/state/external-runtime-retirement-v1/svc-services.toml.before`。
- 旧 launchd 标签 `local.dsh.superagent` 已为 disabled。

### 保留与说明

- superagent 的历史数据、session、schedule、日志和源代码目录未删除，作为历史审计材料；当前没有加载或运行进程。
- 状态库中仍有两张自 2026-12-20 起状态为 open/running 的 mashang-service Ticket 记录；它们只属于本项目历史状态，不表示停用后仍在运行。
- launchd 的系统级 disabled 覆盖表中仍留有标签；见 P3。

## P3 — External Relations Cleanup

### 过时 Plans 与失效路径

- 删除整个 `workspace/plans/`；不再保留 `prepared_not_connected` 的 DSH-superagent 对接目录。
- 更正 `docs/architecture/data-governance.md`、`data/README.md`、`data/contracts/schema.md` 中 `store_info.csv` 仍在 `original` 外部的描述：当前为 Tableau 直写 `data/production/store_info.csv`。
- 移除 `connectors/notify/README.md` 中已删除的 `presale_metrics_to_feishu.py` 消费者，改为说明 `make presale-snapshot` 直接走 `vehicle_sales_monitor.py --presale-snapshot`。
- 更新 `docs/architecture/service-asset-map.md` 中 `workspace/plans/` 的引用与 12-17 Scheduler 头注。
- 更新 `docs/README.md` 的外部关系清单说明并加入本退役报告索引。

### 本机旧服务标签与 crontab

- 旧标签 `local.mashang.scheduler.*`（5 个）与 `com.mashang.dataset.update`（1 个）：均已 `launchctl disable`，不再加载，且没有对应 plist。
- `launchctl print gui/501` 仍会列出上述键及已禁用的 `local.dsh.superagent`：这是 root 所有的 launchd disabled 覆盖记录，当前用户没有删除接口；它不影响任何运行、加载或启动。若要物理移除，需要管理员修改系统状态文件。
- 补查用户 `crontab -l`：退出码 0，输出为空（0 字节），没有 mashang/scheduler/cron 项。

### 文档与关系清单更新

- 根 `AGENTS.md`、`README.md` 改为退役后的唯一口径：不得恢复旧 Scheduler、旧 LaunchAgent 或 DSH-superagent，也不引入新调度框架。
- `docs/architecture/external-relations.md` 增加 2026-12-21 当前复核，更新 H-04/H-05、摘要表和当前结论，并保留 12-16 原始 46 条基线明细供追溯。
- `docs/releases/v3-production-activation-2026-12-17.md` 与 `docs/releases/v3.0.0.md` 加历史记录说明，不改写原验收事实。
- 当前规范中仍把 DSH-superagent 当执行方的表述已改为通用宿主/当前 DSH 原生自动化口径；历史归档文档不改写。
- 本轮未修改 `connectors/notify` 的 Provider/Schema，也未修改 `skills/feishu-notification` 的现有实现；只更新了 README 的过时消费方说明。

## 验证与保护性检查

- 改动前 DSH schedule 存储 SHA-256：`e11259b93d5bd69828f886f5f582d6640319aea8ec33cc2b524134760fb47135`；改动后一致。两条 mashang-service active 任务均仍在。
- Sealos `ns-m8unek1g` 的 `market-monitor-candidate`：1/1 ready，Pod Running 且 2/2 ready；镜像 digest 与改动前及 `.local/market-monitor/image-0.1.0.txt` 一致。
- `FEISHU_APP_RECIPIENTS_FILE` 白名单仍在，`connectors/notify` Provider 与 `skills/feishu-notification` 的已有效路径未被删除；没有执行飞书发送。
- 本轮以同一份 34 文件清单（含退役前复核报告及其退役说明）运行 `make verify-scope` / `make verify`：`eval.ci`、`harness.selftest`、`pytest:connectors/notify/tests`、`pytest:tests/service/test_root_cleanup.py`、`pytest:tests/service/test_v3_order_assets.py`、`pytest:tests/service/test_vehicle_sales_monitor.py` 共 6 个 target 全部 passed。已被删除的 `jobs/scheduling/sales_scheduler.py` 与 `workspace/plans/*` 未命中分类规则（warning），不影响上述验证范围执行。
