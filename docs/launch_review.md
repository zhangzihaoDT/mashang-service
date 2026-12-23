# 上市复盘指标

从 operators.launch_review 导入下列函数。输入为同一快照的 DataFrame 和随快照固定的业务定义字典。调用方负责零售过滤、时间窗口和代际识别。除复购、上市店效和网络覆盖外，订单输入须先限定目标群体。订单号去重，参与计算字段冲突时报错。结果为比例原值，展示时再转为百分比。

- core_competitor_tp(model_monthly, definition, "LS9M1", as_of="2026-12-23") 取截至观察月数据表最新可用月，按定义顺序逐车返回元价。上险销量加权，零销量行不计。按 model 或 brand + model 忽略空白和大小写精确匹配。可传 aliases={标准名称: (源品牌, 源车型)}。未定义代际报错，未匹配、歧义、异常销量、无销量或正销量缺价格均返回原因与空值，不跨月补数。
- lead_to_lock(orders) 要求订单级 valid_assign_time，或通过 assign_field 指向经确认的有效下发时间列。上游先按业务有效性筛选并确定每单对应的下发事件，不接受普通 first_assign_time 兜底。
- lock_to_delivery(orders) 使用 delivery_date 与锁单日期之差。传 timestamp_field 指定实际交付时间戳列时按 24 小时折天。两个周期均返回逐单天数、均值、中位数和缺失、逆序计数，零天有效。
- active_city_coverage(all_orders, as_of) 使用全网订单，取截至观察日已开业、近 30 天有订单的门店。简称和全称归一后去重，冲突或无法识别的门店单列。若有未解析门店，比例为可确认的下限，全部未知时为空。
- gender_distribution(locked_orders) 默认购车人，传 field="owner_gender" 切换车主。未知计入分母，按锁单数统计。
- returning_buyer_rate(history, start, end, generation="LS9M1") 输入已关联 lead_phone_md5、buyer_one_id、owner_identity_no 的完整零售历史，禁止预切目标代际或窗口。复用 repurchase v3，窗口左闭右开。读取 summary.repeat_rate，附 report 身份覆盖与共享手机号剔除数。表示目标锁单中老用户贡献的比例，不能用于估计存量车主再次购车的概率。

## 上市复盘专项口径

- period_drive_rate(drives, assignments, start, end) 在左闭右开日期范围内分别汇总 test_drive_data 的试驾量与 assign_data 的下发线索数，返回 drives、leads、drive_rate。两张表均为全局日汇总，不代表单一代际。试驾总量列可通过 drive_field 明确指定。缺日、重日、非法计数报错，分母零返回空。
- core_competitor_mix 使用与 core_competitor_tp 相同的入参、月份与竞品匹配。按车型内 sub_model 合并动力等明细，未知版本保留在分母。comparison 按车内销量名次并排展示版本及占比，名次相同不代表配置等价。缺车或销量为零时不生成虚假份额。
- launch_store_locks(all_orders, generation, launch_open=开放时间戳, as_of=观察时间戳) 需要截至观察时刻的全网订单快照，保留其他代际和零目标锁单门店。传入上市算子使用的开放时刻，两个时刻均含。全量目标锁单按订单号去重后除以观察日有效门店数。有效门店沿用 active_store 的近30日口径。旧 store_avg_lock 的日均店效保留。
- age_rows 按观察日与最早开业日的自然日差分组，0–30、31–60、61–90、91天及以上。按观察日店龄归属该店全部上市期目标锁单。lock_share 以有效门店内的锁单为分母，unassigned_or_inactive_locks 单列未归属或非有效门店的订单。分组锁单量合计加该项等于上市累计锁单量。原 D30/D60/D90 爬坡曲线独立保留。
- 试驾转锁单率本期不计算，库龄与版本交叉分析暂缓。
