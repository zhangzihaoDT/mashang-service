# V3 Production Activation · Final Report

> **2026-12-21 历史记录说明**：[External Runtime Retirement V1.0](external-runtime-retirement-v1.md) P1 已移除本文所述的 `jobs/scheduling/sales_scheduler.py` 与 `make sales-scheduler` 入口。本文保留为 2026-12-17 的历史验收记录，不表示 Scheduler 仍存在或可恢复运行。

**日期：** 2026-12-17（Asia/Shanghai）

**最终验收状态：PASS**

本次里程碑验证 mashang-service V3 具备项目内部独立生产调度能力：LS9M1 上市日经独立 Scheduler 完成 20:00、21:00、22:00、23:00 四轮真实订单刷新、指标计算、卡片生成与飞书 Webhook 正式发布。**这不代表已经实现长期无人值守生产**：本次只验证一个有明确起止的临时实例，长期常驻、故障恢复、合盖休眠、监控告警等仍待 Production Hardening。

## 验收范围与边界

- 授权：开启 LS9M1 2026-12-17 上市日正式经营监控，可向当前配置的飞书业务群发送正式监控卡片；按授权执行真实订单数据刷新。
- 未修改 Scheduler 业务代码；未恢复旧 LaunchAgent、DSH-superagent 或外部 Scheduler Service；未安装新的调度器；未改造 `svc`。
- 采用项目内部入口：`make sales-scheduler SERIES=LS9M1`，由前台进程托管并加 `caffeinate -i`。
- 2026-12-17 23:00 最后一轮完成后已停止临时实例；未触发次日 08:50 的每日链。

## 阶段结果

| 阶段 | 结果 | 要点 |
|---|---|---|
| P0 静态调查 | PASS | 确认当时调度关闭；`make -n` 展开、运行契约、阶段与发布边界、旧调度依赖和安全边界 |
| P1 真实生产能力 | PASS | 12-11–15 失败排查、真实订单刷新、数据内容验收、指标/卡片预览、Webhook 配置检查 |
| P2 独立 Scheduler 激活 | PASS | 18:25:33 启动；单实例；LS9M1 launch；时区与触发规则；外部旧调度依赖 NONE |
| P3 上市日四轮生产验收 | PASS | 20:00–23:00 四轮全部刷新、计算、卡片、飞书 Webhook 回执成功 |
| 收尾停止 | PASS | 23:17:30 SIGTERM；23:17:33 日志“调度器停止”；无残留进程 |

### P1：真实刷新与预览

- 2026-12-17 18:17:51–18:18:16 通过受管 Job `data_refresh_order_data` 执行真实刷新，run id `data-refresh-order-data-20261217T181751-5d6a4ae9`。
- 订单行数 566,699 → **567,863**（+1,164）；`data_asof` 2026-12-17 08:38:53 → **17:56:11**；parquet mtime 08:49:22 → **18:18:12**；sha256 `bf729004…` → `f387086b…`。
- 源 CSV 18:18:04 更新，5,134 行、35 列、`Order Number` 无重复；源 CSV 的最大 `Intention Payment Time` 与落盘 `data_asof` 一致（17:56:11）。
- `data_validate` exit 0，16 个登记数据集 OK；`order_number` 无空、无重复。刷新走办公网 Tableau DNS 失败 → 移动链路自动回退成功。
- 18:19 的 `vehicle_sales_monitor --dry-run` 预览成功：LS9M1 / launch、累计锁单 2、留存锁单 1、测试单 46；卡片为 `msg_type=interactive`（blue header + `lark_md` div + note）。
- `--dry-run` 不进入 `_send`；未发送测试消息。freshness gate 为 2 分钟，`--as-of` 预览会跳过 gate，不能用来替代数据新鲜度验收。
- 发布通道为 `feishu_webhook`：`vehicle_sales_monitor._send` → `notify(provider_name="feishu_webhook")` → POST `FS_WEBHOOK_URL` 群机器人；不是 `feishu_app`。Webhook 配置存在且格式正确；具体群名/成员在未发送时无法独立核验（P1 记 UNVERIFIED）。

### P2：独立 Scheduler 激活

