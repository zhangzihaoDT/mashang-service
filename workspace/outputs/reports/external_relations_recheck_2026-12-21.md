# external-relations.md 46 条关系复核（2026-12-21）

> **退役前快照说明**：本表在 [External Runtime Retirement V1.0](../../../docs/releases/external-runtime-retirement-v1.md) 的 P1/P2 动作之前完成；H-04/H-05 等行保留的是当时状态。退役后的当前状态以该退役记录和 [external-relations.md](../../../docs/architecture/external-relations.md) 的 2026-12-21 复核为准。

- **基线**：`docs/architecture/external-relations.md` 的 46 个 ID（D-01–D-12、E-01–E-06、E-08–E-12、H-01–H-08、T-01–T-06、P-01–P-09）。
- **当前对象**：`mashang-service` 工作树；HEAD 为 `eb07c3c`（2026-12-21），另含调查时点已有未提交改动。
- **方式**：只读核对代码与配置、数据登记时点、本机进程/LaunchAgent、DSH 原生 schedule 存储、Sealos 只读资源，以及本地发布包检查；没有刷新、发送、发布或部署。
- **网络局限**：本环境的 GitHub HTTPS 与本机线上入口 HTTPS 直连失败；不能据此判定对方离线。CI、Miaoda 线上页、GHCR 当前仓库权限未重新访问。

## 结论

1. 46 个 ID 全部仍在；未发现新的、以 API 或凭证接入的生产级外部系统。46 条之外可见到研究报告 HTML 里的 Plotly CDN 前端外链，不是服务端业务依赖。
2. 最主要的“改判”是 **D-04**：`store_info.csv` 已从仓外 `original` 迁到 `data/production`，由 Tableau 直写（`eb07c3c`）；仓外 `original` 现在只剩历史重建和研究读取。
3. **H-01** 的当前消费者比基线多：`.dsh/skills` 现投影 8 个项目技能，DSH 原生 schedule 中有两条 active 的 mashang-service 任务（每日 08:50 daily 日报；每日 09:00 LS9M1 监控至 12-31）。它们通过 Make 入口执行，不经过项目内 Scheduler。
4. **E-01** 的本地 allowlist 已配置（1 个 group、1 个 user），`feishu-notification` 已投影到 DSH 与 OpenCode；12-16/17 有 `feishu_app` 真实发送回执。仍没有内置业务脚本把 `feishu_app` 当常规发送通道。
5. **E-02** 当前仓库内通过 `notify()` 调用的业务消费者只有四个（不含通用 CLI）：`skills_order_observation_daily.py`、`vehicle_sales_monitor.py`、`monthly_sales_order_type_to_feishu.py`、`daily_dc_inventory_change.py`。`presale_metrics_to_feishu.py` 已不存在，但 `connectors/notify/README.md` 和 `workspace/plans/catalog.json` 仍引用它。
6. **D-02** 上游 CPCA 出口已更新到 2026-12-13（143 期），`apps/CPCA_weekly/data/reviewed_snapshot.json` 仍停在 2026-12-06；代码消费者有效，但尚未消费最新出口。
7. **E-12** 现场读取到 `ns-m8unek1g` 下 `market-monitor-candidate` 1/1、Pod 2/2 Running，使用与 `.local/market-monitor/image-0.1.0.txt` 相同的 GHCR digest。**E-11** 由此有当前运行中的消费方；公网 HTTPS 复测受本环境网络限制未完成。
8. **H-04** `local.dsh.superagent` LaunchAgent 仍加载且 running（PID 830），但其 business root 指向不存在的 `state/mashang-service.disconnected`，其旧 schedule 存储仅有一条 ended 任务，不能算作当前 mashang-service 消费者。**H-05** 项目内 Scheduler 当前未运行（09:05–09:09 曾启动并已停止）。
9. **H-02** 当前 OpenCode server（127.0.0.1:4196，PID 944）cwd 是 `/Users/zihao_/Documents/github/content`，不是 mashang-service；项目内 `.opencode` 配置仍在，但不能据此认定当前在消费本项目。
10. **T-05**：`gh auth status` 当前 token 无效；`kubectl` 默认 context 为空，但 `.local/market-monitor/kubeconfig.yaml` 的 `ns-m8unek1g` context 能读取到上述部署；`kubectl` 客户端 v1.34.1。
11. 目前 `.env` 有 27 个变量名；`FEISHU_APP_RECIPIENTS_FILE` 已设置且对应白名单文件存在。`SAIC_USERNAME`/`SAIC_SECRET_PASSWORD` 也在 `.env` 中，但只有 SAIC 研究报告引用，业务代码没有读取。9 个历史变量仍无当前代码引用。

## 46 条复核表

