# 预测资产普查与统一预测评价体系建议

普查时间：2026-12-22（只读代码与数据登记表，未刷新数据、未运行预测、未改写生产资产）

## 一、结论

- 项目内没有“零售销量预测”模型。现有预测资产集中在三件事：**锁单量预测**、**开票月度预估**、**悬置锁单最终开票概率（ELOE）**。
- 每天《每日业务数据观察》里的“预测锁单数”来自生产算子 `operators/mature_lock_prediction.py`（三段式线索成熟度），**不是** `structured_business_forecast.py`。
- 只有“锁单成熟度模型”有一条较完整的滚动原点回测链路；结构化锁单预测和开票预估没有独立的完整回测报告。现有各脚本对 Bias 的正负号、验证时点和口径并不统一。

## 二、资产清单

### 1. 锁单：每日观察用的成熟度预测（生产）

| 项 | 内容 |
|---|---|
| 入口 | `operators/mature_lock_prediction.py`；`apps/sales_monitor/skills_order_observation_daily.py` 的 `get_predicted_lock()` 调用；指标登记为 `预测锁单数` → operator `mature_lock_prediction` |
| 目标 | 某个 `Assign Time` cohort 的最终 30 日锁单数，字段 `预测30日锁单数`；日报中展示为“预测锁单数”，并与当日实际锁单计算达成率 |
| 数据 | `data/production/assign_data.csv`：下发线索数、下发线索当日锁单数（门店）、7 日锁单数、30 日锁单数；日期用 `Assign Time 年/月/日` |
| 算法 | 三段式成熟度：`age>=30` 用原始 `lock30`；`7<=age<30` 用 `lock7 / r7`；`age<7` 用 `0.5 × 线索数×avg_30d_rate + 0.5 × lock0/r0`。r0、r7、avg_30d_rate 用快照中最近 24 个月、已满 30 天的成熟 cohort 合计值计算 |
| 输出 | 预测点值，无区间；`daily_rows` 带 `预测方法`、cohort 年龄和原始值 |
| 评价现状 | 由 `workspace/research_scripts/lock_predict_backtest.py` 做滚动原点回测；详见下文 |

注意：该算子以数据中的最大 `Assign Time` 为“快照日”计算 cohort 年龄，没有 `as_of` 参数。做历史回放不能直接拿它回算过去日期，否则会用到该日期之后才成熟的数据；应使用回测脚本里按 `as_of` 截断的 `compute_rolling_rates` / `predict_one_day_v3`。

### 2. 锁单：结构化业务预测（研究）

| 项 | 内容 |
|---|---|
| 入口 | `workspace/research_scripts/structured_business_forecast.py`；输入由 `workspace/research_scripts/build_daily_matrix.py` 生成；Make 目标 `lock-forecast` |
| 目标 | 全公司总量：未来 N 天（默认 28 天）的锁单合计/日均；指定 `--target-month` 时输出“月初至 as_of 实际 + 剩余日期预测”的整月锁单量 |
| 数据 | 默认 `workspace/scratch/index_summary_daily_matrix.csv`。由 `order_data` 按 `lock_time` 统计 `order_number` 去重日锁单，加 `assign_data` 的日线索数；外连接后缺失日填 0；再算 30 日/7 日滚动锁单率（滚动锁单合计 ÷ 滚动线索合计） |
| 算法 | 核心恒等式 `lock_orders = leads × lock_rate`。用 `business_definition.json.time_periods` 将日期分为 `activity_high_eff / activity_low_eff / weekday / weekend`；365 日历史窗口内按 regime 取 leads、lock_rate 的 p10/p50/p90，叠加 30 日窗口的正向线性趋势；另有 8000 次 regime 分层 bootstrap 和 mode；输出多套情景（quantile、bias-corrected、bootstrap、month）。月度模式再叠加 Gamma–Poisson 的日历 regime 后验（工作日/周末分别更新） |
| 评价现状 | 仅有 `_compute_bias_correction()` 的滚动回看：历史锚点预测 p50 对比真实合计，算 bias_rate 并乘 `1 - bias_rate` 到各分位；不是完整 WAPE/区间覆盖率报告，未发现独立回测报告 |

**当前输入时效风险**：默认矩阵实际最大日期为 **2026-09-07**（1637 个日期列，2021-11-11 起）；数据登记表当天显示 `order_data`、`assign_data` 的 `data_asof` 已到 2026-12-22。`build_daily_matrix.py` 没有接入 Make/自动刷新，`make lock-forecast` 默认用今天作 `as_of`，在矩阵未重建时会因 `as_of > 样本最大日期` 失败。因此使用前必须先重建矩阵。

