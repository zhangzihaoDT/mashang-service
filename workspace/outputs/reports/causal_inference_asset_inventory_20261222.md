# 因果推断资产普查

普查时间：2026-12-22（只读检查代码与文档，未刷新数据、未重跑结果）

## 一、结论

- 项目内**没有严格意义的因果识别基础设施**：未发现 DiD、固定效应面板、倾向得分匹配、断点回归、工具变量或随机实验。
- 最接近因果推断的是 1 个探索性合成控制脚本 `ls9_hyper_synthetic_control_impact.py`，以及 1 个反事实基线的增量估算脚本 `launch_rhythm_incremental_analysis.py`。
- 两者都没有可信的因果识别检验：合成控制没有标准权重优化、没有安慰剂/置换/置信区间；基线差值没有平行趋势、显著性检验和不确定性区间，文档也明确说“无法识别若不做上市运营用户何时会买”。
- 其余带“影响/归因/冲击”字样的资产属于描述性对比、算术分解或预测性分类，不应作为因果效应资产使用。

## 二、正式程度最高的资产：LS9 Hyper 合成控制

入口：`workspace/research_scripts/ls9_hyper_synthetic_control_impact.py`

### 2.1 模型与问题

- 研究问题：LS9 Hyper 上市后，LS9 的锁单是否发生变化，变化量（对照反事实）估算多少。
- 处理：默认 2026-07-16（`--treatment-date`，与 `business_definition.json` 的 `time_periods.LS9Hyper.end` 一致）。
- 目标单元：默认 `--target LS9`，即 `order_data.series == "LS9"` 的日锁单；**不含 `LS9Hyper` 这个 series 值**。
- 供体池：默认 LS6、L6、LS8（`--donors` 可改）。
- 数据：`data/production/order_data.parquet`。按 `lock_time` 的日期和 `series` 做日计数，无 `order_type` 过滤；本数据集一行一个 `order_number`，所以 `.size()` 与订单去重计数一致。`assign_data` 只用于第二部分的经营因子分解，不进入合成控制。
- 时间窗：默认 `--start 2026-01-01` 至最新数据；权重基期固定为 2026-06-21 至 2026-07-15（25 天），处理后期从 2026-07-16 起。脚本没有 `--as-of` 参数，运行日的数据版本决定结果。

### 2.2 算法（脚本内叫“合成控制”）

1. 在权重基期内，对每个车系计算星期因子：该星期的均值 ÷ 基期总均值，最小值截到 0.3；用因子做星期去季节化。
2. 计算去季节化后的目标基期均值 `target_base` 和各供体基期均值 `donor_base`。
3. 计算 `ratio = target_base / donor_base`，归一化得 `weights = ratio / sum(ratio)`；反事实按 `weights × donor 序列 / donor_base × target_base` 汇总，再用 LS9 的星期因子加回季节性。
4. `pre_mse/pre_rmse`：比较预处理期实际值与合成值；`ate = actual_post - counterfactual_post`，输出 `avg_ate`（处理后日均）、`cumulative_ate`（累计）和 `lift_pct`。
5. 另一部分是**描述性前后期分解**：`LS9 锁单 = 全量下发线索 × LS9 线索捕获率`，把 25 天上市前窗口到上市后 5 天的日均变化拆成线索量效应、捕获率效应、交互项。脚本明确说这不是合成控制效应中的中介机制识别。

### 2.3 口径与识别边界

- 结果只有点估计和预处理 RMSE；**没有标准误、置信区间、p 值、时间安慰剂、跨供体置换检验**。
- 不是标准的合成控制优化：权重由基期均值比例直接给出，不是在一组约束下最小化预处理期拟合误差；仅 3 个同品牌供体，没有协变量平衡约束。
- 识别假设是“LS9 的反事实走势可由 LS6/L6/LS8 的加权日锁单近似”，但同品牌供体可能受同一流量、上市节奏、替代/蚕食关系影响；脚本也提示同品牌偏差，以及供体可能受到同期其他事件影响。
- 未过滤 `order_type`，与上市节奏增量分析使用的“零售口径”（用户车/NaN）不一致；不同口径下不能直接对比增量。
- `--treatment-date` / `--start` 可改，但权重基期在函数默认值中固定为 2026-06-21~2026-07-15；`plot_results()` 还把处理日线和“Hyper 上市”文字硬编码为 2026-07-16，改参数后图表辅助线可能与计算不一致。
- 脚本自身结论：“探索性准实验分析，结果仅供趋势参考，不构成确定的因果推断。”

