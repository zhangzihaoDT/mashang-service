# mashang-service 外部关系清单（External Relations Inventory）

- **初版基线**：`a112c8b`（`main`，2026-12-16）；**2026-12-21 复核基线**：当前工作树（HEAD `eb07c3c`）。
- **调查与核验时点**：2026-12-16 初核；2026-12-21 复核当前消费者与运行时退役状态。逐项证据标注自己的核验日期。
- **收口复核**：2026-12-21；本轮没有刷新、发送、发布或部署；External Runtime Retirement V1.0 的本地清理见 [退役记录](../releases/external-runtime-retirement-v1.md)。
- **时间分层**：证据中的文件 mtime、运行日志、生成记录和部署回执各有自己的发生时间。2026-12-16 的数据刷新、真实发送/写入、图像生成和部署回执均保留为历史记录；2026-12-21 新增的是 DSH schedule 复核、数据路径复核与运行时退役。
- **调查边界**：只读核对仓库代码、契约、配置、运行日志、本机进程、相邻仓库和本机外部数据路径；2026-12-21 的 DSH schedule 读取和本机退役检查属于本地观察。
- **证据边界**：`data/production/` 文件时间只能证明写入，不证明事件覆盖、质量或外部关系仍有效。代码、配置、文件存在、进程运行和历史回执分别在“证据状态”和“运行状态”中单列，不自动合成“当前有效关系”。
- **数据治理状态**：资产的管理归属与生命周期以 [数据供给与生命周期治理](data-governance.md) 为准。FeedCoop 周度早源（D-06）、Gasgoo（D-07）、微信群聊（D-05）以及 D-10 中的 A3、audience、官网配置已退出管理并迁入 `data/archive/`；相关历史数据保留，但不再刷新或维护。`store_info.csv` 已于 2026-12-21 迁至 `data/production/`，由 Tableau 直写。`store_region_business_definition_data.csv` 改为知识资料，不再作为数据登记项。

## 2026-12-21 当前复核

> 以下结论覆盖 2026-12-16 基线中相应的 Scheduler、宿主、飞书和路径判断；12-16 原始明细仍保留在下文，作为历史证据。

- **H-05 Scheduler 已退役**：项目内部常驻 Scheduler（`jobs/scheduling/sales_scheduler.py`）及 `make sales-scheduler` 入口已移除，`workspace/plans/` 整套过时 Plans 已清理。没有常驻调度进程；不得恢复。历史验收保留在 [V3 Production Activation Final Report](../releases/v3-production-activation-2026-12-17.md)。详见 [External Runtime Retirement V1.0](../releases/external-runtime-retirement-v1.md)。
- **H-04 DSH-superagent 已退役**：`local.dsh.superagent` LaunchAgent 已停止并移出 `~/Library/LaunchAgents`，svc 当前清单已删除该注册；检查时无其他项目存在打开的 Ticket 或其他当前依赖。只保留历史状态与证据，不再加载或运行。[同前退役记录](../releases/external-runtime-retirement-v1.md)
- **H-01 DSH 宿主是当前唯一在用的 Agent 宿主**：`.dsh/skills/` 投影 8 个项目技能；DSH 原生 schedule 保留两条 mashang-service active 任务（每日 08:50 daily 日报、每日 09:00 LS9M1 监控至 12-31）。它们不经过已移除的 Scheduler。
- **E-01/E-02**：`feishu_app` 本地 allowlist 已配置，`feishu-notification` 已投影到 DSH/OpenCode；有 2026-12-16/17 的真实发送回执。业务脚本当前只走 `feishu_webhook`（4 个实际消费者），两通道互不回退。
- **D-04 路径已更新**：`store_info.csv` 现在由 Tableau 直写 `data/production/`；`original` 仅剩历史订单重建、SAIC 研究等人工/研究读取。
- **D-02 数据时点**：上游 CPCA 出口已到 2026-12-13（143 期），`apps/CPCA_weekly/data/reviewed_snapshot.json` 仍停在 2026-12-06。
- **E-12/E-11 有当前运行证据**：Sealos `ns-m8unek1g` 的 `market-monitor-candidate` 1/1、Pod 2/2 Running，镜像 digest 与本地 `.local/market-monitor/image-0.1.0.txt` 一致；本轮未部署或重启。
- **H-02 OpenCode**：当前 server cwd 为 `.../content`，不是 mashang-service；项目配置存在，但不计作当前 Service 消费者。

## 三维分类

| 维度 | 取值 | 判定含义 |
|---|---|---|
| **关系状态** | `有效` | 关系已实现并仍被项目或宿主视为当前能力；不自动表示当前正在调用。 |
| | `潜在` | 有实现、配置或意图，但未建立、未验收或被权限/scope 阻断。 |
| | `已断开` | 曾建立，当前明确停止；恢复需新授权。 |
| | `历史` | 已退役、迁出、冻结或仅剩归档/存量记录。 |
| | `未知` | 证据不足以判断关系是否存在或是否仍成立。 |
| | `无直接关系` | 已核对，未发现直接依赖。 |
| **运行状态** | `运行中` | 调查时观察到常驻进程或当前会话。 |
| | `按需` | 入口或文件契约可用，需显式触发；无持续进程。 |
| | `无当前运行` | 没有发现当前进程或近期实际使用证据。 |
| | `已停止` | 明确停止、退役或目录已不存在。 |
| | `未核实` | 无法确认当前进程、调用或线上状态。 |
| **证据状态** | `直接-当前` | 本次调查直接观察到的当前文件元数据、进程、本地配置或当前会话。 |
| | `直接-历史` | 调查前留存、本次读取的运行回执、日志、数据文件或用户验收记录。 |
| | `代码/配置` | 路径和结构存在，但只有代码、配置、契约或离线测试证据。 |
| | `文档` | 只有说明文档、README 或引用，没有运行/配置证据。 |
| | `无` | 未找到可核查证据。 |

> 每条关系的证据都注明来源和核验时间。没有把“关系状态=有效”解释为“当前运行中”；也没有把“进程存在”“文件存在”或“历史回执”当作当前关系已确认。

## Current External Relations（2026-12-16 基线摘要）

下表只列 **2026-12-16 调查时点**关系有效，且有足以确认当时接触或当时文件/配置边界的证据的关系；运行中/按需/未核实仍按原值保留。2026-12-21 的覆盖见上一节；不属于本表的关系见下一小节和详细清单。