**口径注意**：矩阵里的 `lock_rate` 是“滚动 30 天锁单合计 ÷ 滚动 30 天线索合计”的流量近似，不是按线索 cohort 归属的 30 日转化率；锁单量取自 `order_data` 的 `lock_time`，且未见排除退订。它与成熟度模型的 `assign_data` “下发线索30日锁单数”不是同一个实际值口径，不能直接混合比较 WAPE。

### 3. 开票：月度预估（研究）

| 项 | 内容 |
|---|---|
| 入口 | `workspace/research_scripts/invoice_monthly_forecast.py` |
| 目标 | 目标月开票总量 = 月内已发生开票 + 剩余日期预计开票（开票事件时点用 `invoice_upload_time`） |
| 数据 | `data/production/order_data.parquet` 的 `lock_time`、`invoice_upload_time`；按锁单日汇总 |
| 算法 | 用成熟 cohort 构建经验条件概率 `P(未来 r 天开票，已知已等待 w 天仍未开票)`，默认训练 2024-01-01 至 2025-06-30；截断 w≤365、r≤93。把月份内剩余开票拆成“历史锁单延续开票”和“未来新锁单当月开票”。锁单侧可接 `--lock-forecast-json`（读取结构化预测的日历后验）、`--lock-regime`（mode/p50/p10/p90 + 行内 Gamma–Poisson）或近 30 日均值 |
| 输出 | 点估计 `total_estimate`，无区间 |
| 评价现状 | 脚本内无回测/误差指标。默认训练窗口固定；若要历史回放，需先按 as_of 截断训练集，否则会用到未来锁单 |

**实现风险（需核实修复）**：`main()` 的“历史锁单延续开票”从 2024-01-01 起遍历每日锁单数并乘条件概率，但未先剔除 `as_of` 之前已经开票的订单；条件概率的分母是“已等待 w 天仍未开票”的 risk set，直接乘全部锁单存在重复计算已开票订单的风险。该点影响模型口径，建议列入评价前修复清单。

### 4. 交付：有效锁单当量 ELOE（生产算子 + 研究验证）

| 项 | 内容 |
|---|---|
| 入口 | `operators/effective_locked_orders.py`；`operators/inventory_state.py` 的 point-in-time 重建；`workspace/research_scripts/stalled_order_forecast.py`；`backlog_rate_trend_report.py`、`launch_risk_snapshot.py`、`apps/sales_monitor/current_state_diagnosis.py` 为下游 |
| 目标 | 对当前“已锁单、未开票、未退订”池逐单预测最终是否开票，汇总 ELOE = Σ P(最终开票，条件为当前状态)；派生 Backlog 有效率、风险暴露量、预测最终交付率 |
| 数据 | `order_data` 的 `lock_time`、`invoice_upload_time`、`apply_refund_time`、`actual_refund_time`、`series`；已开票/已退订视为确定结局，仍悬置的走模型概率 |
| 算法 | landmark/conditional outcome curve：P(最终开票，条件为账龄 t)（Age-only）或 P(最终开票，条件为账龄 t 与车系 s)（Age×Series，默认）；车系曲线按 n/(n+30) 向全局曲线 shrinkage。训练窗口默认过去 365 天且锁单至少满 120 天才纳入；账龄超过 120 天回退到曲线末端概率。代码明确这不是 cause-specific hazard/CIF 竞争风险模型 |
| 评价现状 | `stalled_order_forecast.py --validate` 在训练窗口内按 lock_time 做 80/20 时间切分，在账龄 7/30/60/90 天算 Brier、LogLoss、校准差（predicted mean − actual rate）；没有计数级 WAPE、Bias 或区间覆盖率 |

ELOE 是**概率预测**，不能用 MAE/WAPE 作为主指标；应单列校准与概率评分。

### 5. 回测和重复入口

- `workspace/research_scripts/lock_predict_backtest.py`：成熟度模型的主要回测资产。滚动原点使用当时可见的数据和 24 个月成熟基准，预测 `cohort_actual_30_lock`；有两个简单基线（最近 4 个同星期成熟 cohort 的中位数、滚动 30 日成熟转化率 × 当日线索数），并含上市生命周期事件增强变体 C1–C3。
- 现有回测报告 `workspace/outputs/reports/lock_predict_backtest.html`（2026-12-16 生成）：数据截止 2026-12-14，成熟样本 N=1384，MAE 39.3，WAPE 26.3%，Bias -2.7%（高估），最佳简单基线 WAPE 48.2%；报告显示 8 项阈值仅 1 项达标。
- 关键错位：回测对 `evaluation_eligible` cohort 的预测时点取 `as_of = cohort_date + 7 天`，所以正式评分几乎全部是“账龄 7 天”的 `lock7 / r7` 分支；`age<7` 的加权分支与实际日报通常使用的账龄 1 天场景**没有进入正式评分**。这个 26.3% 不能当作日报“预测锁单数”的实际准确度。
- `workspace/research_scripts/cohort_forecast.py`：只是调用注册算子 `预测锁单数` 的薄封装，不构成独立模型；无自有回测，结果还有 partial contract 的降级语义。
- `workspace/research_scripts/build_daily_matrix.py`：结构化预测的输入预处理；不是模型。
- `market_state_assessment.py`、`shock_detector_*`、`historical_opportunity_validation.py` 属于市场机会/事件分类与验证，不是连续销量预测，不纳入本次销量预测评分。