## 三、反事实基线型增量估算

入口：`workspace/research_scripts/launch_rhythm_incremental_analysis.py`（`launch_rhythm_incremental_html.py` 仅渲染报告）

### 3.1 研究问题与数据

- 研究问题：历代际上市节奏窗口（预售→上市→权益结束）对车系累计锁单“带来多少增量、贡献多重要”。
- 范围：CM0、DM0、CM1、DM1、CM2、LS9、LS8 七个代际；DM2 只作当前对照。按 `series_group_logic` 做代际归属。
- 数据：`data/production/order_data.parquet` + `knowledge/rules/business_definition.json`；没有接 `assign_data`。
- 零售口径：`order_type ∈ {用户车, NaN}`（代码把 NaN 填空字符串后筛选），剔除试驾车、员工、大客户、批售等；锁单数按 `order_number` 去重。
- 时间：预售期 `[start, end)`、上市爆发 `[end, end+7d)`、权益期 `[end+7d, finish]`、常态期 `(finish, end+12M]`；主结果 12M，另出 6M；`as_of` 截断，未满 12M/6M 的代际会警告“窗口未完整观察”。
- 脚本没有过滤退订/取消（只有 DM2 当前对照的 `dm2_kept` 看 `approve_refund_time`）；也没有完整展开文档提到的交付/开票稳健性检验。

### 3.2 方法与口径

**证据线 A（阶段占比，不是增量）**：

`节奏窗口贡献率 = [start, finish] 内锁单 ÷ [start, min(end+12M, as_of)] 内锁单`

按预售期/上市爆发/权益期/常态期拆分。文档把它定义为“重要性”，并说阶段占比法只是上限估计。

**证据线 B（基线差值法，本文所称增量）**：

```text
增量 = 节奏窗口实际锁单 − 基线日均 × 节奏窗口天数
```

- 基线 1：上一代际 `finish → finish+180d` 的日均零售锁单（只适用于家族内有上一代的代际）。
- 基线 2：本代际 `end−180d → end` 的全品牌零售日均锁单，并剔除落在任一上市活动窗口 `[start, finish]` 内的日期。
- 两者都有时取中位，作为“增量”；无上一代基线时仅用品牌基线。**“中位”是两条估计的中位，不是统计置信区间**。

**证据线 C（预售池转化，机制描述）**：

预售后支付意向金且属于零售口径的 `order_number` 池 → 最终 `lock_time` 非空的比例 → `delivery_date` 非空的比例；另外计算窗口内“没有预售期小订的直接锁单”数量。它描述漏斗，不能识别优惠/活动对转化的因果效应。

### 3.3 口径与识别边界

- 脚本和文档都承认基线是反事实近似，**无法识别“若不做上市运营用户何时会买”**；也无法区分“额外量”与“把未来销量提前到窗口内的前置量”。
- 没有平行趋势检验、对照组、标准误/置信区间、显著性检验或敏感性分析；两条基线结果不一致时只取中位，无法判断估计的稳健性。
- 上一代际成熟期受上一代自身生命周期、价格/权益节奏影响；品牌前期基线需要靠剔除活动窗口构造自然需求，仍可能受季节、竞品、促销等共同趋势影响。
- 未完整观察的代际直接使用“至今累计”，文档已提示节奏窗口贡献率会偏高（例如 LS8 的 68.7% 是观察不足的统计假象）。
- 文档写的快照是 2026-08-31，脚本本身没有固定快照版本；结果随 `--as-of` 与最新数据变化。

**定性**：这是“反事实基线敏感性估算”，属于准实验式的经营估算，不是能给出可信处理效应的因果模型。若要对外说“因果”，需要升级识别设计并加上假设检验。

