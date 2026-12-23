# Business Glossary — 业务术语表

> 权威来源: `knowledge/metrics/metrics.json`、`data/contracts/schema.md`、`knowledge/rules/business_definition.json`、`operators/registry.json`
> 本文是语义视图：口径变更先改 schema，再同步本文。

## 核心术语

| 术语 | 英文 | 定义 | 备注 |
|------|------|------|------|
| 线索 | Lead | 潜在购车用户信息，经系统下发至门店 | 来源: 平台/APP/直播/快慢闪/门店 |
| 有效线索 | Valid Lead | 经过初步筛选合格的线索 | 口径见 assign_data |
| 下发线索 | Assigned Lead | 已分配至门店或渠道的线索 | `data/production/assign_data.csv` |
| 试驾 | Test Drive | 用户到店完成试驾体验 | 关联字段: `first_test_drive_time` |
| 锁单 | Lock Order | 用户最终确认订单（不可退/条件可退） | 核心指标，字段: `lock_time` |
| 小订 | Intention / Deposit | 支付意向金（通常可退） | 字段: `intention_payment_time` |
| 大定 | Down Payment | 支付正式定金 | 字段: `deposit_payment_time` |
| 退订 | Refund / Cancel | 取消订单并退款 | 字段: `apply_refund_time`, `actual_refund_time` |
| 上险 | Insurance Registration | 车辆完成保险注册 | 关联开票/交付状态 |
| ATP | Average Transaction Price | 平均开票价格/成交均价 | 字段: `invoice_amount`, 条件: `order_type='用户车'` |

## 分析概念

| 术语 | 定义 | 来源 |
|------|------|------|
| Cohort | 按首次分配时间分组的用户批次 | `workspace/research_scripts/lock_release_curve.py` |
| 释放曲线 | Release Curve | 每个 cohort 随时间推移的锁单释放累积比例 | `workspace/research_scripts/lock_release_curve.py` |
| 车型 | Product | 具体产品名称（如"全新智己LS6 52kwh 五座"） | `product_name` 字段 |
| 车系 | Series | 车型系列（LS6/L6/LS8/LS9/LS7/L7） | `series` 字段 |
| 系列分组 | Series Group | 二级车型分组（CM0/CM1/CM2/DM0/DM1） | `knowledge/rules/business_definition.json` |
| 城市线级 | City Tier | 城市等级（一线/新一线/二线/三线及以下） | `city_tier` 算子 |
| 大区 | Region | 销售大区划分 | `parent_region_name` 字段 |
| 渠道 | Channel | 线索来源（门店/平台/直播/APP小程序/快慢闪） | `assign_data` 分渠道字段 |
| 在营门店 | Active Store | 30天内存在订单活动的门店 | `active_store` 算子 |
| 留存小订 | Retained Intention | 在预售期内支付小订且窗口结束时未退款的订单 | `retained_intention` 算子 |
| VOC | Voice of Customer | 客户声音/反馈分析 | 来源: 微信群聊/调研 |
| JTBD | Jobs To Be Done | 用户待办任务分析框架 | VOC 分析方法论 |
| LS8 M0 | — | LS8 主车型（增程，2026-04 上市）的业务代称（代际 `LS8`） | `business_definition.json` → `generation_terminology_mapping` |
| LS8 T1 | — | LS8 NEO 纯电技术路线衍生车型（2026-11 上市，代际 `LS8Neo`） | `business_definition.json` → `generation_terminology_mapping` |
| LS6 M2 | — | LS6 主车型生命周期版本（纯电，代际 `CM2`） | `business_definition.json` → `product_route_terminology_mapping` |
| LS6 T1 | — | LS6 增程技术路线衍生车型（增程，代际 `CM2`） | `business_definition.json` → `product_route_terminology_mapping` |
| 大F M1 | — | 全新 LS9（`全新LS9 52 Ultra` / `全新LS9 66 Ultra`）的业务代称（代际 `LS9M1`） | `business_definition.json` → `generation_terminology_mapping` |
| 大F M0 | — | 智己 LS9 的业务代称（代际 `LS9`，不含全新 LS9） | `business_definition.json` → `generation_terminology_mapping` |
| 小F / 大F | — | 车系级代称：小F = LS8 车系（含 LS8 M0 / LS8 T1）、大F = LS9 车系（含 LS9 / LS9M1） | 单独出现时不推定具体代际 |

M/T 是车系内的产品生命周期与技术路线称谓，不是跨车系通用的动力标签。路线别名解析必须保留代际与动力两个条件；不能仅凭字母推断动力。

## 订单类型

| 类型 | 说明 |
|------|------|
| 用户车 | 普通用户购车订单 |
| 员工车 | 内部员工购车 |
| 展车/试驾车 | 门店展车或试驾用车的订单 |

## 能源类型

`product_type`（实现字段 `power_type`）不由单一子串规则决定：LS8 / LS8Neo 由
`product_version_series` 的版本 `power_type` 优先决定；其他车系按
`product_type_logic` 的「车系 + 明确规格 token」判定。无命中时仅按 `product_power_fallback` 和已交付库存 `delivered_inventory_power` 已批准的商品补充动力，冲突和未批准商品保留「未知」。
具体规则与 token 见 [vehicle_mapping.md](vehicle_mapping.md#能源类型-product_type_logic)。

## 电池容量分组

| 容量 | 匹配规则 |
|------|----------|
| 52kwh | product_name LIKE '%52%' |
| 66kwh | product_name LIKE '%66%' |
| 76kwh | LS6 且非 52/66/Ultra/Pro Max |
| 103kwh | LS6 且 Ultra 或 Pro Max |