## 三、口径清单（统一前必须钉死的字段）

| 维度 | 现状 | 建议统一规则 |
|---|---|---|
| 预测对象 | 至少三种：`订单分析.锁单数`（order_data，按 order_number 去重、lock_time）；`下发线索30日锁单数`（assign_data，按 Assign Time 汇总）；`开票数`（order_data，invoice_upload_time）；ELOE 概率（order_data 悬置池） | 每个评分卡只针对一个 target；不得把 lock_time 订单锁单与线索归属的 30 日锁单混为同一“锁单数” |
| 时间 | assign 日、lock_time、invoice_upload_time 并用；没有统一 `forecast_vintage` | 每条预测统一记 `cutoff_date`（可用数据截止）、`issue_date`、`target_period/horizon`、`target_key`（日期/cohort/月/订单） |
| 粒度 | 全公司日总量 / 全公司月度 / cohort 日度 / 单订单概率 / 车系（仅 ELOE） | 至少按目标粒度直接评分；不要用“平均日误差”替代月度合计误差，反之亦然 |
| 成熟/删失 | 成熟度模型只保留满 30 日的 cohort；ELOE 用 120 日成熟限制 | 只在 outcome 已成熟、且在 as_of 时可见的样本上评分；记录未成熟被排除数 |
| 退订 | 结构化日锁单模型未见剔除退订；ELOE 明确区分退订 | 所有点预测口径明确“是否剔退订”，同口径比较；统一以指标登记的定义为准 |
| 区间 | 只有结构化模型有 p10/p50/p90；其他点预测无区间；没有任何资产的 coverage 报告 | 点预测不伪造 coverage；需要 coverage 的模型必须先输出并保存区间 |
| 回测切分 | `lock_predict_backtest` 是滚动原点；结构化只有 bias 回看；invoice 无回测 | 全部采用滚动原点/时间外验证，time-blocked，禁止随机切分；模型参数与阈值冻结后评分 |

## 四、统一预测评价体系建议

### 4.1 统一预测台账

每次预测落一条（或一组）可回放的记录：

`prediction_id, model_id, model_version, target_name, grain, cutoff_date, issue_date, horizon, target_period, entity_keys, forecast_type(point/interval/probability), point_forecast, p10, p50, p90, probability, config_hash, data_snapshot, n, status`

实际值单独一张表，按 `target_key + target_version` 对齐。没有台账、只打印 JSON 的结果无法参与同口径评分，也无法审查是否偷看了未来。

### 4.2 回测协议

1. **滚动原点 walk-forward**：每个 cutoff 只用该时点可获得的数据和当时已成熟的标签；回测时间窗覆盖完整业务周期，并分别报告。
2. **按业务实际发车时点评分**：日报的预测锁单数要按日报实际运行时 cohort 的年龄（通常 1 天）评分；月度预测按月初剩余天数/提前期分桶。不能用另一个 horizon 的分数代替。
3. **固定版本、固定评分集**：模型配置、特征窗口、先验强度、阈值、样本集都事先冻结；不能用同一评估集反复调参后当作样本外成绩。
4. **必须有简单基线**：历史同星期、滚动成熟转化率、近 30 日均值、上月实际等任选最强者；模型必须与同一个最佳基线比较。现有回测中的“滚动转化率基线”和“历史同星期基线”可作为模板。
5. **报告样本与不确定性**：`n`、实际总量、时间范围、被排除的未成熟/缺失数；对 WAPE 差值建议按周/月做 block bootstrap 给出区间。`n<30` 的结果只能标“观察中”，不用于上线判定。

### 4.3 指标定义（全项目统一）

对每条已对齐的预测 i，记实际值 `y_i`、点预测 `f_i`，统一用：

```text
e_i = y_i - f_i                           # 正数 = 低估，负数 = 高估
MAE   = mean(|e_i|)                       # 与目标同单位；只用于同一粒度的绝对误差解读
WAPE  = sum(|e_i|) / sum(y_i)             # 主准确度指标；sum(y_i)=0 时记 N/A，不记为 0
Bias  = mean(e_i)
Bias% = sum(e_i) / sum(y_i)               # 正数 = 系统性低估；= 现有 lock_predict_backtest 的 bias_pct
Coverage@80 = mean(1[L_i <= y_i <= U_i])  # 只用真实的 80% 预测区间，L/U = p10/p90；无区间则 N/A
```