| 外部系统 | 依赖方向 | 关系状态 | 运行状态 | 证据状态（来源/核验时间） | 当前判断 |
|---|---|---|---|---|---|
| **Tableau-HS** | 外部 → Service（订单、选配、线索、试驾、归因、交付库存、门店、区域上险、TP&MIX 的导出源） | 有效 | 按需（DSH 08:50/09:00 自动化触发；无独立常驻进程） | 直接-当前（`order_data.parquet` mtime 2026-12-21 09:10；`store_info.csv` mtime 09:25；更新器代码；12-21 复核） | 当前数据链路有效；主理数据仅历史冻结；本轮未执行刷新。 |
| **mashang-data CPCA 出口** | 外部文件 → Service（只读简报契约） | 有效 | 按需（文件契约可用） | 直接-当前（出口 `data_through=2026-12-13`、143 期、`generated_at=2026-12-17`；`apps/CPCA_weekly/data/reviewed_snapshot.json` 仍为 2026-12-06；12-21 复核） | 上游出口已更新，Service 消费快照尚未跟进。 |
| **mashang-data/MIIT** | 外部文件 → Service 应用（MIIT Monitor） | 有效 | 按需（文件/快照可用） | 直接-当前（`apps/MIIT_Monitor/static-dist/data/status.json`；159 条记录/照片，refreshed 2026-12-11、上游 2026-12-08；12-21 复核） | 当前文件依赖有效；未纳入 Service 数据集登记。 |
| **仓外原始数据目录** | 外部本机文件 → Service（历史订单重建、SAIC 原始 Excel、旧副本） | 有效（仅历史/研究文件依赖） | 按需（人工；无持续进程） | 直接-当前（路径存在；旧 `store_info.csv` 副本仍在但非活跃；SAIC/订单历史文件存在；12-21 复核） | `store_info.csv` 已于 12-21 迁到 `data/production/`；original 仅剩历史重建与研究读取。 |
| **Tesla 月报** | 外部月报 → 本项目 CSV 与报告（乘联会月报口径，人工整理） | 有效（本项目负责的外部数据源） | 按需（人工整理；无自动采集） | 直接-当前（[tesla_monthly_wholesale_retail_export.csv](../../data/production/market/cpca/tesla_monthly_wholesale_retail_export.csv) 35 行至 2026-08；文件 mtime 2026-09-15；12-21 复核） | 当前活跃管理；无自动更新，未纳入 dataset_registry。 |
| **飞书 Open Platform - 应用消息** | Service → 飞书（`im/v1/messages`） | 有效（已验收能力） | 按需（Skill/人工显式发送；无常驻） | 直接-历史（2026-12-16/17 `feishu_app` 真实发送回执）+ 直接-当前（本地 allowlist 存在、`.dsh`/`.opencode` 投影；12-21 复核） | 本地 allowlist 已配置，`feishu-notification` 已投影；无内置业务脚本使用，仍需逐次授权。 |
| **飞书 Open Platform - 自定义机器人 Webhook** | Service → 飞书群 Webhook | 有效 | 按需（DSH 08:50/09:00 任务触发数据链；无常驻） | 直接-当前代码（4 个实际 `notify()` 消费方）；直接-历史发送；12-21 复核 | 通道有效；收件群和凭证轮换责任未核实。 |
| **飞书 Open Platform - 多维表格** | Service ↔ 飞书（读写） | 有效 | 按需（DSH 08:50 写每日观察；竞争 PK 手工只读） | 直接-当前代码与 2026-12-11 数据；12-21 复核 | 读写路径有效；Bitable 逻辑仍散落在应用/数据更新脚本，不在 Connector 层。 |
| **GitHub** | Service ↔ GitHub（仓库远端、CI 工作流） | 有效（本地配置） | 按需/未核实（`git remote`；Actions 最新状态未查） | 直接-当前（`origin` HTTPS、工作流文件；12-21 复核）；`gh auth status` token 无效，本环境外网受限 | 仓库链路本地配置有效；当前远端/CI 状态未核实。 |
| **DeepSeek Harness（DSH）宿主** | 宿主 → Service（读取/调用当前仓库） | 有效（当前宿主） | 运行中（当前会话 + 2 条 DSH 原生 schedule） | 直接-当前（127.0.0.1:3080；`.dsh/skills` 8 个项目技能；两条 active mashang-service 任务；12-21 复核） | 当前宿主；两条现有 DSH 原生自动化及其业务链保持。 |

### 不在 2026-12-16 Current 摘要中、仍需单独确认的主要关系

| 对象 | 关系状态 | 运行状态 | 未列入 Current 的原因 |
|---|---|---|---|
| Feishu Docx | 有效（已实现，使用未核实） | 无当前运行 | 只有 Connector、调用脚本和配置证据；没有近期创建文档记录。 |
| Feishu Drive 数据集上传 | 潜在（Drive scope 阻断） | 无当前运行 | 2026-12-10 真实上传被飞书 `99991672` 拒绝，文件未上传；不能视为已可用通道。 |
| Feishu Miaoda 静态托管 | 有效（发布能力）；用户确认凭证已轮换 | 未核实 | 有发布配置/历史发布记录，但本次未访问线上页面或核对当前 release；用户于 2026-12-16 确认 App Secret 已更换并更新身份文件。 |
| GHCR | 有效（发布流程） | 未核实 | 有历史镜像/发布回执，但本次未检查 Package 当前权限和可用 tag。 |
| Sealos | 有效（部署配置） | 未核实 | 2026-11-25 cutover 有通过回执；本次未连接当前集群。 |
| OpenCode Console 图像模型 | 有效（Skill/Job 路径） | 未核实 | 有到 2026-12-06 的历史生成日志；本次没有调用或检查当前额度。 |
| OpenCode 宿主 | 有效（宿主配置） | 运行中（本机进程；仓库加载未核实） | 进程存在，但不能确认它当前加载本仓库；属于宿主关系而非已核验的 Service 调用链。 |
| DSH-superagent prototype | 未知 | 运行中（进程/LaunchAgent；Service 调用未核实） | 仓库协议声明已断开，但本机存在进程；不能据此认定已连接 Service。 |
| Scheduler | 有效（项目内部独立运行，2026-12-17 验收） | 已停止（临时实例；非长期常驻） | 见 H-05 与 [V3 Production Activation Final Report](../releases/v3-production-activation-2026-12-17.md)；旧 LaunchAgent/外部宿主未恢复。 |
| mashang-hub | 历史（已退役） | 已停止 | 2026-12-02 退役；本机无 Hub 进程、4096 未监听。 |
| ChatGPT Data App | 历史（旧托管） | 未核实 | 仓库已迁出，不含旧托管配置；旧外部实例是否仍在线无法确认。 |

## 结论摘要（2026-12-21 复核）

1. **当前主要外部依赖**仍是 Tableau、`mashang-data` CPCA/MIIT 出口、Tesla 月报、飞书通道和仓外原始数据；当天的数据刷新、Sealos 运行 Pod 与 DSH 原生自动化是当前接触证据。
2. **宿主层**：DSH Web 是当前唯一在用的 Agent 宿主（`.dsh/skills` 投影 8 个项目技能）；OpenCode server 当前 cwd 是 `.../content`，不能算作本项目消费者；DSH-superagent 已退役，LaunchAgent 与 svc 注册已清理。
3. **项目内部 Scheduler 已退役**：`jobs/scheduling/sales_scheduler.py`、`make sales-scheduler` 与 `workspace/plans/` 已移除，不能恢复。2026-12-17 的四轮生产验收保留为历史记录。
4. **Miaoda、GHCR、Sealos**：Sealos 的 `market-monitor-candidate` 运行中且与本地 GHCR digest 一致；Miaoda 三个本地发布包 `check` 为 ready，线上页面和 GHCR 当前认证未重新验证。
5. **飞书**：`feishu_app` 本地 allowlist 已配置，`feishu-notification` 已投影到 DSH/OpenCode，并有 2026-12-16/17 的真实发送回执；业务代码中当前实际 `notify()` 消费者只有四个，全部走 `feishu_webhook`。
6. **本轮未核实项**：GitHub 远端当前可达性（本环境网络受限，`gh` token 无效）、Miaoda 线上页面、GHCR 当前凭据权限、OpenCode 是否加载本项目，以及 `.env` 中 9 个无代码引用的变量归属。

## 1. 数据源与上游资产（外部 → Service）