| ID | 当前实际消费者 / 入口 | 复核判断 |
|---|---|---|
| D-01 | `data/updater/` 的 Tableau updater、`update_all_datasets.py`、`jobs.production` 的刷新 Job | 维持“有效、按需”；本轮有实际刷新：order_data 09:10、store_info 09:25、delivery 12-18、TP&MIX 12-17 |
| D-02 | `data/loaders/cpca_briefing_loader.py`、`apps/CPCA_weekly/scripts/prepare_snapshot.py` | 链路有效；上游到 12-13（143 期），本地快照仍为 12-06，**消费者落后一期** |
| D-03 | `apps/MIIT_Monitor` 的 sources 配置、static-dist 快照 | 文件依赖有效；159 条记录/照片，refreshed 12-11；无新刷新证据 |
| D-04 | `rebuild_order_data_parquet.py`；SAIC 研究脚本；`presale_cumulative_order_compare.py` 的仓外 PK CSV | **改判**：原始目录仍有历史/研究依赖；`store_info.csv` 不再由它提供给生产（见 D-01/eb07c3c） |
| D-05 | `apps/market/voc_theme_analysis.py` 读归档；`data/archive/wechat/sync.py` 仍可人工读外部目录 | 历史归档；无当前运行 |
| D-06 | `workspace/research_scripts/cpca_weekly_early_signal.py` 硬编码 FeedCoop API | 历史研究路径；Skill/Make/Job 入口已移除 |
| D-07 | `data/archive/market/gasgoo/fetch_gasgoo_data.py` 等 | 历史归档；无当前入口 |
| D-08 | `saic_group_order_daily_parse.py`、`saic_group_order_query.py`、`group_order_launch_compare.py` | 潜在/研究；`.env` 现有 SAIC 变量名，但无业务代码读取 |
| D-09 | `opencode.jsonc` 的 Playwright MCP 配置、人工浏览器路径 | 潜在人工方法；无当前 Playwright MCP 进程 |
| D-10 | 公开站点研究文档、历史归档 | 潜在研究；无当前自动调用 |
| D-11 | 旧 AKShare 月表路径 | 历史；目录不存在，无当前消费者 |
| D-12 | `tesla_monthly_wholesale_retail_export.csv`、`tesla_wholesale_export_report.py`、`make tesla-report` | 按需人工维护；数据仍到 2026-08，未进 dataset_registry |
| E-01 | `connectors/notify`、`skills/feishu-notification`；本地 allowlist；`.dsh`/`.opencode` 投影 | **状态更新**：allowlist 已配置，12-16/17 有 self/imm 真实发送回执；无内置业务脚本常驻使用 |
| E-02 | `skills_order_observation_daily.py`、`vehicle_sales_monitor.py`、`monthly_sales_order_type_to_feishu.py`、`daily_dc_inventory_change.py` | 有效；旧 `presale_metrics_to_feishu.py` 消费者已不存在（文档残留） |
| E-03 | daily observation 写 Bitable；`competition_pk_to_csv.py` 只读拉取 | 有效；竞争 PK 数据为 12-11 手工同步；DSH 08:50 任务将走每日观察写入 |
| E-04 | `connectors/feishu/docx`；`presale_cumulative_order_compare.py --to-feishu` | 有效能力；无近期实际调用证据 |
| E-05 | `connectors/dataset_publishing` | 仍为潜在：README 记录 12-10 Drive scope 拒绝（99991672），没有成功上传 |
| E-06 | `connectors/static_web_publishing`；`apps/CPCA_weekly`、`apps/MIIT_Monitor`、`apps/user_profile_dashboard` 的 deploy.json | 本地三个包 `check` 均 ready；`lark-cli 1.0.90` 存在；线上状态未核验 |
| E-08 | `connectors/search`、`skills/doubao-search/scripts/search.py` | 有效能力；无近期调用证据；Skill 已投影 |
| E-09 | `support/ocr` 支持层 | 潜在；没有 Job/业务脚本当前消费者 |
| E-10 | 本地 `origin`、两个 GitHub Actions workflow、git 历史 | 本地配置存在；`gh` token 无效，GitHub HTTPS 亦受本环境网络限制；CI 最新状态未核验 |
| E-11 | `miit-monitor-ghcr.yml`；Sealos 正在运行的 `market-monitor-candidate` 镜像 | **有运行中的消费证据**：Pod 2/2 Running，digest 与本地 image-0.1.0.txt 一致 |
| E-12 | `.local/market-monitor/kubeconfig.yaml`、`kubectl`；`ns-m8unek1g` | **本轮核实**：1/1 deployment、2/2 Pod Running；未从本环境验证公网入口 |
| H-01 | 当前 DSH Web（127.0.0.1:3080，PID 3942）；`.dsh/skills` 8 个项目 Skill；两条 active DSH 原生任务 | **状态更新**：当前会话 + 两条 mashang-service 定时自动化均以它为宿主 |
| H-02 | OpenCode server 127.0.0.1:4196（PID 944）；项目 `.opencode/skills` 与 Playwright 配置 | 进程 cwd 为 `.../content`；**不能确认是当前项目消费者** |
| H-03 | `.agents/plugins/marketplace.json`、`plugins/automotive-order-analysis` Codex 清单 | 潜在配置；未见 Codex 宿主进程 |
| H-04 | `local.dsh.superagent` LaunchAgent/进程（PID 830） | 进程仍 running，但 business root 缺失且旧 schedule 只有 ended 记录；**对本项目无当前调用证据** |
| H-05 | `make sales-scheduler` / `jobs/scheduling/sales_scheduler.py` | 已停止；本轮日志 09:05 启动、09:09 停止；DSH 两条自动化不经过它 |
| H-06 | `../mashang-hub` 目录存在；本机无 Hub 进程/4096 监听 | 历史已退役，维持 |
| H-07 | 无 `.openai/hosting.json`；旧 ChatGPT Data App | 历史；线上是否仍在线未核验 |
| H-08 | `workspace/scratch/v3-p0-evidence/` 仍存在 | 历史评测证据；无当前运行 |
| T-01 | 本机 Python 3.13.5、uv 0.7.9；CI 仍为 Python 3.11 | 当前运行环境；版本格局未变 |
| T-02 | Node 26.15.0、npx 11.21.3、Chrome；`opencode.jsonc` 的 Playwright MCP | 配置可用；无当前 MCP 进程 |
| T-03 | `lark-cli 1.0.90`；Miaoda 发布适配器 | 工具存在；profile/OAuth 本轮未核实 |
| T-04 | Pandoc 3.6.4、WeasyPrint 69.0、Chrome 存在 | 按需本地交付工具，仍有效 |
| T-05 | Docker 29.5.3、kubectl 1.34.1、gh 2.103.3；显式 kubeconfig context | **状态更新**：默认 context 为空；显式 kubeconfig 可用；gh token 无效 |
| T-06 | `.env`（27 个变量名，600）、`.local/market-monitor/kubeconfig.yaml`、allowlist | **状态更新**：allowlist 已配置；9 个变量仍无代码引用；SAIC 变量名已出现在 `.env` |
| P-01 | `../mashang-auto-launch` 存在；无代码导入/运行证据 | 历史派生项目；维持无运行时依赖 |
| P-02 | `../mashang-knbase` 存在；无仓库内代码依赖 | 潜在知识库引用；本轮未确认自动同步 |
| P-03 | `../mashang-nev-apeal` 存在 | 历史迁出；无当前运行 |
| P-04 | `../mashang-product-expert` 存在 | 历史迁出；无当前运行 |
| P-05 | `../mashang-overseas` 存在 | 无直接关系；无当前运行 |
| P-06 | `.opencode/skills/diagram-design` 符号链接 → `../diagram-design/skills/diagram-design` | 宿主外部技能链接仍有效；不进入 `.dsh/skills` |
| P-07 | `../mashang-workspace` 已缺失 | 历史；无当前依赖 |
| P-08 | git `origin`、仓库克隆与宿主读取 | 外部读者数量仍无法量化 |
| P-09 | 飞书群/用户、Miaoda 三页；历史真实发送/发布；DSH 待发两条任务 | 有效交付受众；当前成员/访问范围未核验 |

## 文档漂移（本轮发现）

- `docs/architecture/data-governance.md:19` 和 `data/README.md:44` 仍称 original 中的 `store_info.csv` 是门店活跃依赖；当前代码 `data/contracts/dataset_registry.py:37` 已指向 `data/production/store_info.csv`，`store_info_to_csv.py` 直接写该路径。
- `connectors/notify/README.md:105` 仍列 `workspace/research_scripts/presale_metrics_to_feishu.py`，但该文件已不存在；`make presale-snapshot` 现直接走 `vehicle_sales_monitor.py --presale-snapshot`。
- `workspace/plans/catalog.json` 多个 `implementation` 仍指向 `workspace/utility_scripts/` 和已删除的 `presale_metrics_to_feishu.py`；`integration_status` 仍是 `prepared_not_connected`。
- `docs/architecture/external-relations.md` 的 DSH 3 个技能投影、allowlist 未配置、Scheduler 无 DSH 原生任务等描述是 12-16 时点，不是本轮现状；本轮 DSH 已有 8 个项目技能投影和两条项目自动化。
- `docs/architecture/external-relations.md` 的 D-02 上游 CPCA 数据（142 期到 12-06）已被 143 期到 12-13 取代。
