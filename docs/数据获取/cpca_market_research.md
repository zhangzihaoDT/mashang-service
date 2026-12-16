# CPCA 乘联会市场研究经验文档

本文档沉淀 CPCA（乘联会，中国汽车流通协会乘用车市场信息联席分会）市场研究经验。

## 数据源

- **乘联会官方口径**：批发（厂家批发）、国内零售、出口（含出口占比）。
- **本地数据落点**：
  - `data/production/market/cpca/` — CPCA 数据资产根目录。
  - `data/production/market/cpca/AKShare/` — AKShare 拉取脚本（`fetch_cpca_data.py`、`calc_nev_penetration.py`）及其生成的 CSV。
  - `data/production/market/cpca/tesla_monthly_wholesale_retail_export.csv` — **Tesla** 月度批发/零售/出口明细（手动整理数据）。数据来源：乘联会《全国乘用车市场分析》月报，2026-07 拆分值来自 2026-08-11 发布（https://www.cada.cn/Trends/info_91_10550.html），2026-08 拆分值来自 2026-09-09 发布（https://www.cada.cn/Trends/info_91_10566.html）。
  - `data/production/market/cpca_weekly/` — 周度数据捕捉 JSON（`cpca_weekly_data_capture.json`、`cpca_weekly_fact_result.json`）。
  - `workspace/research_scripts/cpca_weekly_early_signal.py` — 周度数据早源监控脚本。

## 官方简报出口（平台契约）

正式周报数据以 `mashang-data` 平台发布的只读契约为准：

```text
../mashang-data/exports/cpca/briefing.v1.json
```

官方简报数据统一通过 [`data/loaders/cpca_briefing_loader.py`](../../data/loaders/cpca_briefing_loader.py) 读取，不直接解析 CPCA 子模块的 CSV 或审计 JSON。路径解析顺序：

1. 调用参数 `path`
2. 环境变量 `MASHANG_DATA_CPCA_BRIEFING`
3. 默认平级仓库路径

常用入口：

```python
from data.loaders.cpca_briefing_loader import (
    latest_cpca_briefing,
    get_cpca_briefing_section,
)

edition = latest_cpca_briefing()
week = get_cpca_briefing_section(edition, "week")
print(week["metrics"]["passenger_retail"]["value"])
```

契约字段与版本策略见 `mashang-data/docs/cpca-briefing.md`。出口只含乘用车零售和新能源零售；批发、渗透率、生产仍在 CPCA 审计 JSON 中。非首周 `week` 是累计反推值，`estimated=True`；早源捕捉 JSON 仍用于时效监控，不替代官方出口。

出口文件不存在时，在 `mashang-data` 根目录运行：

```bash
make export-cpca-briefing
```

## 观察框架

研究乘用车市场，核心看三件事：

### 1. 乘用车销量（总量与结构）

- **口径区分**：批发量（厂家出货）反映供给与库存节奏；国内零售量反映终端消费真实需求。两者差值可辅助判断渠道库存变化。
- **新能源渗透率**：新能源批发/零售占比是行业结构性趋势的第一指标，配合燃料类型（PHEV/BEV）拆解观察。
- **观察要点**：月度环比/同比、累计同比、批发-零售剪刀差。

### 2. Tesla 数据（行业风向标）

- **为什么看 Tesla**：Tesla 是新能源市场的价格与节奏锚点，其交付节奏、降价/改款动作通常领先行业，对新能源渗透率与竞品定价有传导效应。
- **看什么**：月度交付量、国内外销结构、价格调整动作、新车型节奏。

### 3. 出口情况

- **为什么看出口**：出口是消化产能、平滑国内波动的重要变量，也是厂商整体销量的组成部分。国内零售低迷时，出口高往往撑住批发总量。
- **关键指标**：出口量、出口占比（出口/批发）、出口对批发的支撑度。
- **注意**：出口占比高的月份特征明显（如 2026-01 出口占比 73.3%、2026-04 出口占比 67.3%），此类月份国内零售占比被压缩，解读销量时应区分内外销结构。

## 数据参考

`data/production/market/cpca/tesla_monthly_wholesale_retail_export.csv`

| 列名 | 说明 |
|------|------|
| 月份 | 年月（如 2024-01），含 2024/2025 全年与 2026 H1 汇总行 |
| 批发 | Tesla 厂家月度批发量 |
| 国内零售 | 国内终端零售量 |
| 出口 | 月度出口量 |
| 出口占比 | 出口 / 批发（0-1 小数） |

口径说明：数据为 **Tesla 月度口径**，来源乘联会统计；`2026-07` 行批发 93,579 = 国内零售 27,249（29.1%）+ 上海工厂出口 66,330（70.9%）；`2026-08` 行批发 86,166 = 国内零售 50,047（58.1%）+ 上海工厂出口 36,119（41.9%）。

月度报告生成：`python workspace/research_scripts/tesla_wholesale_export_report.py --html --source-url <最新月份来源链接>`（或 `make tesla-report SOURCE_URL=...`），输出 `workspace/outputs/reports/tesla_wholesale_export_report.html`。

## 经验要点

1. **先分内销/外销再看总量**：出口占比超过 30% 的月份，总量增长可能主要由出口驱动，不代表国内终端走强。反之如 2026-08，出口占比回落至 41.9%（出口环比 -45.5%），国内零售 50,047 辆、环比 +83.7%（低基数反弹），结构阶段性向内销回摆，但同比仍 -12.4%。
2. **批零剪刀差预警**：批发持续高于零售说明渠道在累库，反之在去库。
3. **Tesla 动作先行**：观察 Tesla 交付/价格变化后，再回看自主品牌同价位带车型的批发零售响应。
4. **周度早源优先**：周度数据比月度官方数据更早可得，适合做提前信号，见 `cpca_weekly_early_signal.py`。
