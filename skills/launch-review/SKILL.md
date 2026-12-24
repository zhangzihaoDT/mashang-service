---
name: launch-review
description: 单代际车型上市复盘，按完整观察日核验上市、产品、转化、渠道、交付五模块 21 项指标，附年龄及上牌城市等级画像。只读本地数据。
---

# 车型上市复盘

## 明确范围

先确认代际与北京时间最后完整观察日。按 knowledge/rules/business_definition.json 的 series_group_logic 和 time_periods 确认代际，车系有多个代际时澄清。追问继承未改变的条件。跨代际等日龄节奏对比用 vehicle-launch-deep-dive。锁单数据允许观察日结束前最多 30 分钟无新增锁单事件（`max(lock_time) >= 观察日次日 00:00 - 30 分钟`），仍可执行；实际锁单截止时间与容差须随结果披露，超过 30 分钟按不完整日停止。

从仓库根目录直接执行，替换两个参数。

```bash
.venv/bin/python -m jobs.cli --job launch_review --job-param generation=LS9M1 --job-param as_of=2026-12-22 --format json
```

仅使用本地已授权数据。Job 读取运行时登记和定义版本，禁止自动刷新、发消息、写报告或输出订单和身份明细。

## 先核验，再解释

1. 看外层 status 和 summary_json.status。外层非 ok 或内层 error 时报告 errors 并停止，禁止沿用旧数。partial_success 逐条检查 warnings、各指标 reason 和缺失数据集。读取 summary_json，避免使用可能截断的 output。
2. 记录 scope 中的数据截止、刷新状态、定义摘要和时间窗。正式上市日来自定义，上市开放时刻取 launch_open，观察日含当日，end_exclusive 不含。历史查询使用当前快照回看事件，属性可能已经回填。
3. 读取 result.modules 下各项 status、data、reason，按 result.summary 汇总 PASS、PARTIAL、FAIL。空值留空并解释，比例乘 100 展示。profiles.age 和 profiles.city_tier 单列，不计入 21 项。无可比基准时只描述事实。

## 21 项核心指标中文名称

本表是上市复盘报告指标名称和编号的唯一来源。按 `result.modules` 下的字段路径匹配，按编号展示。摘要卡片、正文、图例、图表标题、表头和附录引用指标时逐字使用表中中文名称，保留大小写，不缩写、不改名。报告生成脚本直接读取本表，不另存名称清单。

观察窗口、代际、用户车范围、单位与分母写在副标题、坐标轴或图注。分群和配置维度单列，分析问题或结论写在说明中。年龄与上牌城市等级为补充画像。缺数时保留原名并注明原因，字段无法匹配时先核对契约，不自行命名。

| 编号 | 字段路径 | 中文名称 |
| --- | --- | --- |
| 01 | `launch.presale` | 预售订单量 |
| 02 | `launch.locks` | 上市累计锁单 |
| 03 | `launch.presale_lock_rate` | 小订转化率 |
| 04 | `launch.launch_day_intention_share` | 上市当日小订占比 |
| 05 | `launch.launch_day_intention_locks` | 上市当日小订转锁单 |
| 06 | `product.gender` | 车主性别分布 |
| 07 | `product.repurchase` | 老用户复购率 |
| 08 | `product.versions` | 版本分布 |
| 09 | `product.config_selection_rate` | 配置选装率 |
| 10 | `product.config_preference_ranking` | 配置偏好排名 |
| 11 | `product.competitor_tp` | 核心竞品TP |
| 12 | `product.competitor_mix` | 核心竞品Mix |
| 13 | `conversion.leads` | 下发线索量 |
| 14 | `conversion.drives` | 试驾量 |
| 15 | `conversion.drive_rate` | 试驾率 |
| 16 | `conversion.lead_to_lock` | 线索到锁单周期 |
| 17 | `channel.active_store_count` | 活跃门店数 |
| 18 | `channel.city_coverage` | 城市覆盖率 |
| 19 | `channel.store_locks` | 店均锁单量 |
| 20 | `channel.store_age` | 新老门店锁单分布 |
| 21 | `delivery.lock_to_delivery` | 锁单到交付周期 |

## 五模块分析顺序

