# 中国乘用车市场观察台 · China Automotive Market Monitor

V1.0 是 `mashang-service` 内的独立 Web App，部署目标为 Sealos。上险数据按月展示；MIIT 页面展示上游 pilot 记录全集，不按公告月份拆分。

| 来源 | 数据接口及覆盖口径 | 界面 |
| --- | --- | --- |
| TP&MIX-ways 上险数 | 通过 `shared.loaders.tp_and_mix_ways_loader` 读取 `market_energy_monthly`、`brand_monthly`，按上险统计月展示 | 上险量、同比及环比、新能源渗透率、销量加权价格重心、6/12 月趋势、能源结构与品牌 Top 10 |
| MIIT 工信部公告 | 只读消费平级 `mashang-data/MIIT/data/vehicle_parameters/pilot_parameters.csv` 和 `data/cross_source_matches/miit_tipmix/vehicle_energy_match.csv`，展示完整 pilot 数据集 | 按车型和动力形式分组统计；显示车型、型号、车系、来源公告批次、阶段、累计上险量、最新月上险量、数据截止月份；上险字段仅用于 `match_status=exact` 且动力类型一致的记录，其他记录显示“—”；型号单元格含左-右部 WebP 懒加载缩略图，型号文字链接到原始公告 |

`mashang-data/MIIT` 是 MIIT 数据资产的权威来源，负责采集、解析、核验和结构化。观察台消费其派生的车型身份与参数视图；车型、型号、车系、批次与原始公告链接沿用上游字段。阶段将 `confirmed` 显示为“正式”，`proposed` 显示为“公示”，不与车型身份审核状态混用。完整 pilot 视图保留上游数据集中的所有记录，包括商用车型。

TP&MIX-ways 的业务计算复用 `workspace/research_scripts/market_report/generate_monthly_brief.py` 的整体市场和品牌算子。颜色、显示单位、Top 10 截取和筛选属于前端呈现。两源按各自粒度展示。

## 本地运行

从 `mashang-service` 根目录执行：

```sh
.venv/bin/python -m apps.market_monitor.backend refresh
.venv/bin/python -m apps.market_monitor.backend serve --local
```

预览地址为 `http://127.0.0.1:8765`。默认从平级 `mashang-data/MIIT` 读取车型参数、`data/cross_source_matches/miit_tipmix/vehicle_energy_match.csv` 和同仓库的车型照片；可分别用 `MARKET_MONITOR_MIIT_FILE`、`MARKET_MONITOR_MIIT_MATCH_FILE`、`MARKET_MONITOR_MIIT_PHOTO_DIR` 指定绝对路径。`MARKET_MONITOR_SNAPSHOT_DIR` 可替换默认快照目录 `apps/market_monitor/var`。预览监听回环地址，`--local` 仅用于本机调试。生产门禁、独立 URL 配置与数据同步见 [Sealos 部署](deploy/README.md)。

## 数据快照与 API

每个来源生成一个 `schema_version=1` 的 JSON 快照，携带来源、源资产时间和快照生成时间。上险快照按月保存；MIIT 快照保存 pilot 全量记录、动力形式、记录数及左-右部照片的内容哈希。照片转换为最长边 960px 的 WebP 缩略图，存放于独立的 `miit_photos/` 目录，按内容哈希命名并增量同步，不嵌入 JSON 快照。

| GET 接口 | 内容 |
| --- | --- |
| `/api/v1/status` | 上险可用月份及覆盖月；MIIT pilot 记录数；两路快照和上游时间 |
| `/api/v1/insurance/YYYY-MM` | 当月指标、能源结构、品牌 Top 10，以及截至当月的 12 个日历月趋势 |
| `/api/v1/miit` | 完整 pilot 公告记录及 exact 匹配的上险指标（未匹配字段为空；型号链接指向原始公告） |
| `/api/v1/miit/photos/{sha256}` | 通过内容哈希读取左-右部 WebP 缩略图 |

[市场与竞争能力说明](../../docs/业务能力/市场与竞争/README.md) · [上险数据用法](../../docs/业务能力/市场与竞争/tp_and_mix_ways_usage.md)