| ID | 外部系统 / 职责 | 关系与接口（方向/方式/资产） | 耦合与维护责任 | 关系状态 | 运行状态 | 证据状态（来源/核验） | V3 兼容性 | 未确认 |
|---|---|---|---|---|---|---|---|---|
| D-01 | **智己 Tableau**（`tableau-hs.immotors.com`；移动入口 `mobile-tableau-hs.immotors.com`）：订单、选配、线索、试驾、归因、交付库存、门店、区域上险、TP&MIX 的 BI 导出源；主理为历史供给范围（2026-12-16 退出管理） | 外部 → Service；HTTPS 导出/REST，使用 Tableau PAT；办公网不可达时可切换移动链路；[connectors/tableau/tableau_export.py](../../connectors/tableau/tableau_export.py)、[data/updater/tableau_views.json](../../data/updater/tableau_views.json)、[data/updater/](../../data/updater/) | **高**；Service 维护 updater、字段变换和落盘；BI 平台维护视图、账号权限和 PAT | 有效 | 按需（调查前有刷新产物；无调度进程） | 直接-当前（`order_data.parquet`、`config_attribute.parquet` mtime 2026-12-16 09:47；代码；核验 2026-12-16 午后） | 兼容：连接器与数据登记仍在 V3 结构中；自动化需另行授权。 | 所有视图/账号当前权限、移动链路本次是否可用、各视图归属人。 |
| D-02 | **`mashang-data` CPCA 统一出口**（上游为 CPCA 官网采集管道）：只读周度简报契约 | 外部文件 → Service；默认读取同级 `../mashang-data/exports/cpca/briefing.v1.json`，[data/loaders/cpca_briefing_loader.py](../../data/loaders/cpca_briefing_loader.py)；[apps/CPCA_weekly/scripts/prepare_snapshot.py](../../apps/CPCA_weekly/scripts/prepare_snapshot.py) | **中**；`mashang-data`/CPCA 维护采集、审计和出口；Service 维护 loader 和消费页面 | 有效（只读契约） | 按需（文件契约可用；无持续进程） | 直接-当前（出口 `data_through=2026-12-06`、142 期、`generated_at=2026-12-10T09:58:43Z`；loader 测试；核验 2026-12-16 午后） | 兼容：loader 已迁至 `data/loaders/`；上游 README 仍引用旧 `mashang-service/shared/loaders/cpca_briefing_loader.py`。 | 下一期刷新节奏、上游出口与 Service 最新快照是否一致；上游文档旧路径何时同步。 |
| D-03 | **`mashang-data/MIIT`**（canonical 维护方向来自平级 `mashang-miit`，当前通过 `mashang-data` 的 `MIIT` 子模块提供）：工信部公告/公示、车型身份、TIPMIX exact 匹配和车型照片 | 外部文件 → Service 应用；[apps/MIIT_Monitor/configs/sources.json](../../apps/MIIT_Monitor/configs/sources.json) 指向 `../mashang-data/MIIT/data/vehicle_parameters/pilot_parameters.csv`、`.../cross_source_matches/miit_tipmix/vehicle_energy_match.csv`、`.../vehicle_photos/` | **中**；`mashang-miit`/`mashang-data` 维护采集和 canonical 资产；Service 维护投影、静态构建和展示 | 有效（文件契约） | 按需（文件/快照可用） | 直接-当前（[apps/MIIT_Monitor/static-dist/data/status.json](../../apps/MIIT_Monitor/static-dist/data/status.json) 记录 159 条记录/照片，`refreshed_at=2026-12-11T03:42:11Z`、上游 2026-12-08；本地文件存在；核验 2026-12-16 午后） | 部分兼容：应用仍读同级仓外路径，未纳入 Service 数据集登记；`mashang-miit` 本地相邻目录不存在，上游在 `mashang-data/.gitmodules`。 | 当前 MIIT 工作台是否运行、上游同步频率、Service 是否应建立正式数据契约。 |
| D-04 | **仓外原始数据目录**（`/Users/zihao_/Documents/coding/dataset/original` 等）：门店主数据、历史订单重建源、SAIC 观星台原始 Excel | 外部本机文件 → Service；updater 直接读取；[data/contracts/dataset_registry.py](../../data/contracts/dataset_registry.py) 的 `STORE_INFO_CSV`、[data/updater/rebuild_order_data_parquet.py](../../data/updater/rebuild_order_data_parquet.py) 的 `ORIGINAL_DIR`、[data/updater/store_info_to_csv.py](../../data/updater/store_info_to_csv.py) | **高**（门店主数据）；本机数据所有者维护路径和备份；Service 维护读取器 | 有效（文件依赖） | 按需（无持续进程） | 直接-当前（`store_info.csv` 存在、mtime 2026-12-07 08:28；SAIC 原始目录存在；代码；核验 2026-12-16 午后） | 兼容但可移植性弱：支持 `STORE_INFO_CSV` 覆盖，默认仍是个人机器绝对路径。 | 目录所有者/备份策略、哪些原始文件仍需保留、其他环境如何解析。 |
| D-05 | **本机微信导出工程**（`/Users/zihao_/Documents/github/获取微信群聊记录`）：生成群聊 Parquet，Service 手工复制到 `data/archive/wechat/` | 外部本机项目 → Service；[data/archive/wechat/sync.py](../../data/archive/wechat/sync.py) 固定读取 `~/Documents/github/获取微信群聊记录/output/parquet/`；产物 `销售全员群.parquet` | **低/中**；外部项目维护导出；Service 仅手工复制；无调度 | 历史（手工存量） | 无当前运行（最近文件 2026-05-26） | 直接-当前（外部路径存在、Service 文件 mtime；代码；核验 2026-12-16 午后） | 非正式 V3 Data 契约：未登记、无自动校验，不应作为当前正式业务数据。 | 是否仍需 VOC 研究、最新群数据是否能合法再同步、敏感内容访问范围。 |
| D-06 | **FeedCoop / 豆包搜索 Web API**（`open.feedcoopapi.com/search_api/web_search`）：CPCA 周度早源 P0/P1 网页搜索 | 外部 API → Service 研究工作区；[workspace/research_scripts/cpca_weekly_early_signal.py](../../workspace/research_scripts/cpca_weekly_early_signal.py) 直接 HTTP 调用；[workspace/configs/cpca_weekly_sources.json](../../workspace/configs/cpca_weekly_sources.json)；输出到 `data/archive/market/cpca_weekly/` | **低/中**；研究工作区维护；依赖外部搜索 API 和 key；不是生产 Connector | 历史（2026-12-16 退出管理） | 无当前运行（最近数据 2026-W25；无调度/近期调用） | 代码/配置（脚本、配置、目录存在；最近数据为 2026-06 历史；核验 2026-12-16 午后） | 历史研究路径；Skill、Makefile 早源目标和宿主发现链接已移除；历史快照已归档，研究脚本保留。 | 是否恢复早源需另行授权；当前 key 有效性未核实。 |
| D-07 | **盖世汽车销量榜（通过 AKShare）**：品牌/车型月度排行榜 CSV | 外部数据 → Service 本地文件；[data/archive/market/gasgoo/fetch_gasgoo_data.py](../../data/archive/market/gasgoo/fetch_gasgoo_data.py) 手工抓取；最新数据文件到 2026-05 | **低**；脚本和来源无统一维护入口；`akshare` 未在 [pyproject.toml](../../pyproject.toml) 声明 | 历史（2026-12-16 退出管理） | 无当前运行（无近期调用） | 代码/配置（脚本、历史 CSV；核验 2026-12-16 午后） | 已退出管理；历史 CSV 与抓取脚本已迁入 `data/archive/market/gasgoo`，不再维护；未进入数据登记。 | 不再安排维护；如恢复需另行授权，并补齐来源/依赖声明。 |
| D-08 | **SAIC 观星台**（SAP BusinessObjects Web Intelligence 报表门户）：集团订单日报 Excel | 外部门户 → 本机原始 Excel；浏览器登录、验证码和下载后由研究工作区脚本解析；`SAIC_USERNAME`/`SAIC_SECRET_PASSWORD` 只在本地配置；[workspace/outputs/reports/saic_automation_research/research.md](../../workspace/outputs/reports/saic_automation_research/research.md)、[workspace/research_scripts/saic_group_order_daily_parse.py](../../workspace/research_scripts/saic_group_order_daily_parse.py) | **中（研究）**；用户/研究工作区负责登录、下载和确认；Service 只解析已下载 xlsx；无平台 API 契约 | 潜在（研究/半自动） | 无当前运行（仅历史手动记录） | 直接-历史（研究报告 2026-10-13、原始 xlsx 目录；核验 2026-12-16 午后） | 不在 V3 Connector 内：研究工作区脚本和个人绝对路径，无 Service 级采集入口/数据登记。 | 当前登录/验证码方式、是否提供正式 API、Excel 下载稳定性、去重和保留规则。 |
| D-09 | **飞书云文档（人工/浏览器）**：用于人工下载文档和素材的采集方法 | 外部文档平台 → 本机文件；已登录浏览器/Playwright；[docs/数据获取/feishu_doc_ingestion.md](../数据获取/feishu_doc_ingestion.md)；[opencode.jsonc](../../opencode.jsonc) 的 Playwright MCP；暂存 `.local/downloads/feishu/` | **低**；研究人员和宿主浏览器维护；Service 未建设生产采集任务 | 潜在（人工方法） | 无当前运行 | 文档/配置（2026-12-16 读取） | 非正式数据契约：属于研究方法/工具使用，不是 Connector 或 Data 登记项。 | 当前使用频率、Cookie 处理、文档下载合规边界。 |
| D-10 | **外部公开站点**（懂车帝、智己官网配置器/新闻、汽车之家等）：人工研究或网页抓取来源 | 外部网站 → 研究材料/归档；Playwright 或人工浏览；[docs/数据获取/懂车帝月销量获取经验.md](../数据获取/懂车帝月销量获取经验.md)、[docs/数据获取/im_official_guide_price_sourcing.md](../数据获取/im_official_guide_price_sourcing.md)、[docs/数据获取/tableau_semantic_layer_recovery.md](../数据获取/tableau_semantic_layer_recovery.md)；`data/archive/official_config/`、`data/archive/research/a3_flow/` | **低**；研究/工程维护；依赖网站登录态或公开页面；无 SLA | 潜在（研究方法） | 无当前运行 | 文档/历史（具体抓取与价格核对记录；核验 2026-12-16 午后） | 非 V3 正式资产：方法沉淀、专题样本或历史归档；不保证外部站点兼容。 | 是否继续更新、网站条款/登录限制、样本时效。 |
| D-11 | **CPCA 月度 AKShare 本地月表**（历史关系）：乘联会月度零售/新能源渗透等 AKShare 导出 | 外部 AKShare → 本地 CSV；历史脚本曾在 `market/cpca/AKShare/`（忽略目录）；基线文档 [docs/数据获取/cpca_market_research.md](../数据获取/cpca_market_research.md) 仍提及 | **低（已退役）**；原由本地手工脚本维护，无统一更新器登记 | 历史（已清退） | 已停止（调查时本地目录不存在） | 文档（基线旧引用）加直接-当前（本地路径缺失；核验 2026-12-16 午后） | 不应作为当前 V3 依赖；以 `mashang-data` CPCA 出口为准。旧文档清理是否提交需独立决定。 | 是否有未发现的下游脚本仍读取旧路径；基线文档旧引用何时更新。 |
| D-12 | **Tesla 月报**（乘联会《全国乘用车市场分析》月报口径，人工整理）：Tesla 月度批发、国内零售、出口和出口占比 | 外部月报 → 本项目本地标准化 CSV；[tesla_monthly_wholesale_retail_export.csv](../../data/production/market/cpca/tesla_monthly_wholesale_retail_export.csv)；[tesla_wholesale_export_report.py](../../workspace/research_scripts/tesla_wholesale_export_report.py)；Makefile `tesla-report` / `tesla-report-json` | **低/中**；本项目负责人工整理和维护 CSV，研究工作区维护报告脚本；无自动采集，未纳入 dataset_registry | 有效（本项目负责的外部数据源） | 按需（人工整理；报告显式生成） | 直接-当前（CSV 35 行，覆盖 2024-01 至 2026-08；文件 mtime 2026-09-15；脚本与 Makefile 入口；核验 2026-12-16 午后） | 兼容：已作为本项目外部数据源治理；未进入 dataset_registry | 最新月份是否继续更新、来源链接和拆分口径的复核责任、是否需要建立更新入口 |

