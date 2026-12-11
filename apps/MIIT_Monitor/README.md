# MIIT Monitor · 工信部拟上市车型 × TIPMIX 联合观察

观察台将工信部公告中的拟上市/正式车型申报记录，与 TIPMIX 中可按车型和动力类型精确匹配的数据并列呈现。完整保留上游 MIIT pilot 记录；匹配通过 `match_status=exact` 且动力类型一致时，显示 TIPMIX 累计销量、最新月销量和数据截止月份。未精确匹配的数据留空，不做车型或车系级推断。

**范围边界：**本项目不再展示乘用车上险市场总量、品牌排名、能源结构或市场趋势。TIPMIX 数据仅作为 MIIT 车型记录的匹配参照，不构成独立市场视图。

Service 仓库维护源码、数据投影和静态构建流程。现有飞书妙搭页面入口保持不变，应用名称/页面内容需在后续授权发布时更新；Sealos 部署说明见 [deploy/README.md](deploy/README.md)。部署侧已有的 Sealos 资源、GHCR package 和 `MARKET_MONITOR_*` 环境变量名称暂时保留，以兼容现有部署。

## 数据来源与页面

| 来源 | 资产 | 页面内容 |
|---|---|---|
| 工信部 MIIT | 平级仓库 `mashang-data/MIIT/data/vehicle_parameters/pilot_parameters.csv` | 车型、车系、申报型号、批次、阶段和原始公告链接；阶段 `proposed` 显示为“公示”，`confirmed` 显示为“正式” |
| TIPMIX | `mashang-data/MIIT/data/cross_source_matches/miit_tipmix/vehicle_energy_match.csv` | 仅展示车型身份及动力形式均 exact 匹配的累计销量、最新月销量与截止月份 |
| MIIT 公告照片 | `mashang-data/MIIT/data/vehicle_photos` | 左-右部照片生成内容寻址 WebP 缩略图，按需加载 |

MIIT canonical 数据资产由平级仓库 `mashang-miit` 维护。本应用只读消费这些数据，不负责公告采集、解析或身份审核；完整 pilot 视图保留上游记录，包括商用车型。

## 本地运行

从 `mashang-service` 根目录执行：

```sh
.venv/bin/python -m apps.MIIT_Monitor.backend refresh
.venv/bin/python -m apps.MIIT_Monitor.backend serve --local
```

预览地址为 `http://127.0.0.1:8765`。默认从平级 `mashang-data/MIIT` 读取车型参数、TIPMIX 匹配表和车型照片；可分别用 `MARKET_MONITOR_MIIT_FILE`、`MARKET_MONITOR_MIIT_MATCH_FILE`、`MARKET_MONITOR_MIIT_PHOTO_DIR` 指定绝对路径。`MARKET_MONITOR_SNAPSHOT_DIR` 可替换默认快照目录 `apps/MIIT_Monitor/var`。预览监听回环地址，`--local` 仅用于本机调试。

## 静态站点构建

通过 [Static Web Publishing 的妙搭适配器](../../docs/数据获取/miaoda_static_deployment_adapter.md) 发布同一应用。应用目录的 `deploy.json` 固定了 `app_id` 与发布目录，构建后用 `--app` 一键校验/发布：

```sh
.venv/bin/python -m apps.MIIT_Monitor.backend refresh
.venv/bin/python -m apps.MIIT_Monitor.backend static-build
.venv/bin/python -m capabilities.static_web_publishing.cli check --app apps/MIIT_Monitor
.venv/bin/python -m capabilities.static_web_publishing.cli deploy --app apps/MIIT_Monitor --dry-run
```

本地静态预览：

```sh
.venv/bin/python -m http.server 8766 --bind 127.0.0.1 --directory apps/MIIT_Monitor/static-dist
```

`static-build` 从 MIIT 快照生成独立静态包，包含 MIIT 记录、来源状态、WebP 图片及校验 manifest，不包含上险市场数据。API 预览和静态包共用同一前端交互逻辑。静态包不含后端认证/API 服务，访问范围沿用发布目标应用的权限策略。

## 快照与 API

MIIT 快照携带来源资产时间、快照生成时间、pilot 记录、TIPMIX exact 匹配字段及照片内容哈希。缩略图存放于独立的 `miit_photos/` 目录，按内容哈希命名并增量同步，不嵌入 JSON 快照。

| GET 接口 | 内容 |
|---|---|
| `/api/v1/status` | MIIT 快照状态、申报记录数、照片数及上游更新时间 |
| `/api/v1/miit` | 完整 pilot 记录及可用的 TIPMIX exact 匹配字段 |
| `/api/v1/miit/photos/{sha256}` | 通过内容哈希读取左-右部 WebP 缩略图 |

所有 API 为只读；TIPMIX 字段无匹配时留空，不做模糊归因或车系回退。