- 启动命令：`env TZ=Asia/Shanghai caffeinate -i make sales-scheduler SERIES=LS9M1`；实际 Python：`.venv/bin/python jobs/scheduling/sales_scheduler.py --series LS9M1`。
- 启动 18:25:33 CST；PID：make **42517**、caffeinate **42518**、Scheduler Python **42519**；工作目录为仓库根；Git HEAD `4ae44f85abdc0960b63dceb140d97f2762fd416a`。
- 单实例：启动前无 `sales_scheduler` 进程；启动后仅 PID 42519；`launchctl list` 无已加载的 mashang Scheduler；5 个历史 `local.mashang.scheduler.*` 均未加载；`crontab` 无匹配；DSH 原生 schedule 无 LS9M1 任务。
- 时区：系统 `/var/db/timezone/zoneinfo/Asia/Shanghai`，子进程 `TZ=Asia/Shanghai`。`pmset -g` idle sleep 为 1 分钟，使用 `caffeinate -i`；`pmset -g assertions` 看到 `PreventUserIdleSystemSleep`。
- 预期触发：20:00、21:00、22:00、23:00（按 `due_actions` 实算）。当日 key day 来自 LS9M1 的 `end=2026-12-17`；`key_day_hours=[20,21,22,23]`。
- launch 阶段：`phase_of("LS9M1", 2026-12-17) == "launch"`；`--phase presale,launch` + `--series LS9M1` 只得到 LS9M1 / launch。
- 外部旧调度依赖：**NONE**。
- 详细记录：[P2 验收报告](../../workspace/scratch/p2-activation-20261217/P2_ACCEPTANCE_REPORT.md)（本地验收证据，Git 忽略）。

### P3：四轮生产结果

| 轮次 | 计划 → 实际触发 | refresh 完成 | data_asof | rows（增量） | 累计锁单 | 留存锁单 | 发布 |
|---|---:|---:|---:|---:|---:|---:|---|
| 20:00 | 20:00:00 → 20:00:01 | 20:00:19.360789 | 19:57:17 | 568,574（+711） | 2 | 1 | ✅ Webhook 成功 |
| 21:00 | 21:00:00 → 21:00:04 | 21:00:23.306775 | 20:57:05 | 568,972（+398） | 331 | 328 | ✅ Webhook 成功 |
| 22:00 | 22:00:00 → 22:00:04 | 22:00:24.054548 | 21:56:15 | 569,234（+262） | 530 | 527 | ✅ Webhook 成功 |
| 23:00 | 23:00:00 → 23:00:00 | 23:00:21.875642 | 22:56:18 | 569,476（+242） | 655 | 652 | ✅ Webhook 成功 |

- 四轮均 `refresh_order_data exit=0`、`data_validate exit=0`、monitor `active 1 个，成功 1，失败 0`；每轮日志出现一次 `✅ 飞书消息发送成功`，共 4 次，无失败。
- `✅ 飞书消息发送成功` 是 `_send()` 在 `notify(provider="feishu_webhook")` 返回 `ok=True` 时打印，等价于 Webhook HTTP 200 且响应 `code=0`；不是单凭 Scheduler exit code。未取得 message_id，客户端界面因会话锁定未做可见性二次确认。
- 数据累计：569,476 行、`data_asof=22:56:18`（23:00 的 data_asof 列 `deposit_payment_time`，之前为 `intention_payment_time`）、`lock_time` 最大 22:56:13、sha256 `5430ce150ce2d6d22dd4b6d247adaa9e75c00a5e3a0f1da85b0fc92e674a43ae`。
- 23:00 指标：累计锁单 655、留存 655、留存锁单 652、小订转大定 654、预售留存 4,769、小订池 4,776、退订 7、测试单 57；`order_type` 0/655（未回填，卡片按规则降级展示）。版本结构：66 Ultra 骁遥 314、52 Ultra 骁遥 263、Hyper 58、52 Ultra 航盾 17。
- 20:00 后首批锁单进入数据：21:00 峰值小时 20:00（329 单），22:00 为 342 单；23:00 峰值仍为 20:00 342 单。
- 详细逐轮证据：[P3 验收报告](../../workspace/scratch/p2-activation-20261217/P3_PRODUCTION_ACCEPTANCE_REPORT.md)、[p3_rounds.jsonl](../../workspace/scratch/p2-activation-20261217/p3_rounds.jsonl)。

### 停止与收尾

- 23:17:30 向 PID 42519 发送 SIGTERM；23:17:33 记录“调度器停止”，exit 0；23:17:34 进程消失，caffeinate assertion 释放。
- 2026-12-18 06:45 复核：无 `sales_scheduler.py` / `scheduler_service.py` / caffeinate 进程，最后日志止于 23:17:33，无后续 08:50 触发。
- 归档证据：`workspace/scratch/v3-production-activation-20261217/`（索引与校验和，含 P0–P3 指针）；原始 P1/P2/P3 证据目录在 `workspace/scratch/p1-activation-20261217/` 与 `workspace/scratch/p2-activation-20261217/`；`.local/` 日志、`data/production` 均按项目规则保持本地，不提交。