## 2. 外部接口、消息、交付与部署渠道

| ID | 外部系统 / 职责 | 关系与接口（方向/方式/资产） | 耦合与维护责任 | 关系状态 | 运行状态 | 证据状态（来源/核验） | V3 兼容性 | 未确认 |
|---|---|---|---|---|---|---|---|---|
| E-01 | **飞书 Open Platform 应用机器人**：以应用身份向授权群聊或用户发送 text/post（含 Markdown 表格） | Service → 飞书；`POST /open-apis/im/v1/messages`；先取 `tenant_access_token`；`receive_id_type=chat_id`（groups）或 `open_id`（users）；uuid 去重；本地 allowlist；[connectors/notify/providers/feishu_app_provider.py](../../connectors/notify/providers/feishu_app_provider.py)、[connectors/notify/schemas.py](../../connectors/notify/schemas.py)、[skills/feishu-notification/SKILL.md](../../skills/feishu-notification/SKILL.md) | **中**；Service 维护 Provider/Skill；飞书应用管理员维护 scope 和群/用户可用范围；allowlist 文件由运行环境维护、不入库 | 有效（已验收能力） | 按需（调查前真实发送成功；无持续进程） | 直接-历史（2026-12-16 调查前真实发送与用户确认；代码/测试；核验 2026-12-16 午后） | Provider/Skill 已支持显式 `chat_id`/`open_id` 白名单；`.dsh`/`.opencode` 已投影；本地 allowlist 已建立且不入库。 | 生产目标白名单、应用 scope、密钥轮换、谁维护 allowlist。 |
| E-02 | **飞书自定义机器人 Webhook**：向固定群机器人 Webhook 发送交互卡片/文本 | Service → 飞书；HTTPS POST `FS_WEBHOOK_URL`；[connectors/notify/providers/feishu_webhook_provider.py](../../connectors/notify/providers/feishu_webhook_provider.py)；消费方见 [connectors/notify/README.md](../../connectors/notify/README.md) | **中**；各业务脚本维护卡片内容；群管理员维护 webhook；Service 维护统一 Provider | 有效 | 按需（调查前有发送记录；无调度） | 直接-历史（2026-12-16 调查前发送成功记录；代码；核验 2026-12-16 午后） | 兼容：Webhook Provider 行为保留；与 feishu_app 是独立通道。 | 当前目标群、限频、密钥轮换和接收范围；未逐个核对每个消费者的最新发送。 |
| E-03 | **飞书多维表格（Bitable）**：每日观察写入、竞争 PK 读取/同步 | Service ↔ 飞书；应用身份调用 Bitable REST；[apps/sales_monitor/skills_order_observation_daily.py](../../apps/sales_monitor/skills_order_observation_daily.py)、[data/updater/competition_pk_to_csv.py](../../data/updater/competition_pk_to_csv.py)；`BITABLE_APP_TOKEN`、`BITABLE_TABLE_ID`（应用凭证回退 `FEISHU_APP_*`） | **中**；销售运营维护表和字段；Service 维护读写逻辑；飞书应用管理员维护 scope | 有效 | 按需（调查前有读写记录；无调度） | 直接-历史（2026-12-16 调查前日期键控写入与读取记录；代码；核验 2026-12-16 午后） | 部分兼容：Bitable 逻辑仍散落在应用/数据更新脚本，不在 Connector 层。 | 表结构/字段维护人、失败/去重策略、访问范围和审计保留。 |
| E-04 | **飞书云文档（Docx）**：把报告写入飞书云文档 | Service → 飞书；应用身份调用 Docx API，目标 folder token；[connectors/feishu/docx/client.py](../../connectors/feishu/docx/client.py)、[workspace/research_scripts/presale_cumulative_order_compare.py](../../workspace/research_scripts/presale_cumulative_order_compare.py)（`--to-feishu`）；`FEISHU_DOCX_FOLDER_TOKEN` | **低/中**；Service 维护 Connector；文档文件夹所有者维护访问权限 | 有效（已实现，使用未核实） | 无当前运行（无近期记录） | 代码/配置（Connector、调用脚本、测试；核验 2026-12-16 午后） | 兼容：Connector 在 V3 结构中；没有发现近期调用链证据。 | 当前 folder 权限、使用频率、是否仍有报告需要人工推送。 |
| E-05 | **飞书云空间（Drive）数据集上传**：将单个 Parquet 上传到指定文件夹 | Service → 飞书 Drive；`drive/v1/files/upload_all` 或分片上传；tenant token；[connectors/dataset_publishing/README.md](../../connectors/dataset_publishing/README.md)、`connectors/dataset_publishing/` | **低（当前被阻断）**；Service 维护 Connector；飞书应用管理员维护 Drive scope；文件夹所有者维护协作权限 | 潜在（Drive scope 阻断） | 无当前运行（2026-12-10 上传失败） | 直接-历史（README 记录 API 错误 `99991672`，文件未上传；核验 2026-12-16 午后） | Connector 在 V3 结构中；不能把 dry-run/测试当作生产验收。 | 是否申请 Drive scope、目标文件夹和敏感数据审批、上传权限负责人。 |
| E-06 | **飞书妙搭（Miaoda）静态托管**：发布自包含 HTML 静态页面 | Service → 飞书妙搭；通过 `lark-cli` 用户 OAuth；`check`/`deploy`；默认身份文件 `mashang-data/.env`；[connectors/static_web_publishing/README.md](../../connectors/static_web_publishing/README.md)；`apps/*/deploy.json`；页面索引见 [apps/README.md](../../apps/README.md) | **中**；各应用维护者负责内容和隐私审查；Service 维护发布适配器；飞书平台/管理员维护应用和访问范围 | 有效（发布能力）；用户确认凭证已轮换 | 未核实（本次未访问线上；无当前发布操作） | 直接-历史/配置（README、deploy.json、static-dist；核验 2026-12-16 午后） | 发布 Connector 与 `deploy.json` 在 V3 中；App Secret 已由用户确认轮换，发布门禁解除。 | 线上页面可访问性、Miaoda OAuth/profile 状态、访问范围、当前页面名称是否更新；如 lark-cli profile 建于轮换前，需重新初始化。 |
| E-08 | **火山互娱 / 豆包 Global Search**：网页搜索原语 | Service/Connector → 外部搜索 API；`{VOLC_SEARCH_BASE_URL}/search_api/global_search`，Bearer `DOUBAO_SEARCH_GLOBAL_API_KEY`；[connectors/search/README.md](../../connectors/search/README.md)、[connectors/search/providers/doubao_global_provider.py](../../connectors/search/providers/doubao_global_provider.py)、`skills/doubao-search/` | **低/中**；Service 维护 Connector；外部供应商维护 API；独立项目 `mashang-auto-launch` 保留 vendored 客户端 | 有效（Connector 已实现） | 无当前运行（无近期调用证据） | 代码/配置（Connector、测试、变量名；未核实最近真实联网；核验 2026-12-16 午后） | 兼容：Connector 在 V3 中；与 D-06 硬编码 `feedcoopapi` 早源脚本不是同一接口。 | key 是否有效、使用量和费用、限频、外部项目 vendored 副本同步责任。 |
| E-09 | **火山引擎 OCR / 文档解析**：图片/文档识别 | Service 支持层 → 火山 SDK；`VOLCENGINE_ACCESS_KEY_ID` 等；[support/ocr/README.md](../../support/ocr/README.md)、`support/ocr/providers/volcengine_ocr_provider.py` | **低**；Service 支持层保留；MIIT 迁移后无当前业务消费者 | 潜在（支持层保留，无当前消费者） | 无当前运行 | 代码/文档（支持层、变量名；未核实当前调用；核验 2026-12-16 午后） | 非核心 V3 数据链路：本地支持能力，无 Service Job/Data 登记引用。 | 是否仍保留 Provider、key 有效性、未来是否用于其他应用。 |
| E-10 | **GitHub / GitHub Actions**：仓库远端、CI、评测产物和容器镜像发布入口 | Service ↔ GitHub；git remote、push/pull；[.github/workflows/workspace-ci.yml](../../.github/workflows/workspace-ci.yml)（push/PR、Python 3.11、eval、data-independent tests）、[.github/workflows/miit-monitor-ghcr.yml](../../.github/workflows/miit-monitor-ghcr.yml)（手动 dispatch，`main`）；[docs/releases/v3.0.0.md](../releases/v3.0.0.md) 记录发布前 CI 通过 | **中**；项目维护者负责工作流和仓库；GitHub 负责远端运行；Actions 产物不由 Service 本地控制 | 有效 | 按需（git remote/fetch 使用；CI 配置存在） | 直接-当前（`origin`、本地 fetch、工作流文件；核验 2026-12-16 午后）加直接-历史（release note 的 CI 回执） | 兼容：CI 是 V3 按范围验证入口；发布工作流仅用于特定应用。 | 最近一次 CI/工作流结果、分支保护、Actions 计费/权限、`origin` 推送权限。 |
| E-11 | **GitHub Container Registry（GHCR）**：MIIT Monitor 私有镜像 | Service 发布流程 → GHCR；手动 `operation=release/verify`；私有 Package 和拉取 Secret；[apps/MIIT_Monitor/deploy/ghcr.md](../../apps/MIIT_Monitor/deploy/ghcr.md)；`.github/workflows/miit-monitor-ghcr.yml`；镜像 `ghcr.io/zhangzihaodt/mashang-market-monitor`；本地 `.local/market-monitor/image-0.1.0.txt` 记录 digest | **中**；仓库/包管理员维护可见性、Package access、PAT 和 Secret；Service 维护工作流 | 有效（发布流程） | 未核实（2026-11-25 本地部署回执；本次未访问 GHCR） | 直接-历史（本地 image/部署回执；核验 2026-12-16 午后） | 特定应用部署，非通用 V3 发布入口；需按 `deploy/` 文档单独授权。 | Package 当前可见性/权限、tag 是否可用、Sealos 拉取 Secret 轮换、工作流当前状态。 |
| E-12 | **Sealos / Kubernetes**：MIIT Monitor 运行时容器、快照卷和访问入口 | Service 发布数据 → 外部集群；`kubectl` 与 [apps/MIIT_Monitor/deploy/README.md](../../apps/MIIT_Monitor/deploy/README.md)、[apps/MIIT_Monitor/deploy/sealos.yaml](../../apps/MIIT_Monitor/deploy/sealos.yaml)、`existing-sealos.py`；`.local/market-monitor/` 的 kubeconfig/验收产物（忽略、含凭证） | **中**；部署/运维维护集群、命名空间、入口、TLS 和 Secret；Service 维护应用代码和数据投影 | 有效（部署配置） | 未核实（2026-11-25 cutover 回执；本次未连接集群） | 直接-历史（`production-cutover-result.json` 记录 endpoint ready、正式/匿名访问检查；核验 2026-12-16 午后） | 应用部署边界，不是核心业务 Connector；与 V3 独立运行兼容，但需单独授权和发布流程。 | 当前 Pod/Service/Ingress 状态、TLS、快照刷新频率、凭据轮换；本次未验证。 |