## 四、口径清单

| 维度 | LS9 Hyper 合成控制 | 上市节奏增量 |
|---|---|---|
| 暴露/处理 | LS9 Hyper 上市，默认 2026-07-16 | 代际上市节奏窗口 `[start, finish]` |
| 目标对象 | LS9 的日锁单，series 原值 | 7 个代际，代际由 series_group_logic 归类 |
| 数据 | order_data（全 order_type）；assign_data 仅用于描述性分解 | order_data（用户车/NaN）；business_definition |
| 结果指标 | 日锁单、处理后日均 ATE、累计 ATE、lift% | 阶段占比、两条基线的日均增量、中位增量、预售池转化 |
| 对照 | LS6、L6、LS8 的星期去季节化比例赋权合成序列 | 上一代际成熟期 180 天；品牌代际上市前 180 天并剔除活动窗口 |
| 时间窗 | 预处理默认 2026-01-01 起；权重基期固定 2026-06-21~07-15；post 2026-07-16 起 | 代际预设：start/end/finish；12M 主、6M 辅；as_of 截断 |
| 去重/筛选 | 一行一订单；无 order_type 过滤 | order_number nunique；order_type 用户车/NaN；未剔除退订 |
| 不确定性 | 无 CI/检验；仅 pre RMSE | 无 CI/检验；双基线取中位 |
| 主要假设 | 供体加权可代表 LS9 反事实；无同期其他差异冲击 | 基线日均强度在无活动时保持；无前置效应以外的一般均衡变化 |
| 现有证据 | 探索性研究脚本及图；无固定快照/无持久结论卡 | 研究文档、CSV 和报告；未发现统计检验 |

## 五、不应计入因果推断的资产

- `ls9_lock_trend_hyper_vs_non.py`：Hyper / 电池 / 版本的前后对比与占比，只有描述，没有反事实或对照组。
- `lock_attribution_analysis.py`：锁单来源/渠道的观测归因，不是因果识别。
- `launch_deep_dive.py`、`launch_deep_dive_report.py`：明确注明“算术分解，不是因果归因”或“不代表因果”。
- `shock_detector_*.py`、`market_state_assessment.py`、`historical_opportunity_validation.py`：分类/预测性命中率验证，不是处理效应。
- `lock_predict_backtest.py` 的上市事件生命周期增强：是预测模型变体，不是因果估计。
- `apps/nev_apeal/analyze_nev_apeal_topic.py`：只输出 observational signal，文件头明确写“不当作 causal effects”。

## 六、如果要升级为可审阅的因果资产：优先事项

1. **先写 estimand**：处理是什么（Hyper 上市 / 上市节奏活动）、比较对象是谁、结果是什么（锁单/开票/交付）、时间 horizon 多长、总体是什么。现在两种资产的“增量”定义并不一致。
2. **合成控制正规划**：在预处理期优化 donor 权重（非负、和为 1 或允许量级缩放）、报告权重和拟合、做时间/跨供体安慰剂与置换检验、给置信区间，固定 donor pool 与快照。
3. **统一过滤与时间参数**：用 user-car 零售口径或明确两种口径；把权重基期/处理日期做成联动参数；去掉硬编码；固定数据 as-of 版本。
4. **基线差值降级为情景参考**：如果不能做识别检验，就只称“基线敏感性/情景估算”，不要写“因果效应”；补 bootstrap、基线和窗口的敏感性区间。
5. **输出可审计结果**：每个估计保存 `estimand、treatment、donors、weights、pre-fit、post window、data_asof、假设、敏感性结果`，并补齐自动化测试。

## 七、检索范围

检查了 `workspace/research_scripts` 的 69 个脚本的 docstring/关键词，以及 `operators`、`apps`、`jobs`、`knowledge`、`skills`、`docs` 中的 `因果/causal/反事实/synthetic control/DiD/propensity/断点/工具变量/处理效应/uplift` 等词。未发现除上述两个之外的因果识别实现；未发现随机实验或 A/B 实验资产；`tests` 中也未检索到这两个因果脚本的测试引用。