## 已发现但本轮未修复的生产可靠性问题

1. **`dataset_registry.json` 未随 Scheduler 的 `order_data` 刷新更新。** Scheduler 的 `refresh_order_data` 直接调用 `order_data_to_parquet.py`，未写运行时登记表；20:00–23:00 后登记表仍是 18:18 的 `generated_at`/rows 567,863/`data_asof=17:56:11`，而 parquet 已是 569,476/22:56:18。依赖登记表取数的下游会看到旧状态。最小修复：刷新成功后调用 `update_all_datasets --write-registry`（或等价登记表写入），不改业务口径；本轮未改。
2. **`caffeinate -i` 未阻止合盖睡眠（Clamshell Sleep）。** 2026-12-17 22:26:28–22:43:11 系统睡眠 1003 秒；Scheduler 在 22:43 唤醒后仍正常执行 23:00 轮，四轮无缺失，但若合盖跨过整点可能漏轮。后续需更可靠的防休眠策略/运行约束（或明确不合盖）。
3. **Tableau 办公网 DNS 链路不稳定。** 四轮均先出现办公网 DNS 失败，再移动链路回退成功；依赖回退保证本轮成功，后续应把该链路健康检查纳入硬告警。P1 前 12-11–15 的 `--once` 失败日志未保留子进程错误文本，未能唯一归因（本轮确认当前回退成功）。
4. **`svc` 仍不能只读发现无监听端口的外部 Python 进程。** `kind="process"` 强制 port 并依赖 `lsof` 监听表；`sales-scheduler` 无端口，因此不能按 `dsh-web` 方式纳入统一状态。最小方案是新增只读 `kind="observed"`（pidfile + `ps` 命令行/cwd 校验）并拒绝 up/down；本轮未实施。
5. **Webhook 交付只有 API 成功回执，无 message_id/客户端二次确认；** 群名/成员无法在未发送时独立核实。P1 的发布目标记 UNVERIFIED；P3 的 4 次发送以 `✅ 飞书消息发送成功`（provider ok）为证据。后续可考虑保留 message_id（如改用可回执通道必须另行授权，不能擅自切换渠道）。
6. Scheduler 的 `--once` 路径 `run_once` 刷新失败时不写子进程错误摘要；本轮未能补齐（不影响已验证的定时路径）。P0 静态检查还确认：无跨进程锁、无补跑、按分钟触发，长期无人值守前应补充。
7. `order_type` 在上市首日仍为 0/655（未回填），卡片按规则显示“order_type 未回填”，用户车子计数为 0；需等字段回填，不是本轮阻塞。

## 归档与文档

- 全套证据索引：`workspace/scratch/v3-production-activation-20261217/README.md`
- P1 报告：`workspace/scratch/p1-activation-20261217/P1_ACCEPTANCE_REPORT.md`
- P2/P3 报告：`workspace/scratch/p2-activation-20261217/P2_ACCEPTANCE_REPORT.md`、`P3_PRODUCTION_ACCEPTANCE_REPORT.md`
- 生产四轮日志快照：`workspace/scratch/p2-activation-20261217/scheduler_2026-12-17.log.snapshot`
- 运行时真实日志：`.local/logs/scheduler/2026-12-17.log`；生产数据：`data/production/order_data.parquet`（均为本地，Git 忽略）
- 本报告纳入文档索引：[docs/README.md](../README.md)

## Git 提交建议

本轮文档改动与验收记录在 Final Closeout 时尚未提交。见 `workspace/scratch/v3-production-activation-20261217/GIT_COMMIT_PLAN.md`（一次文档 commit，不改 Scheduler/业务代码；不纳入已忽略的 `.local`、`data/production` 或 `workspace/scratch` 运行证据）。

## 最终结论

**V3 Production Activation 最终验收：PASS。** `mashang-service` 已证明具备项目内部独立生产调度能力：本次 LS9M1 四轮调度完整完成数据刷新、指标计算、卡片生成和飞书 Webhook 发布，且临时实例已安全停止。长期无人值守、监控告警、故障恢复与上述可靠性项仍属后续 Production Hardening，不在本轮范围。