## 3. Agent 宿主、编排与本机运行环境

| ID | 宿主 / 工具 / 职责 | 关系与接口（方向/方式/配置） | 耦合与维护责任 | 关系状态 | 运行状态 | 证据状态（来源/核验） | V3 兼容性 | 未确认 |
|---|---|---|---|---|---|---|---|---|
| H-01 | **DeepSeek Harness（DSH）Web GUI**：当前调查会话的 Agent 宿主；按需读取项目技能、文件和命令 | 宿主 → Service（发现、读取、调用）；Service → 宿主（Skills/文档）；`.dsh/skills/` 当前投影 3 个链接；调查时 `dsh web` 进程监听 `127.0.0.1:3080` | **低/中**；宿主维护自身运行和权限；Service 维护 Skill 源；项目不控制宿主调度 | 有效（当前宿主） | 运行中（当前会话） | 直接-当前（当前会话、进程/监听地址；核验 2026-12-16 午后） | 链接兼容但覆盖不全：`feishu-notification` 未投影到 `.dsh/skills/`，当前会话技能目录未暴露它。 | 宿主版本/部署位置、是否加载其他 Skill、是否补齐投影并验收。 |
| H-02 | **OpenCode**：独立开发、维护和研究宿主 | 宿主 → Service（文件/技能/配置）；[opencode.jsonc](../../opencode.jsonc) 启用本地 Playwright MCP（`npx @playwright/mcp@latest`）；`.opencode/skills/` 多个指向 `skills/` 的链接；`diagram-design` 指向仓外 sibling；调查时本机观察到 OpenCode server 进程 | **低/中**；用户/宿主维护进程和 MCP；Service 维护 Skill、命令和 `opencode.jsonc` | 有效（宿主配置） | 运行中（本机进程；仓库加载未核实） | 直接-当前（进程、配置文件、符号链接；核验 2026-12-16 午后） | 兼容：配置和技能适配器在；`feishu-notification` 未投影到 `.opencode/skills/`；`diagram-design` 为仓外链接。 | OpenCode 版本/会话是否使用本仓库、Playwright MCP 是否实际运行、仓外 link 版本与可达性。 |
| H-03 | **Codex / Codex plugin host**：Codex 会话与本地插件发现 | 宿主 → Service（读取插件/Skill/文档）；[.agents/plugins/marketplace.json](../../.agents/plugins/marketplace.json)、[plugins/automotive-order-analysis/.codex-plugin/plugin.json](../../plugins/automotive-order-analysis/.codex-plugin/plugin.json) | **低**；宿主维护安装/权限；Service 维护插件包 | 潜在（插件清单） | 无当前运行 | 代码/配置（marketplace、插件 manifest；核验 2026-12-16 午后） | 兼容：插件为 Codex 清单格式；安装不授予数据权限。 | 是否已安装、加载版本/commit、是否需要重新打包或签名。 |
| H-04 | **DSH-superagent prototype（已退役）**：曾为外部 Agent 调度/执行宿主；Local LaunchAgent 与 svc 注册已移除 | 外部宿主 → Service（历史 Jobs/相关数据）；Service 不自动调用宿主 | 历史边界；不再是当前依赖 | 已断开（External Runtime Retirement V1.0，2026-12-21） | 已停止（LaunchAgent 已停止并移出 `~/Library/LaunchAgents`，无进程） | 直接-当前：`launchctl print` 找不到服务，svc 当前清单无此注册；[退役记录](../releases/external-runtime-retirement-v1.md) | 已退役，不得恢复重装 | 只保留历史任务与会话证据，不再读取、加载或运行 |
| H-05 | **Service Scheduler（已退役）**：项目内部常驻调度与 daily pipeline/event monitoring 历史实现 | 本地脚本 → Service 数据刷新与监控（历史）；`jobs/scheduling/sales_scheduler.py` 已删除，`make sales-scheduler` 已移除 | 已退役；无常驻调度入口 | 已移除（External Runtime Retirement V1.0，2026-12-21） | 已停止；无进程、无启动入口 | 直接-当前：Makefile 无 `sales-scheduler`，目录 `workspace/plans` 已移除；[退役记录](../releases/external-runtime-retirement-v1.md) | 已退役，不得恢复 | 历史验收保留，不再作为可运行入口 |
| H-06 | **mashang-hub / Hub Worker**：历史个人任务编排和远程执行 | 外部 Hub → OpenCode/Worker → Service（历史）；sibling `../mashang-hub` README 明确 `DECOMMISSIONED (2026-12-02)`；本机无 Hub 进程，`127.0.0.1:4096` 未监听 | **低（退役）**；无当前维护责任；历史记录保留 | 历史（已退役） | 已停止（无进程/端口） | 直接-当前（进程/端口观察）加文档（README）；核验 2026-12-16 午后 | 不兼容为当前链路；只保留历史检索价值。 | 除非明确重新激活；任何恢复都需新决策。 |
| H-07 | **ChatGPT Data App（旧托管）**：CPCA Weekly 旧版发布位置 | 外部 ChatGPT 托管 → 外部读者（历史）；Service 仓库已迁出；[apps/CPCA_weekly/README.md](../../apps/CPCA_weekly/README.md) 记录从 `china-automotive-market-monitor` 迁出、旧 `.openai/hosting.json` 和 Data App 运行时不保留；旧外部实例不会自动下线 | **低**；旧应用所有者需自行在 ChatGPT 侧取消发布；本仓库不控制 | 历史（旧托管） | 未核实 | 文档（README；2026-12-16 午后读取） | 非当前 V3 交付；仅作为迁移来源和历史说明。 | 旧实例是否仍在线、是否含过期内容、是否应由所有权人取消发布。 |
| H-08 | **Codex App Server**：P0 冷启动评测所用的外部模型/工具宿主 | 外部评测宿主 → 归档的 Service 源码/合成数据；不是生产调用；[docs/architecture/migration-v3-p0-cold-start.md](migration-v3-p0-cold-start.md) 记录 Codex App Server 0.174.0、模型 `gpt-6.2-sol`、30 个只读会话；证据在 `workspace/scratch/v3-p0-evidence/`（忽略/本地） | **低（一次性评测）**；评测者维护环境和记录；Service 提供冻结源码 | 历史（P0 评测） | 无当前运行 | 文档/历史（P0 文档与本地证据；核验 2026-12-16 午后） | 非生产链路；V3 评测基线已记录。 | 当前模型服务版本、凭证、是否重放；不在本阶段恢复。 |
| T-01 | **Python / uv / PyPI**：应用与测试运行环境；锁定依赖 | 本地环境 ↔ PyPI/uv 锁定文件；不是业务 API；[pyproject.toml](../../pyproject.toml)、[uv.lock](../../uv.lock)；CI 使用 Python 3.11 + uv 0.7.9；调查时本机 `.venv` Python 3.13.5、uv 0.7.9 | **中**；工程维护者维护锁和版本；CI/用户安装 | 有效（运行环境） | 按需（本机/CI） | 直接-当前（版本命令、锁文件；核验 2026-12-16 午后） | 兼容：V3 依赖治理路径；本地与 CI Python 版本差已在 README 记录。 | 新依赖安装镜像/许可证、本地与 CI 版本差异的回归覆盖。 |
| T-02 | **Node / npm / npx / Playwright MCP / Chrome**：OpenCode 浏览器和网页研究工具 | OpenCode 宿主 → 本地 Node/npx → 外部浏览器/网站；[opencode.jsonc](../../opencode.jsonc) 的 `playwright` MCP；`@playwright/mcp@latest` 通过 `npx` 获取；调查时 Node v26.5.0、npx 可用、Chrome.app 存在 | **低/中**；OpenCode/开发者维护 MCP 和浏览器；Service 不启动它 | 有效（宿主配置） | 按需/未核实（配置启用；未确认当前 MCP 运行） | 配置/工具存在（`opencode.jsonc`、版本命令；核验 2026-12-16 午后） | 宿主工具，不是 Service Connector；不影响 V3 核心资产。 | MCP 版本、下载来源、浏览器 profile/登录态、下载目录清理。 |
| T-03 | **lark-cli / 飞书用户 OAuth**：Miaoda 静态发布工具 | Service 发布命令 → 本地 `lark-cli` → 飞书；独立 profile 和用户身份；[connectors/static_web_publishing/README.md](../../connectors/static_web_publishing/README.md)、[docs/数据获取/miaoda_static_deployment_adapter.md](../数据获取/miaoda_static_deployment_adapter.md)；默认身份文件 `../mashang-data/.env`；调查时 `lark-cli 1.0.90` | **中**；部署者维护 profile、登录和身份文件；Service 维护适配器 | 有效（工具）；用户确认凭证已轮换 | 按需/未核实（工具存在；profile/OAuth 未核实） | 直接-当前（CLI 版本；配置/文档；核验 2026-12-16 午后） | 发布路径保留；用户已确认 App Secret 轮换，发布门禁解除。 | 当前 profile/OAuth、身份文件格式/权限、是否已按新 secret 重新初始化 profile、访问范围。 |
| T-04 | **Pandoc / WeasyPrint / Chrome / 图像渲染工具链**：本地文档/HTML/图表交付 | 本地工具 → Service 产物；不经过服务 API；[README.md](../../README.md) 的系统工具要求；`support/documents/`、`support/reports/`；调查时 Pandoc 3.6.4、Python WeasyPrint 可导入、Chrome.app 存在 | **低**；工程维护者维护本机工具；Service 提供渲染入口 | 有效（本地交付工具） | 按需（工具可用；无持续进程） | 直接-当前（版本/import 检查；核验 2026-12-16 午后） | 兼容：V3 本地交付工具链；不是外部业务系统。 | 各工具版本/字体/无头浏览器配置；CI 是否已装同等工具。 |
| T-05 | **Docker / kubectl / gh 等部署工具**：GHCR/Sealos 发布与诊断 | 本地 CLI → 外部 GitHub/Sealos；按需；apps/MIIT_Monitor/deploy/、[.github/workflows/miit-monitor-ghcr.yml](../../.github/workflows/miit-monitor-ghcr.yml)；调查时 Docker 29.5.3、kubectl 1.34.1、gh 2.103.3 存在 | **低**；部署/运维维护 | 有效（部署工具） | 按需（本轮未执行部署） | 直接-当前（版本命令；核验 2026-12-16 午后） | 部署支持，非核心 V3 运行依赖。 | 当前 kube context、registry 权限、gh 登录、Sealos 集群可达性。 |
| T-06 | **本地凭证与运行配置**：`.env`、`.dsh`/`.opencode`、OpenCode 用户 env、`mashang-data/.env`、`.local/market-monitor/`、`~/.config/opencode/.env` | 本机配置 → Service/宿主；只作为访问边界存在，不入库；变量名仅按名称记录：Tableau PAT、Feishu、Bitable、Volcengine、Doubao、OpenCode 等；`.local/market-monitor/kubeconfig.yaml` 存在 | **高（权限）/低（业务）**；个人/运维维护，禁止提交；Service 代码只通过 env 读取 | 有效（本地凭证边界） | 按需读取；不在仓库 | 直接-当前（变量名、文件存在；凭据值未读取/输出；核验 2026-12-16 午后） | 兼容性需审计：V3 要求凭证在本地，但宿主/相邻仓库和旧变量令责任边界不清晰。 | 变量归属/轮换/撤销、是否仍被其他仓库或宿主使用、是否清理过期配置。 |

