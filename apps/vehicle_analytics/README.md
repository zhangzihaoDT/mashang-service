# Vehicle Analytics — 车型分析专题

用 **CDGMix 锁单口径** 看车型结构，支持 **2025-01 至今的月度范围筛选**（月粒度）。页面分四段：

1. **统计窗口**：起止月选择（原生月份控件）+ 快捷区间（近 3 月 / 近 6 月 / 今年以来 / 2025 年以来）。
2. **指标卡**：在售车型数（窗口内产生锁单的车系）、销量冠军（锁单车系冠军 + 主力代际 + 核心配置）。
3. **车型分析**：按车系堆叠代际的锁单柱状图，车系按锁单量降序、代际由新到旧；点击任一代际色块即可选中。
4. **分车型结构**：展示所选 `车系 · 代际` 下按 `product_name` 拆分的条形图，颜色区分纯电 / 增程。

另外两个口径开关：

- **范围**：`全部在售车型`（默认，业务定义登记的全部代际）/ `LS6 / L6`（CDGMix 报告默认范围）；
- **口径**：`零售`（默认，仅 `order_type = 用户车`）/ `全量`（不筛订单类型，含试驾车、大客户、员工等）。

范围、口径、统计窗口三者自由组合，指标卡 / 对比图 / 分车型结构 / 口径卡同步刷新。

## 口径

与 `workspace/research_scripts/CDGMiX.py` 完全共用 `workspace/utils/orders/monthly_lock.py`：

- 指标：`COUNTD(order_number)`，按订单号去重；
- 时间窗口：所选起止月，按自然月左闭右开（`[起始月月初, 结束月下月初)`）；
- 剔除测试单：共享 `flag_test_orders`（总部主理店 + 假身份号、占位身份号），按订单号整单剔除；
- 订单类型：`零售` 仅保留 `order_type = 用户车`；`全量` 不筛。空值归入「未标注」，不计入零售；
- 代际：`knowledge/rules/business_definition.json` 的 `series_group_logic`；
- 动力：`product_version_series`，解析失败记「未知」；
- 同一订单号跨代际 / 车型 / 动力冲突时阻断生成；
- 「在售车型数」= 所选口径与窗口内产生锁单的车系数；配置车型按 `product_name` 去重。

### 数据组织

构建时把 `2025-01` 至今逐月预聚合成「catalog + 每月计数」：

```text
catalog:  车系族 / 代际 / 配置车型（名称、代际、动力、颜色）
scopes:   all:retail / all:full / core:retail / core:full
          → 每月 [[配置索引, 锁单数], ...] + 每月合计
meta:     每月全部车型锁单、剔除测试单、未归类、订单类型分布
```

页面按所选月份求和并重算占比，**业务口径（测试单、范围、零售过滤）全部在 Python 完成**，前端只做加总与展示。

### 2026-11 单月：两种订单类型口径

| 视图 | 全量 | 零售 | 差额（试驾车 / 员工 / 大客户等） |
|---|---|---|---|
| 全部在售车型 | 7,336 单 | 6,730 单 | 606 单：试驾车 376 · 集团员工 166 · 员工 42 · 大客户 18 · 经销商员工 4 |
| LS6 / L6 | 2,784 单 | 2,643 单 | 141 单 |
| LS8 M0 | 618 单 | 594 单 | 24 单（含「智己LS8 库存导入」11 单） |
| LS9 M1（全新 LS9） | 305 单 | 0 单 | 305 单全部为试驾车 |

23 个月（2025-01 ~ 2026-11）合计：全部在售 零售 **157,587** 单 / 全量 165,240 单，冠军 LS6 91,845 单。

## 构建

```sh
# 默认：嵌入 2025-01 至当月
.venv/bin/python -m apps.vehicle_analytics.build

# 指定页面可选窗口
.venv/bin/python -m apps.vehicle_analytics.build --start-month 2025-01 --end-month 2026-11
```

产物（可重建，不入库）：

```text
apps/vehicle_analytics/static-dist/
├── index.html                 # 自包含页面（内联 CSS / JS / 逐月数据，无外部依赖）
└── static-site-manifest.json  # 发布用构建清单
```

发布前校验：

```sh
.venv/bin/python -m capabilities.static_web_publishing.cli check \
  --path apps/vehicle_analytics/static-dist
```

## 目录

```text
apps/vehicle_analytics/
├── build.py            # 构建入口：取数 → 逐月 payload → 自包含 HTML + manifest
├── data.py             # 范围/口径解析与逐月聚合（口径的唯一实现）
├── web/
│   ├── index.template.html
│   ├── styles.css
│   └── app.js          # 月份范围、指标卡、堆叠柱（点击选中）、分车型条形图
├── tests/              # 聚合、渲染转义、发布包契约、真实数据不变量
└── static-dist/        # 构建产物（gitignored）
```

## 边界

- 页面默认统计窗口为**最近一个完整自然月**（当前为 2026-11）；可手动选到当月，此时提示「含未完整月」。
- 单页自包含：切换月份/范围/口径都在浏览器内完成，不再请求后端。
- 构建覆盖的月份由 `--start-month` / `--end-month` 决定；窗口外的月份不可选。
- 「其他」未归类订单不进入车系对比，数量 > 0 时会在口径卡中单独标注。
- 数据刷新不在本专题内：先跑 `make data-refresh-daily` 等订单表更新入口，再重新构建。