- 上市。先核对 scope.order_scope。预售池按支付时间从预售开放到上市自然日结束，按订单号去重，剔除测试单，保留空类型及其他类型。禁止先按用户车筛选小订。小订转化率用池内从支付至观察日末已锁的用户车数除以全部小订数。全类型锁单仅用于核对。上市累计、当日新增、预售转锁和直接锁单均限正式开放后的用户车。
- 对比时列上市日前、上市当日两批的小订量、占总池比例、截至观察日已锁用户车数及各批转化率。上市当日小订转锁单含跨日转化。核对两批小订及转锁分别加总，另列订单类型缺失量。预售池内开放前已锁的用户车计入预售转化，不计入上市锁单。核对全类型已锁、已转大定未锁、退订未推进、待转化之和等于总池。
- 产品。以 retail_locks 为用户车母集。车主性别按已知样本计算，另报未知率。06 后紧接两张用户画像图：车主年龄分布用 `owner_age`（按锁定年份减年龄推出生年，占比以已知车主年龄为分母），Top10 城市分布用 `license_city`（沿用 `apps/orders/user_profile.py` 的 `norm_city` 归一，按 LS9M1 锁单量取 Top10，同量依次按 LS9M0 锁单量、城市名）。补充画像的年龄仍用 `buyer_age`，须标为购车人年龄，不能与 `owner_age` 混写。复购 v3 核对目标母集、共享手机号剔除和有效分母。版本含未分类。上牌城市按 license_city 和第一财经 337 城市原始分级（granularity=official）分列一线、新一线、二线、三线、四线、五线及未知，占比以全部用户车锁单为分母。逐车列出最新可用月、上险量、加权 TP 元价和 sub_model 份额，未匹配留空，不用近名替换。上险份额与本品锁单份额口径不同。
- 配置选装率与配置偏好排名只计两项。外饰、内饰、轮毂、选装包等按维度分别展示，每项先列有效订单数、覆盖率、缺失与冲突，再按已知订单占比列出选择及名次。布尔项用“含”占比。各代际按实际记录和配置语义确定维度，未出现的维度不补行、不判缺失。已出现维度有缺失或冲突时标记 PARTIAL，全部无可用维度时标记 FAIL。配置记录不能证明用户主动付费。
- 转化。全网从上市自然日起汇总下发线索、试驾和同期试驾量除以下发线索量，不能归因到目标代际。线索到锁单按 first_assign_time 折天，同时看均值、中位数、缺失和逆序。
- 渠道。先报活跃门店数，按门店城市分列一线、新一线、二线、三线、四线、五线及未知的门店数和占比。对比时列各档家数差额。合计与近 30 天有效门店分母核平，再核对 337 城覆盖。店均分母保留零锁单门店。按观察日与门店最早开业日的自然日差固定分为 0–30、31–60、61–90、91–365、366 天及以上五档，含两端。第 365 天仍在第四档。五档门店数合计等于活跃门店数，五档锁单之和加未归属量须等于用户车锁单量。分档占比仅用有效门店内锁单。
- 展示规则。仅当所有对比对象的「未知」数量均明确为 0 时隐藏该行。任一侧有值则整行保留，缺失不能当零。其他零值档位照常展示，分母与核对总量不变。上牌城市等级和活跃门店城市等级单期使用 display_rows，对比使用完整 rows 或 tier_rows 调用 display_tier_rows 后按等级对齐。
- 交付。报告已交付有效样本和覆盖率，均值与中位数只描述截至观察日已交付订单。缺交付日期不等于全部待交付。排除试驾转锁单率及库龄与版本交叉分析。

先给结论和主要缺口，再按模块列数字、分母与限制。口径和异常语义见 [算子说明](../../docs/launch_review.md)。

## 两期等日龄图表报告

只在要求两期完整对比报告时，分别按上面的只读命令取得两份 JSON，再调用 Diagram V2。单期 Job 保持只读，以下报告命令仅写本地成果。

```bash
.venv/bin/python -m support.reports.launch_comparison --baseline baseline.json --baseline-name LS9M0 --current current.json --output workspace/outputs/reports/comparison.html --p2
```

示例使用 LS9 作为 LS9M0 的代际键，显示名按任务替换。核对来源、定义、等日龄、外层状态及两期业务状态。按 [Diagram V2](../../support/diagram/README.md) 检查构建回执与 warnings。各环节相对规模的分母是同环节基期量，不能据此推算逐客转化率。交付单文件 HTML，内部保留 .charts.json。缺少新增聚合字段的旧契约不可与新契约混用。图表使用 `--p2`；报告壳按 [报告视觉规范](../../docs/共享规范/report_visual_system.md) 的智己报告版（IMM Research）执行。

**2026-12-24 成稿基线**：[LS9M1_上市复盘_D7_对比LS9M0.html](../../workspace/outputs/reports/LS9M1_上市复盘_D7_对比LS9M0.html)。这是「智己报告版（IMM Research）+ Raccoon V2.0-P2」的基线；同目录的 `_V2_P2.html` 是过渡版。结构、图表类型、两列网格、图号顺序、竞品 PK 周对比（上市周为主条形、预售周为参照）、±10.0pp 共同量程和数值格式，以 [报告基线](references/report_baseline.md) 为准。后续同类报告沿用该版式；不要把它当数据模板。