## 4. 外部消费者、平级项目与历史宿主（外部 → Service 资产）

| ID | 外部项目 / 消费者 | 关系与接口（方向/方式） | 耦合与维护责任 | 关系状态 | 运行状态 | 证据状态（来源/核验） | V3 兼容性 | 未确认 |
|---|---|---|---|---|---|---|---|---|
| P-01 | **mashang-auto-launch**（独立竞品营销事件监控服务，原 `research_apps/auto_launch/`） | Service → 外部项目（capability 源）；不反向导入 Service；`../mashang-auto-launch/capabilities/VENDORED.md` 记录从 `mashang-service/capabilities/` vendored notify/search；README 明确不再从 Service 导入业务代码 | **低/中**；外部项目维护自身运行；Service 维护 canonical notify/search；无运行时依赖 | 历史（派生，手工同步） | 无当前运行 | 文档/配置（VENDORED、README；核验 2026-12-16 午后） | 路径漂移：vendored 文档仍写旧 `mashang-service/capabilities/`，V3 canonical 已是 `connectors/`。 | 当前同步版本、哪些能力仍被使用、是否需要共享包方案。 |
| P-02 | **mashang-knbase** | Service/DSH → 外部知识库/笔记（可能只读引用）；其库内有 `service 与 superagent的 DSH 关系.md`、周报等笔记；未发现 Service 导入它 | **低**；外部知识库维护 | 潜在（知识库引用） | 无当前运行 | 文档（笔记引用；核验 2026-12-16 午后） | 非 V3 运行时；若作为知识消费方，需隔离引用。 | 是否自动同步 Service 文档、由谁维护、是否包含过期架构结论。 |
| P-03 | **mashang-nev-apeal** | 从 Service 迁出的独立研究归档；外部项目不导入 Service；README/AGENTS 记录原 `mashang-service/research_apps/nev_apeal/`，迁移 2026-11-04，状态 `FROZEN`/`COMPLETE` | **低/历史**；外部项目维护 | 历史（迁出/冻结） | 无当前运行 | 文档（AGENTS/README；核验 2026-12-16 午后） | V3 不依赖；保留为独立归档，不自动恢复。 | 是否仍有新数据波次、归档数据（`data/source.sav`）所有者。 |
| P-04 | **mashang-product-expert** | 从 Service 迁出的独立研究应用；不导入 Service；AGENTS 明确产物写自身 `runs/`/`reports/`，不写 Service dataset | **低/历史**；外部项目维护 | 历史（迁出） | 无当前运行 | 文档（AGENTS；核验 2026-12-16 午后） | V3 不依赖；如重新接入需单独定义。 | 是否有共享资产需求、当前使用状态。 |
| P-05 | **mashang-overseas** | 独立出海研究项目，与 Service 平级；未发现直接代码/数据依赖；README 明确研究产物保存在本项目内 | **无直接耦合**；外部项目维护 | 无直接关系（已核对） | 无当前运行 | 文档（sibling README；核验 2026-12-16 午后） | 非 V3 依赖。 | 是否未来共享 Service 的某些数据/Skill（未确认）。 |
| P-06 | **diagram-design**（仓外技能仓库） | 外部上游 Skill → Service 宿主（OpenCode）；`.opencode/skills/diagram-design` 符号链接指向 `../diagram-design/skills/diagram-design`；非 `skills/` 内的项目技能源 | **低**；上游维护；OpenCode 通过链接发现 | 有效（宿主外部技能链接） | 按需（链接存在；当前加载未核实） | 直接-当前（符号链接、目标目录；核验 2026-12-16 午后） | V3 宿主适配：项目技能源仍在 `skills/`，此链接为宿主特定外部技能；不纳入 Service 业务资产。 | 上游版本、断链后的行为、是否允许随项目分发。 |
| P-07 | **mashang-workspace**（历史名） | 历史要求/脚本中的文档引用；非当前仓库；`workspace/scratch/`、相关研究文档和旧日志提到 `mashang_workspace/`；相邻目录 `../mashang-workspace` 不存在 | **无当前运行责任**；历史资料保留 | 历史（目录不存在） | 无当前运行 | 文档/日志引用加直接-当前（目录缺失；核验 2026-12-16 午后） | 不与 V3 兼容为调用入口；应使用当前 `skills/`、`workspace/`、`data/`。 | 旧资料清理、日志中的旧路径是否造成误导。 |
| P-08 | **mashang-service 外部代码/数据读者** | Service → 外部（GitHub 克隆者、外部研究仓库、宿主 Agent）；GitHub 远端、公开/私有插件安装、技能发现；仓库不提供远程服务 | **低**；仓库发布者/维护者，使用者自行审核授权 | 有效（仓库读者） | 未核实（本次仅观察到本机读取） | 直接-当前（git remote、当前宿主读取；核验 2026-12-16 午后）；未量化其他消费者 | 兼容：以 git 仓库和插件包交付；数据/凭证不外带。 | 其他克隆/安装者、是否存在远端缓存或旧副本。 |
| P-09 | **外部读者/群成员/妙搭页面访问者**（交付受众） | Service 产物 → 外部读者；通过飞书群、Bitable、Miaoda 页面或报告文件；结合 E-01、E-02、E-03、E-06 | **中（业务副作用）**；业务发送方和平台管理员负责授权与收件范围 | 有效（交付受众） | 按需（有历史发送/发布；当前群/页面范围未核实） | 直接-历史（发送/发布记录）加配置（核验 2026-12-16 午后） | 符合 V3 授权原则：发送/发布前需单独授权；不能仅凭工具可用性判断受众。 | 当前群成员、页面访问权限、数据脱敏和撤回机制。 |

