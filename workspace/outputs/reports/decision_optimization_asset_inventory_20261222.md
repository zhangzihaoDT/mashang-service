# 决策优化类资产普查

普查时间：2026-12-22（只读检查代码、文档与配置；未刷新数据、未重跑、未改写生产资产）

## 一、结论

- 严格意义上的“决策优化”资产：**未发现**。全仓未发现以决策变量、目标函数、约束条件、求解器、最优性检验为核心的模型；也没有预算分配、资源调配、排班、路径、补货、定价或配置组合优化。
- 现有的“决策支持”资产主要是**规则筛选、阈值分类、排序和预警**，集中在三块：市场机会筛选、门店运营优先级、经营指标预警。
- 这些资产可以帮助人把注意力排优先级，但没有“从多个可行方案中求最优”的目标、资源约束和最优解，不应称为“决策优化模型”。

本次检索范围包括 `workspace/research_scripts`、`apps`、`operators`、`jobs`、`docs`、`knowledge`、`skills`、`support` 的脚本、docstring 和文档；关键词包括“优化/最优/求解/线性规划/整数规划/运筹/推荐/决策/分配/预算/排产/补货/定价/排序/优先级”，并检查了 `scipy.optimize / linprog / milp / pulp / ortools / cvxpy` 等求解入口。未发现任何求解器调用。

## 二、严格“决策优化”的判定标准（本次采用）

一个资产要算“决策优化”，至少应能说清：

1. **决策变量**：要选什么（例如预算金额、门店配额、投放渠道、价格档位、补货量），有多少候选方案；
2. **目标函数**：最大化什么 / 最小化什么（销量、利润、风险、成本等）；
3. **约束**：预算、库存、产能、互斥、最低/最高量等；
4. **求解方法**：线性/整数规划、动态规划、启发式搜索等，并给出可行解或最优性/近似保证；
5. **决策结果与验证**：推荐什么、相对基线改善多少、约束是否满足。

现有资产只覆盖“输入指标 + 阈值分类/排序”，没有第 1–4 项，因此只能列入“决策支持”，不列入“决策优化”。

## 三、市场机会筛选类（研究/实验）

这是最接近“决策”的一组：回答“哪些市场价格带值得优先看、哪些车型是冲击者”。输出是候选清单/标签，不是预算或资源分配方案。

### 3.1 V0.1 三层市场机会、V0.2 加权评分

- **入口**：`workspace/research_scripts/tp_and_mix_ways_market_volume.py`、`workspace/research_scripts/historical_opportunity_validation.py`。
- **决策对象**：价格带 × 车身的细分市场（V0.2 仅在新能源市场及观测期有足够规模的市场内）。
- **数据**：`data/production/TP&MIX-ways` 的 `price_segment_monthly`、`model_monthly`（乘用车上险销量；12 个月窗口；价格带按 `weighted_tp` 映射 5 万档；剔除“其他”价格）。
- **V0.1 口径**：
  - 市场开放度 `= 1 − TOP3 集中度`；
  - NEV 替代空间 `= 1 − NEV 渗透率`；
  - BEV 路线 `= BEV 销量 ÷ NEV 销量`；
  - 用三个维度形成 `头部锁死 / 开放替代蓝海 / 替代空间主导 / BEV友好 / 混动增程主导 / 均衡机会` 等 profile；V0.1 不把三者合成单一指数（报告文案如此），另以 `市场开放度 × 替代空间` 的乘积仅作排序参考。
- **V0.2 加权评分**（`historical_opportunity_validation.py`，草案）：
  - `DPS = 0.7 × NEV替代空间 + 0.3 × min(BEV/NEV, 1)`；
  - `CES` 为 6 个控制结构因子的加权和：TOP1 失血 0.20、TOP3 失血 0.20、榜首更替 0.15、TOP3 更替 0.15、挑战者在场 0.15、在位者老化 0.15；
  - `PLS = 0.4 × 价格下探空间 + 0.3 × 在位价格位置 + 0.3 × 低价需求强度`；
  - 门槛：`DPS < 0.30 → NO_DEMAND_POOL`；否则 `CES < 0.20 → LOCKED_STABLE`；否则 `PLS ≥ 0.40 → PROVEN_UNDERSERVED`；其余 `RIPE_WITH_BARRIER`。机会集 = 非 LOCKED_STABLE / NO_DEMAND_POOL。