补充规则：

- `Bias%` 的全项目符号必须统一为“正=低估”，并在报告表头写出来。现有 `structured_business_forecast.py` 的 `bias = mean(pred - true)` 是“正=高估”，与 `lock_predict_backtest.py` 相反，必须统一后再比较。
- `WAPE` 是加权总体误差，适合作为跨日期、跨量级的总体主指标；`MAE` 作同单位的辅助诊断。MAPE 不作为统一主指标：实际值为 0 时会被排除，现回测里也有 `mape_excluded` 处理。
- 月度/整体总量预测要在**总量层**算 WAPE 和 Bias，不能把每日误差平均冒充月度预测误差。
- Coverage 还要报告：`lower tail miss = P(y<L)` 与 `upper tail miss = P(y>U)`（80% 区间两侧目标各约 10%）、平均区间宽度/实际值，防止靠极宽区间刷覆盖率；有样本量时用 Wilson 95% 置信区间。
- 区间必须来自联合预测分布（bootstrap 的 period 汇总分位或月度分布的 p10/p90），不能用每日 p10/p90 简单相加。
- 分层主看四类：车系/代际、horizon/提前期（1 天、7 天、每月不同 as_of 日）、regime（工作日/周末/活动期）、上市生命周期阶段（如涉及）。同时报告总体与最差分层的 WAPE/Bias，避免整体平均掩盖失败区间。
- 概率预测（ELOE）不使用 MAE/WAPE/Coverage：用 Brier Score、LogLoss、校准差（平均预测概率 − 实际开票率），按账龄 7/30/60/90 天分层；可另报概率十分位的可靠性。`coverage` 只看有区间的计数预测。

### 4.4 建议的首版验收门槛

门槛最终要按 target/horizon 的历史回测校准，以下是可落地的初版：

1. **准确度**：`WAPE` 必须优于同一评分集的“最佳简单基线”，相对改善 ≥3%；同时满足该资产的历史门槛。锁单 30 日模型可沿用现有 `lock_predict_backtest.py` 的 WAPE≤22%、±20% 命中率≥70% 等已公布阈值（不能把锁单阈值套到开票预测）。
2. **偏差**：`|Bias%| <= 5%`，并对最近 3 个月滚动检查；整体为零但某 regime 持续偏差应单独报。
3. **区间**：有 p10–p90 的模型要求 `Coverage@80` 经验值在 75%–85%，两侧漏报各在 5%–15%，并同时报告区间宽度；无区间就不允许用“coverage 通过”验收。
4. **稳定性**：关键分层的 WAPE 不能比基线恶化超过 1 个百分点（可沿用现有事件模型的 `normal_window_wape_degradation_max_pp=0.01`）；任何新模型版本还要过相同时间窗与基线的配对 bootstrap 检查。
5. **数据与样本条件**：完整成熟样本 n≥30 才能做点预测验收；月度总量建议至少 12 个完整月；未达到就标“探索性，不可上线”，而不是放宽阈值。

### 4.5 建议的实施顺序

1. **先统一目标与符号**：把 `锁单量`（order_data 去重口径）与 `下发线索30日锁单数`（assign_data）拆成两个 target；统一 Bias 正负号；在指标定义里标明退订处理。
2. **补生产口径的回测**：成熟度模型按实际 `age=1` 天（以及 0–7 天各分支）重做 rolling-origin；记录每个 `cutoff/as_of` 的预测版本。这优先于继续调阈值。
3. **补结构化预测的完整回测**：使用 `make lock-forecast` 实际采用的默认配置，按 horizon 和 as_of 日期做 rolling origin，评 p50（或 mode）的 WAPE/MAE/Bias，并评 p10–p90 的 Coverage/宽度；先重建 2026-09-07 后缺失的输入矩阵。
4. **补开票预估回测**：先修 `hist_inv` 是否重复计入已开票订单的问题、训练集按 as_of 截断；再加月度 WAPE/Bias（暂无区间先只报“N/A”）。
5. **ELOE 继续用概率评分**：保留 Brier/LogLoss/校准，补一个“基础概率”基线（历史同账龄开票率）并报告提升；不要强行算 MAE/WAPE。
6. **建立统一评分卡与预测台账**，把上面所有指标按同一条 target/horizon 汇总，每月自动产出一次（只读评估，不触碰生产写入）。

## 五、本次普查的事实边界

- 数据登记表生成于 2026-12-22 09:00；`order_data` data_asof 2026-12-22，`assign_data` data_asof 2026-12-22，均由登记表读取。
- 默认结构化预测矩阵最后日期为 2026-09-07；未重建，未用其数据做性能判断。
- 现有回测数值仅引用已有 `lock_predict_backtest.html` 的内容，并非本次重跑结果。
- 本次未修改任何生产数据、规则、指标定义或脚本。