## 5. 未核实问题与后续核查建议

### 5.1 本轮关闭的运行事实（2026-12-21）

- **DSH-superagent 已退役**：2026-12-21 先核对当前 profile/settings 只配置 `zhangzihaoDT/mashang-service`，其他项目没有打开 Ticket 或活动 Job；最后一次跨项目 CPCA 预检已于 2026-12-10 结束。随后停止 `local.dsh.superagent`，移出 LaunchAgent plist 并删除 svc 当前清单中的注册。原状态库中仍有两张自 2026-12-20 起未关闭的 mashang-service Ticket 记录，属于本项目历史状态，不是当前运行任务。
- **项目内 Scheduler 已退役**：`jobs/scheduling/sales_scheduler.py`、`make sales-scheduler` 与整个 `workspace/plans/` 已移除；没有常驻调度进程。2026-12-17 的验收记录保留为历史。
- **当前宿主**：DSH Web 仍在 127.0.0.1:3080 运行，`.dsh/skills/` 已投影 8 个项目技能；DSH 原生 schedule 的两条 mashang-service active 任务保留。OpenCode server 仍在 127.0.0.1:4196 运行，但 cwd 为 `.../content`。
- **本机调度残留**：用户级 `crontab -l` 退出码 0、输出为空；5 个历史 `local.mashang.scheduler.*` 标签和 `com.mashang.dataset.update` 已持久标记为 disabled（无 plist、无加载服务）。launchd 的 disabled 覆盖记录保存在 root 所有的系统文件中，没有删除接口；不影响当前运行。