- **验证**：`historical_opportunity_validation.py` 用 2023-03、2024-03、2025-03 三个 freeze 做 point-in-time 观察/验证两段式回测；现有报告合计 V0.2 精确率 72.7%、召回率 72.7%（TP16/FP6/FN6/TN9）。这些是预测分类验证，不是“优化效果”验证；文档也标注权重/阈值是初始值，可能过拟合。

### 3.2 V0.3 Market State × Shock Detector（当前研究 Runtime）

- **入口**：`workspace/research_scripts/market_state_assessment.py`、`workspace/research_scripts/shock_detector_rolling.py`、`workspace/research_scripts/shock_detector_backtest.py`。
- **规格**：`workspace/configs/studies/classifiers/market_opportunity_v03_research.yaml`（`status: experimental`，明确“未经验收前不得进入生产管线”）。
- **决策对象**：细分市场（价格带 × 车身）的优先级，以及其中的新车型是否为“冲击者”。
- **数据**：`price_segment_monthly` 与 `model_monthly`；as-of 前 12 个月为识别窗、最近 3 个月为信号尾段；总市场 12 个月销量 <30,000 的市场不评估；新能源（`fuel_type_group == "新能源"`）上险销量；`weighted_tp` 映射价格带。
- **Market State 算法**：NEV 渗透率 ≥50% → `shock`（成熟期），否则 `substitution`（未成熟期）；按 `shock_count/confirmed_count` 分类为 `REGIME1 替代空间充足 / REGIME1 替代中段 / REGIME2 冲击已确认 / REGIME2 冲击进行中 / 观察`。在未成熟市场按 `substitution_space` 等降序；在成熟市场按 12M 规模降序。HTML 结论里的“最优先结构性标的”由简单的过滤+排序得到。
- **Shock Detector 算法**：
  - 新车型 = 目标市场的首次活跃月落在观测窗内的车型；
  - `SHOCK_CONFIRMED`：尾段月均 ≥10,000 且进市场 TOP10 且月销 ≥2,000 的连续月份 ≥3；
  - `SHOCK_CANDIDATE`：尾段月均 ≥2,000 且（进 TOP10 或 尾段/首段 ramp ≥2）；
  - 其余 `SHOCK_NONE`；同时记录 `vacuum_crowded`（同市场其他候选冲击者数量）、CES（读 `market_state_v0_2_{freeze}.csv`）。
- **验证**：`shock_detector_backtest.py` 对多个 as-of 月滚动回测，之后 12 个月销量 ≥50,000 判定为爆款，比较各状态命中率；是前瞻分类命中率，不是资源分配效果。
- **口径边界**：输出分档和排序，没有预算、价格、投放或产能约束；`vacuum/crowded` 与 CES 的调节关系仍标注待验证，n 较小。此资产状态为研究/实验，不是生产规则。

### 3.3 价格带迁移与 Downshift Receiver

- **入口**：`workspace/research_scripts/price_band_migration.py`、`workspace/research_scripts/downshift_receiver_screen.py`。
- **数据**：同一套 TP&MIX-ways 乘用车上险月度数据 + 车型表；观察 12 个月；冻结期 2024-03 / 2025-03（价格带迁移则 2023-03 起三期）。
- **算法**：Price Gravity = Σ(价格带中值×销量) ÷ 总销量；以份额变化、重心变化、上一档增长等阈值判定“消费升级/高价需求下沉/低段承接+高端化/无法判别”。
- **Downshift Receiver 规则**：必要条件 = 本带份额 Δ≥+1.0pp、整体 Price Gravity 下行、上一档销量负增长；增强条件 = CES≥0.20 或 本带 TOP3 价格位置≥0.5；分 Strong / Receiver / Weak。
- **验证结论**：设计文档记录该三必要条件识别出的 Receiver 后续 12M 扩容命中率 17%，低于非 Receiver 的 35%，被判定为没有正向决策力（结构性信号天花板）。它是已做失败验证的启发式筛选，不是可用优化模型。

