# 仓库内使用指南

以下路径相对 mashang-service 根目录。先读 AGENTS.md、docs/共享规范/data_dictionary.md、data/contracts/schema.md 和 knowledge/metrics/metric_definitions.md。

## 数据与连接

只读 data/production/order_data.parquet。用 `make data-status` 检查快照，再核对目标事件字段最新时点、日期断档和异常。状态摘要可能展示小订支付时间，不能替代锁单覆盖检查。北京时间按 [开始日零点, 结束日次日零点) 过滤。当日注明未完结，超出覆盖不报零。缺数据时说明缺口。Tableau 订单刷新由 jobs/config/jobs_config.json 的 data_refresh_order_data 另行授权，插件不执行。

## 口径与适用入口

- 新增订单按 knowledge/metrics/metrics.json 的“订单计数”使用 order_create_date 和 count(order_number)。可用 pandas 按需读列。先检查空值与重复，出现异常说明原始计数与去重差异。用户只说“订单”且语境可能指小订、大定或锁单时先澄清。
- 锁单按 lock_time 对 order_number 去重，行数不符先审计。车系 series、车型 product_name、代际 series_group_logic 分开。上市日取 knowledge/rules/business_definition.json 的 time_periods.{代际}.end 或 knowledge/rules/order_scope.py 的 launch_day()。固定截止日用显式起止，--since-launch 延伸到今天。
- 单日锁单总量优先用已登记 Job：`python -m jobs.cli --job daily_lock_count --job-param date=YYYY-MM-DD --format json`，已知日期直接调用，不必先 `--list` / `--describe`；只有契约不确定时才 `--describe daily_lock_count`。该 Job 只暴露 `date`，不支持车系、车型、城市或日期区间过滤；需要这些过滤时用下面的直接 CLI，并说明它不是已登记 Job 入口。daily_lock_count.py 优先匹配代际键，其余按车系。两个分布脚本直接筛 series。若要求按代际分布，复用 operators/series_group_logic.py 的 apply_series_group_logic(df, bdef)，从仓库根导入 operators.series_group_logic，再按代际列筛选。
- 城市默认 license_city，门店城市另用 store_city。分布脚本默认 Top 10，分组会跳过缺失值。全量分析核对未知组、跨组重复和总体分母。车型脚本指定车系后按 product_name 分组，优先读 result.dimensions，表格列名可能仍为 series。
- presale_intention_funnel.py 按代际、预售窗口和截止日重建，默认剔除测试单。这里的纯留存指未退意向金且未锁单，可能含已转大定。不可直接套用其他留存指标。

按同一批订单追问时，使用 `operators.lock_sample.lock_sample` 固定时间、车系或代际与筛选条件。按代际传入 `selector="generation"` 和对应版本的 rules。用 `count_locks(sample)` 核对总量，用 `lock_distribution(sample, "license_city", include_unknown=True)` 保留空城市。跨城市重复须先查明再解释贡献。两个发布分布入口沿用已知组分母。

## 本地只读示例

从仓库根使用 .venv，按问题替换参数。检查退出码、status、errors、warnings、scope 与 result，异常或部分成功须说明缺口。无 --output 时只消费标准输出。已登记的只读 Job 是 Agent 常规执行的首选入口；`daily_lock_count` 只覆盖全量单日口径，下面的多条件脚本仍是未登记 CLI。

```bash
.venv/bin/python -m jobs.cli --job daily_lock_count --job-param date=2026-12-13 --format json
.venv/bin/python apps/cli/orders/daily_lock_count.py --date 2026-12-13 --series LS8 --format json
.venv/bin/python apps/cli/orders/lock_distribution.py city --start-date 2026-12-07 --end-date 2026-12-13 --series LS8 --limit 500 --format json
.venv/bin/python apps/cli/orders/lock_distribution.py model --date 2026-12-13 --series LS8 --format json
.venv/bin/python apps/cli/orders/presale_intention_funnel.py --series LS8 --as-of 2026-12-13 --format json
```
