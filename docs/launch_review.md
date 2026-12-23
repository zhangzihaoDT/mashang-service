# 上市复盘指标

从 operators.launch_review 导入下列函数。输入为同一快照的 DataFrame 和随快照固定的业务定义字典。调用方负责零售过滤、时间窗口和代际识别。除复购和网络覆盖外，订单输入须先限定目标群体。订单号去重，参与计算字段冲突时报错。结果为比例原值，展示时再转为百分比。

- core_competitor_tp(model_monthly, definition, "LS9M1", as_of="2026-12-23") 取截至观察月数据表最新可用月，按定义顺序逐车返回元价。上险销量加权，零销量行不计。按 model 或 brand + model 忽略空白和大小写精确匹配。可传 aliases={标准名称: (源品牌, 源车型)}。未定义代际报错，未匹配、歧义、异常销量、无销量或正销量缺价格均返回原因与空值，不跨月补数。
- lead_to_lock(orders) 使用订单首次下发 first_assign_time，按时间差除以 24 小时。该列本身不能证明业务有效性，如另有有效性筛选，应先关联有效下发时间并传 assign_field。不能以渠道留资时间替代。
- lock_to_delivery(orders) 使用 delivery_date 与锁单日期之差。传 timestamp_field 指定实际交付时间戳列时按 24 小时折天。两个周期均返回逐单天数、均值、中位数和缺失、逆序计数，零天有效。
- active_city_coverage(all_orders, as_of) 使用全网订单，取截至观察日已开业、近 30 天有订单的门店。简称和全称归一后去重，冲突或无法识别的门店单列。若有未解析门店，比例为可确认的下限，全部未知时为空。
- gender_distribution(locked_orders) 默认购车人，传 field="owner_gender" 切换车主。未知计入分母，按锁单数统计。
- returning_buyer_rate(history, start, end, generation="LS9M1") 输入已关联 lead_phone_md5、buyer_one_id、owner_identity_no 的完整零售历史，禁止预切目标代际或窗口。复用 repurchase v3，窗口左闭右开。读取 summary.repeat_rate，附 report 身份覆盖与共享手机号剔除数。表示目标锁单中老用户贡献的比例，不能用于估计存量车主再次购车的概率。