### 3.4 其他市场类分析（非优化）

- `mature_market_shock.py`：成功/失败冲击者的案例特征对比；用于理解“扩容 vs 分流”，无决策变量或推荐解。
- `price_band_migration.py` 上游分类可作情景输入，但不能替代优化模型。

## 四、门店运营优先级类

### 4.1 门店“线索 × 小订转化”四象限

- **入口**：`workspace/research_scripts/store_leads_intention_quadrant.py`，上游数据 `apps/stores/store_operation_observation.py` 生成的 `workspace/outputs/tables/store_operation_observation.csv`。
- **决策对象**：在营门店的跟进优先级 / 需要提效的门店。
- **数据与窗口**：`store_daily_leads.csv`（近 7 日下发线索）、`order_data.parquet`（同期锁单；CM3 留存小订：CM3 预售开放起、意向金未退）、`business_definition.json`、门店主数据；默认窗口 7 天。
- **算法**：只取近 7 日线索 >0 的门店；以线索中位数作 X 阈值、以 `CM3 留存小订 / 近 7 日线索` 中位数作 Y 阈值，切成四象限：高线索·高转化（放量且高效）、高线索·低转化（放量待提效）、低线索·高转化（高效小而美）、低线索·低转化（待激活）。
- **口径**：门店类型来自 `data/archive/门店日报_主理_当月.csv` 的历史冻结快照（2026-12-16 已退出管理），不能当最新状态；小订/线索是意向金留存口径，不是锁单转化率；门槛是中位数而不是目标值。
- **边界**：只有可视化分类、没有评分权重、成本、容量或目标函数；没有回测与效果验证。

### 4.2 门店锁单停滞预警

- **入口**：`apps/stores/skills_store_lock_alert.py`。
- **决策对象**：哪些门店 / 经销商主体需要优先跟进。
- **数据**：`order_data.parquet` 的 `order_create_date`、`store_create_date`、`store_name`、`lock_time`；`data.loaders.store_info_loader` 的经销商归属；不按 order_type 过滤。
- **算法**：在营 = 最近 `window_days`（默认 30 天）有订单创建且门店开业日 ≤ as-of；排除默认的“上海张江展厅”等非销售门店；取每店最后锁单时间，按 `距今天数` 分桶：0–3 活跃、3–10 关注、10–30 预警、>30 沉睡、从未锁单。板块（Bloc）健康按“最差门店”优先：任意门店 >30 天→冷；预警店 >50% 或最大天数 >10→预警；关注店 >50%→关注；并给出活跃店 <50% 的集中度风险标签。
- **边界**：只有阈值分桶和 TopN 排序，没有门店预算、销售容量、资源约束与效果验证；是运营排查清单，不是优化分配方案。

### 4.3 名为“预警”但尚未形成决策规则的资产

- `apps/leads/skills_attainment_rate_alert.py`：虽然名字有“预警”，代码只打印近 N 日分 series 锁单、渠道线索和转化率，没有阈值判断、优先级或处置建议。
- `apps/sales_monitor/skills_order_observation_daily.py` / `daily_card.py`：唯一内嵌的明确行动规则是**预测锁单的达成率 <80%** 时输出“建议排查转化链路是否存在异常”（`daily_card.py` 约 L155–170）。这是单阈值报警，不是优化模型。
- `apps/sales_monitor/current_state_diagnosis.py`：输出库存、待开票未退订（悬置池）、风险暴露、库存覆盖天数 MOS 等水位指标；没有目标值、约束或自动决策。
- `apps/inventory/daily_dc_inventory_change.py`：库存变化 = 入库 − 出库的对账拆解，用于解释变化，不是补货/调拨决策。
- `apps/sales_monitor/launch_risk_snapshot.py`：发布时点风险暴露的历史分位快照；仅观测，不含决策规则。

