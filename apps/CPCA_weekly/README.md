# CPCA Weekly — 中国乘用车零售周报

由 ChatGPT Data App `china-automotive-market-monitor` 迁移而来的独立静态报告页。页面不再依赖 ChatGPT 托管或 Data App 运行时，改为随项目保存审阅快照、由本地构建器生成自包含 HTML。视觉采用智己报告版（IMM Research）的陶土橙与暖灰主题。

- 妙搭应用：`app_17ks867rmm0`（CPCA Weekly · 中国乘用车零售周报，HTML）
- 部署清单：`deploy.json`
- 线上页面：[飞书妙搭 · 中国乘用车零售周报](https://xfmkp6q7le.feishu.cn/page/PRuqm03UddMAzXaEZGXcFVRNnIe)

## 页面内容

- **最新摘要**：最新区间的乘用车零售、新能源零售，以及当年累计与同比。
- **乘用车零售日历**：2025 / 2026 年按周度区间着色的零售日历，标注缺区间、尚无报告、无此日期与跨月区间。
- **2026 年各期报告**：按统计截止日降序展示最新区间、当月累计、当年累计；默认显示最新月份及前两个月，可展开全部。
- **数据来源与口径**：乘联会（CPCA）来源、快照生成时间、上游数据集校验值与指标定义。

页面只读取 `data/reviewed_snapshot.json` 中的已审阅行，不重算原始发布值；渗透率为页面按零售量计算的辅助指标，并在页面中标注“计算”。

## 数据

`data/reviewed_snapshot.json` 由 mashang-data 的 CPCA briefing 导出整理：

```sh
.venv/bin/python -m apps.CPCA_weekly.scripts.prepare_snapshot
```

默认读取仓库同级的 `mashang-data/exports/cpca/briefing.v1.json`，也可指定：

```sh
.venv/bin/python -m apps.CPCA_weekly.scripts.prepare_snapshot \
  --briefing ../mashang-data/exports/cpca/briefing.v1.json \
  --output apps/CPCA_weekly/data/reviewed_snapshot.json
```

当前快照：数据截至 **2026-12-06**，覆盖 2024-01-07 起 **142 期** 周度报告。

## 构建

从仓库根目录运行：

```sh
.venv/bin/python -m apps.CPCA_weekly.build
```

产物为自包含 HTML 和 `static-site-manifest.json`，位于 `apps/CPCA_weekly/static-dist/`。发布前校验并发布：

```sh
.venv/bin/python -m capabilities.static_web_publishing.cli check --app apps/CPCA_weekly
.venv/bin/python -m capabilities.static_web_publishing.cli deploy --app apps/CPCA_weekly
```

等价的 Makefile 入口：`make app-check APP=CPCA_weekly` / `make app-deploy APP=CPCA_weekly`。

`static-dist/` 可重建，不提交到 Git。

## 与旧版的关系

- 旧版 `workspace/outputs/reports/china-automotive-market-monitor/` 是 ChatGPT Data App 工程，迁移后已从工作区移除；历史版本可在 Git 中追溯。
- 旧版 `.openai/hosting.json` 与 Data App 运行时不再保留；本页不包含 `DataAppTopbar`、React 运行时或 ChatGPT 托管配置。
- 本地迁移不会自动下线 ChatGPT 侧已发布的应用实例；如需彻底取消托管，应用所有者仍需在 ChatGPT 界面手动取消发布。
