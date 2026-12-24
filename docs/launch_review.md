# 上市复盘指标

从 operators.launch_review 导入下列函数。输入为同一快照的 DataFrame 和随快照固定的业务定义字典。调用方负责零售过滤、时间窗口和代际识别。除复购、上市店效和网络覆盖外，订单输入须先限定目标群体。订单号去重，参与计算字段冲突时报错。结果为比例原值，展示时再转为百分比。

- core_competitor_tp(model_monthly, definition, "LS9M1", as_of="2026-12-23") 取截至观察月数据表最新可用月，按定义顺序逐车返回元价。上险销量加权，零销量行不计。按 model 或 brand + model 忽略空白和大小写精确匹配。代际专用的源品牌、车型及可选动力筛选由业务定义 core_competitor_tp_mix_sources 登记，缺动力字段时该车型返回 missing_fuel_type。可传 aliases={标准名称: (源品牌, 源车型)}。未定义代际报错，未匹配、歧义、异常销量、无销量或正销量缺价格均返回原因与空值，不跨月补数。
- lead_to_lock(orders) 使用订单表首次下发时间，按 (lock_time − first_assign_time) / 24 小时计算天数。缺失和逆序单列，不纳入均值及中位数。
- lock_to_delivery(orders) 使用 delivery_date 与锁单日期之差。传 timestamp_field 指定实际交付时间戳列时按 24 小时折天。两个周期均返回逐单天数、均值、中位数和缺失、逆序计数，零天有效。
- 渠道 active_store_count 复用 get_active_store_names。观察日已开业、含当日在内近 30 天有全网零售订单的门店，按原始店名去重。按 store_city 和第一财经 2025 官方六档统计门店数及占比。城市未知或冲突单列，计入总量。分档合计等于店均锁单分母。
- 上市复盘 Job 的 profiles.city_tier.rows 和 modules.channel.active_store_count.data.tier_rows 保留完整统计行。两处各自的 display_rows 供单期展示。多期对比对同一维度的完整行调用 display_tier_rows(*groups)，仅在各期未知数量均明确为零时隐藏未知行。任一侧未知有值时保留整行。缺失不补零，正式城市等级即使为零也保留，分母不变。
- active_city_coverage(all_orders, as_of) 使用全网订单，取截至观察日已开业、近 30 天有订单的门店。简称和全称归一后去重，冲突或无法识别的门店单列。若有未解析门店，比例为可确认的下限，全部未知时为空。
- gender_distribution(locked_orders) 默认车主 owner_gender，传 field="order_gender" 切换购车人。男女占比以已知性别锁单数 known 为分母，无已知样本时占比为空。未知单列，unknown_rate 按全部目标锁单计算。
- returning_buyer_rate(history, start, end, generation="LS9M1") 输入已关联 lead_phone_md5、buyer_one_id、owner_identity_no 的完整零售历史，禁止预切目标代际或窗口。复用 repurchase v3，start 传上市算子返回的 launch_open_at，窗口按精确时刻左闭右开，历史兑现也截至开放前。读取 summary.repeat_rate，附 report 身份覆盖与共享手机号剔除数。表示目标锁单中老用户贡献的比例，不能用于估计存量车主再次购车的概率。

## 上市复盘专项口径

- 上市复盘调用 compute_funnel 时传入完整订单，启用 retail_conversion 和 include_launch_day。通用漏斗默认仍统计全类型锁单。按代际小订支付窗口建池，剔除测试单并按订单号去重，cohort_total 保留其他类型和空类型，missing_order_type 为类型未填量。lock_total 和 locked_only 仅计支付至观察日末已锁的用户车。presale_lock_rate 等于 lock_total / cohort_total，空池返回空值。
- all_type_locks 等于 lock_total、其他或空类型已锁 other_or_unknown_locks、支付前已锁用户车 reversed_retail_locks 之和。全类型已锁与大定未锁、退订未推进、待转化四项互斥。上市开放前的有效转化计入预售转化，上市锁单及来源拆分仅统计开放起的用户车。
- presale.data 按上市自然日零点拆为上市日前和上市当日两批，分别读取 prelaunch_intentions、prelaunch_intention_locks、prelaunch_lock_rate 和 launch_day_intentions、launch_day_intention_locks、launch_day_lock_rate。各批转化率分母为本批全部小订，空批返回空值。launch_day_intention_share 为当日小订量除以总预售池。当日小订转锁含跨日转化，launch_day_same_day_locks 仅当天支付且当天锁单，presale_locks_on_launch_day 为全部预售池在上市当天转锁的用户车。