## 五、常被误认为决策优化的资产

- `operators/orders/config_decision_engine.py`：名字含 “decision”，实际是**配置是否被选择的证据分类引擎**（确定选了/未选/不确定），不是配置组合优化，也不产生推荐配置。
- `workspace/research_scripts/lock_config_option_compare.py`、`ls8_configuration_selection_report.py`、`ls9_interior_option_report.py`：配置选装比例/拥有率描述，没有价格-配置组合优化。
- `apps/pricing/atp_price_report.py`、`operators/equity_price.py`：ATP、权益价、折扣率口径和报表；没有定价弹性模型、价格优化或折扣优化。
- `operators/new_store_ramp.py`：新店 D30/D60/D90 累计锁单基准与分组，是考核/基准描述，不是选址或开店决策优化。
- `workspace/research_scripts/store_network_compare.py`、`apps/stores/store_dealer_profile.py` 等：网络与门店画像描述。

## 六、口径清单总表

| 资产族 | 决策对象与单位 | 触发/评分规则 | 数据与时间窗 | 结果形态 | 是否有优化 |
|---|---|---|---|---|---|
| V0.1/V0.2 市场机会 | 价格带×车身市场 | openness/替代空间/BEV 路线；V0.2 DPS/CES/PLS 加权阈值 | TP&MIX-ways 上险月度，12M；三期 point-in-time | 机会 profile / score / 分类 | 否，规则评分 + 分类 |
| V0.3 Market State + Shock | 市场；新车型 | NEV 50% regime；Shock 销量/TOP10/ramp 阈值 | 上险月度；12M 识别窗 + 3M 尾段 | 机会标签、冲击者状态、候选清单 | 否，分类扫描 |
| Downshift Receiver | 车身×能源×价格带 | 份额+重心+上一档承压三必要条件 | 上险月度三期 freeze | Receiver 分级、命中率 | 否，已被阶段回测否定 |
| 门店四象限 | 门店（近 7 日） | 线索中位数 × 小订/线索中位数 | store_daily_leads + order_data；7 日 | 4 个象限标签 | 否，规则分群 |
| 门店锁单停滞 | 门店 / 经销商主体 | 最近锁单距今天数 3/10/30 天分桶 | order_data；30 日活跃窗 | 预警/沉睡 TopN、主体健康层 | 否，阈值预警 |
| 日报达成率 | series / 日 | 实际锁单 ÷ 预测锁单 <80% | order_data + 成熟度预测 | 告警文案 | 否，单阈值报警 |
| 当前状态诊断 | series / 日 | 库存、悬置池、ELOE、风险暴露、MOS | delivery_inventory + order_data + assign_data | 指标展示 | 否，无目标函数 |

## 七、缺口与建议

1. **不要把这些资产命名为“决策优化”**：应叫“决策支持/候选筛选/预警规则”。它们能提供输入，但没有最优解。
2. 当前没有“方案候选集 + 约束 + 求解”的基础设施。若要做真正的优化，首先要定义可执行的决策变量（如区域预算、门店配额、投放比例、配置组合），再建目标函数与约束，再做模拟/回测验证。
3. 现有可复用的输入：市场份额/机会分类可作为候选集生成器；门店四象限和停滞预警可作为后验优先级的特征；预测/ELOE 可作为目标函数的需求侧输入。但没有一个统一的可决策动作库。
4. 在不新建优化模型之前，至少给现有规则补上“规则版本、阈值来源、样本/时间窗、可复现结果、人工采纳记录”，避免把阈值排序当成最优解。

## 八、检索结论的证据边界

- 在 `pyproject.toml` / `uv.lock` 中未发现 OR-Tools、PuLP、CVXPY 等优化依赖，代码中也未发现 `scipy.optimize`/`linprog`/`milp` 调用。
- 未发现带“预算 / 资源分配 / 排产 / 补货 / 排班 / 路径 / 定价优化”的可执行脚本。
- 以上均为代码与文档的静态盘点，未运行资产，也未查看外部数据源的未来更新。