### 5.2 当前缺口与未核实项

- **Miaoda、GHCR**：三个本地发布包 `check` 为 ready，`lark-cli 1.0.90` 存在；本轮没有访问线上页面，也没有验证 GHCR 当前凭据/权限。
- **GHCR / Sealos**：Sealos 的 `market-monitor-candidate` 运行中且与本地 GHCR digest 一致；未重新发布或重启。
- **GitHub**：`gh auth status` 当前 token 无效，GitHub HTTPS 在本环境网络受限；Actions 最新状态未核实。`kubectl` 默认 context 为空，项目 `.local/market-monitor/kubeconfig.yaml` 的 `ns-m8unek1g` context 可用。
- **OpenCode**：观察到 server 进程及项目配置，但其 cwd 为另一个项目，不能算作本项目当前消费者；无法仅凭进程判断它是否加载过本仓库。
- **凭证**：`.env` 有 27 个变量名；`FEISHU_APP_RECIPIENTS_FILE` 已配置且白名单文件存在。

### 5.3 V3 架构与文档漂移

- 2026-12-21 已修复：`store_info.csv` 的外部路径描述；`connectors/notify/README.md` 中已删除的 `presale_metrics_to_feishu.py` 消费者；`workspace/plans/` 整套过时目录；根 README/AGENTS 与本文中已退役 Scheduler / DSH-superagent 的当前表述。
- `mashang-data` CPCA 出口说明仍引用旧 `mashang-service/shared/loaders/cpca_briefing_loader.py`；当前权威路径是 `data/loaders/cpca_briefing_loader.py`。
- `mashang-auto-launch` vendored 说明仍以 `mashang-service/capabilities/` 为 canonical；V3 已是 `connectors/`。
- `data/archive/market/cpca_weekly/README.md` 与 `docs/数据获取/cpca_market_research.md` 仍含旧路径/旧 AKShare 月表描述；归档与历史文档保持历史口径。
- `docs/architecture/migration-v3-p0.md` 的历史审计路径不当作当前契约。

### 5.4 凭证/遗留配置观察

- `.env` 中以下变量仍无当前仓库代码引用：`BAIDU_API_KEY`、`DEEPSEEK_API_KEY`、`FIRECRAWL_API_KEY`、`TAVILY_API_KEY`、`WIKI_NODE_TOKEN`、`FEISHU_ENCRYPT_KEY`、`FEISHU_VERIFICATION_TOKEN`、`VOLCENGINE_IMAGEX_ENDPOINT`、`VOLCENGINE_VISUAL_ENDPOINT`。变量存在不证明关联系统在运行；只记录名称，不读取值。
- `SAIC_USERNAME`/`SAIC_SECRET_PASSWORD` 现在也出现在 `.env`，但当前只有 SAIC 观星台研究报告引用，业务代码没有读取，入口为研究脚本。
- `OPENCODE_API_KEY` 不在仓库 `.env` 中，但在本机 OpenCode 用户配置中存在；该路径由用户环境维护，不属于 Service 仓库凭证。
- `data/archive/market/gasgoo/fetch_gasgoo_data.py` 导入的 `akshare` 未在 [pyproject.toml](../../pyproject.toml) 声明；它仍属于历史归档脚本。

### 5.5 后续建议

1. 如需彻底删除 launchd 的旧 disabled 覆盖记录，需管理员修改系统持有的 launchd 状态文件；当前没有任何已加载服务或可执行入口。
2. 在独立授权下核对 Miaoda 线上页面和 GHCR 当前凭据/权限；Sealos 当前 Pod 已在本轮只读确认。
3. 对 `.env` 中无引用变量建立归属清单，按“保留/轮换/撤销”分别处理；不在清单中复制任何凭证值。
4. 不恢复已退役的 Scheduler、DSH-superagent 或旧 LaunchAgent；任何新增定时能力仍不通过新增调度框架实现。

## 6. 核查证据索引

### 仓库内

- 架构与协议：[AGENTS.md](../../AGENTS.md)、[README.md](../../README.md)、[docs/architecture/service-asset-map.md](service-asset-map.md)、[docs/architecture/migration-v3-p0.md](migration-v3-p0.md)、[docs/architecture/migration-v3-p0-cold-start.md](migration-v3-p0-cold-start.md)、[docs/releases/v3.0.0.md](../releases/v3.0.0.md)
- 数据源与更新：[docs/数据获取/README.md](../数据获取/README.md)、[docs/数据获取/dataset_operations.md](../数据获取/dataset_operations.md)、[data/updater/README.md](../../data/updater/README.md)、[data/contracts/dataset_registry.py](../../data/contracts/dataset_registry.py)
- 外部接口：[connectors/notify/README.md](../../connectors/notify/README.md)、[connectors/feishu/README.md](../../connectors/feishu/README.md)、[connectors/tableau/tableau_export.py](../../connectors/tableau/tableau_export.py)、[connectors/search/README.md](../../connectors/search/README.md)、[connectors/dataset_publishing/README.md](../../connectors/dataset_publishing/README.md)、[connectors/static_web_publishing/README.md](../../connectors/static_web_publishing/README.md)
- 应用与部署：[apps/README.md](../../apps/README.md)、[apps/MIIT_Monitor/README.md](../../apps/MIIT_Monitor/README.md)、[apps/MIIT_Monitor/deploy/README.md](../../apps/MIIT_Monitor/deploy/README.md)、[apps/MIIT_Monitor/deploy/ghcr.md](../../apps/MIIT_Monitor/deploy/ghcr.md)、[apps/CPCA_weekly/README.md](../../apps/CPCA_weekly/README.md)
- 研究与公开站点：[workspace/research_scripts/cpca_weekly_early_signal.py](../../workspace/research_scripts/cpca_weekly_early_signal.py)、[workspace/configs/cpca_weekly_sources.json](../../workspace/configs/cpca_weekly_sources.json)、[workspace/outputs/reports/saic_automation_research/research.md](../../workspace/outputs/reports/saic_automation_research/research.md)、[docs/数据获取/feishu_doc_ingestion.md](../数据获取/feishu_doc_ingestion.md)
- 宿主与插件：[opencode.jsonc](../../opencode.jsonc)、[.opencode/README.md](../../.opencode/README.md)、[.dsh/skills/](../../.dsh/skills/)、[.agents/plugins/marketplace.json](../../.agents/plugins/marketplace.json)、[plugins/automotive-order-analysis/README.md](../../plugins/automotive-order-analysis/README.md)
- CI 与共享契约：[.github/workflows/workspace-ci.yml](../../.github/workflows/workspace-ci.yml)、[.github/workflows/miit-monitor-ghcr.yml](../../.github/workflows/miit-monitor-ghcr.yml)、[support/verification/README.md](../../support/verification/README.md)

### 调查时相邻仓库与本机（不随本仓库版本化）

- `../mashang-data/README.md`、`../mashang-data/CPCA/README.md`、`../mashang-data/MIIT/README.md`、`../mashang-data/.gitmodules`
- `../mashang-auto-launch/capabilities/VENDORED.md`、`../mashang-hub/README.md`、`../mashang-nev-apeal/AGENTS.md`、`../mashang-product-expert/AGENTS.md`、`../mashang-overseas/README.md`
- `../dsh-superagent-prototype/`、`../获取微信群聊记录/output/parquet/`、`/Users/zihao_/Documents/coding/dataset/original/`
- `.local/logs/scheduler/`、`.local/logs/production-jobs/`、`.local/market-monitor/`、本机 LaunchAgents 与本机进程列表

> 本清单记录的是关系、证据和未确认项，不是对外部系统的授权。任何后续刷新、发送、发布或权限变更，仍须按其现有协议单独授权。