- period_drive_rate(drives, assignments, start, end) 在左闭右开日期范围内分别汇总 test_drive_data 的试驾量与 assign_data 的下发线索数，返回 drives、leads、drive_rate。两张表均为全局日汇总，不代表单一代际。试驾总量列可通过 drive_field 明确指定。缺日、重日、非法计数报错，分母零返回空。
- core_competitor_mix 使用与 core_competitor_tp 相同的入参、月份与竞品匹配。按车型内 sub_model 合并动力等明细，未知版本保留在分母。comparison 按车内销量名次并排展示版本及占比，名次相同不代表配置等价。缺车或销量为零时不生成虚假份额。

### 新老门店分析

- launch_store_locks(all_orders, generation, launch_open=开放时间戳, as_of=观察时间戳) 需要截至观察时刻的全网订单快照，保留其他代际和零目标锁单门店。传入上市算子使用的开放时刻，两个时刻均含。全量目标锁单按订单号去重后除以观察日有效门店数。有效门店沿用 active_store 的近30日口径。旧 store_avg_lock 的日均店效保留。
- age_rows 按观察日与最早开业日的自然日差分组，0–30、31–60、61–90、91–365、366+ 五档，按天计算，365 天归第四档。五档门店数合计须等于活跃门店数，包括零锁单门店。按观察日店龄归属该店全部上市期目标锁单。lock_share 以有效门店内的锁单为分母，unassigned_or_inactive_locks 单列未归属或非有效门店的订单。分组锁单量合计加该项等于上市累计锁单量。原 D30/D60/D90 爬坡曲线独立保留。

## 范围说明

试驾转锁单率本期不计算，库龄与版本交叉分析暂缓。

## 只读 Business Job

```bash
.venv/bin/python -m jobs.cli --job launch_review --job-param generation=LS9M1 --job-param as_of=2026-12-22 --format json
```

两个参数必填。Job 读取本地登记生产表，返回本次业务定义 SHA-256 和各表截止时间。只接受已覆盖的完整观察日。按当前属性回看历史事件，不保证能还原当日尚未回填的属性。无可确认开放时刻或用户车母集时返回 error。

完整观察日的锁单事件门槛允许最多 30 分钟容差：当 `max(lock_time) >= 观察日次日 00:00 - 30 分钟` 时仍执行，实际锁单计算截至该最大 `lock_time`，并在窗口与 warnings 中披露实际截止时间；超过 30 分钟继续返回 error。

外层 status=ok 后读取 summary_json。result.modules 的 launch、product、conversion、channel、delivery 合计 21 项，每项包含 status、data、reason。缺数时保留可计算项并返回 partial_success。result.profiles 单列年龄和上牌城市等级。上牌城市按 license_city 和第一财经 337 城市原始分级（granularity=official）分列一线、新一线、二线、三线、四线、五线及未知，占比以全部用户车锁单为分母。followup_context 可用于追问。使用方法见 [上市复盘 Skill](../skills/launch-review/SKILL.md)。


### 产品配置

config_selection_rate（配置选装率）与 config_preference_ranking（配置偏好排名）沿用上市开放后的用户车锁单母集和 order_config_mix 算子。外饰、内饰、轮毂、选装包及其他观察到的属性是维度。按属性编码归并，缺失、冲突不计入已知分母。share_of_known 为维度内占比，share_of_total 为全部目标锁单占比，布尔项 included_rate 为含该配置的已知订单比例。按维度内订单数降序、同量按显示名排序。各代际按实际记录和配置语义确定维度，未出现的维度不补行、不判缺失。已出现维度有缺失或冲突时标记 PARTIAL，全部无可用维度时标记 FAIL。标配与付费选配需另有证据区分。

## Diagram V2 报告输入

单期 result.cumulative_locks 为上市自然日开始的日末用户车累计，末值与 retail_locks 核平。daily 含上市前 8 天至观察日的日期、相对日 offset、全网 drives 与 leads，上市日为 0。前置期和上市期独立校验，任一区间某项缺日或异常时该区间该项留空，不影响另一区间的汇总。profiles.store_city 为门店城市锁单分布，区别于上牌城市。conversion.lead_to_lock.data.histogram 返回按实际 24 小时折天的 lower_days 和 counts，左闭右开，末箱无上界。仅输出汇总，21 项指标及其状态口径不变。两期报告入口及验收见 [Diagram V2](../support/diagram/README.md)。
