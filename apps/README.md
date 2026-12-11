# Apps

本目录收纳在 `mashang-service` 中维护的独立 Web App 和静态发布项目。新项目在发布前应有自己的 `apps/<project>/` 目录，并在本表登记。项目目录应说明用途、构建入口、本地发布包位置和线上地址；可重建且含业务数据的 `static-dist/` 不提交到 Git。

| 项目 | 用途 | 本地发布包 | 线上状态 |
|---|---|---|---|
| [MIIT_Monitor](MIIT_Monitor/README.md) | MIIT Monitor · 工信部拟上市车型 × TIPMIX 联合观察 | `apps/MIIT_Monitor/static-dist/` | [飞书妙搭 · 乘用车市场观察（待更新名称与页面）](https://xfmkp6q7le.feishu.cn/page/FpZLmuefhdGRjCa7L2ic0ODYnh2) |
| [user_profile_dashboard](user_profile_dashboard/README.md) | LS8 M0、LS8 T1、LS6 M3 用户画像看板 | `apps/user_profile_dashboard/static-dist/` | [已发布到飞书妙搭](https://xfmkp6q7le.feishu.cn/page/F1AgmOQHFdUiJ3asAjMcEzDKnuh?from=from_copylink) |
| [vehicle_analytics](vehicle_analytics/README.md) | Vehicle Analytics · 车型分析专题（CDGMix 锁单口径，2025-01 起月度范围 + 零售/全量口径：指标卡 + 代际堆叠对比 + 分车型结构） | `apps/vehicle_analytics/static-dist/` | 本地可构建，未发布 |
| [presale_replay](presale_replay/README.md) | 新车型预售对标（IMM Research 智己报告版；独立静态页） | `apps/presale_replay/static-dist/` | 本地构建，未发布 |
| [CPCA_weekly](CPCA_weekly/README.md) | CPCA Weekly · 中国乘用车零售周报（乘联会周度零售日历 + 各期报告；智己报告版；从 ChatGPT Data App 迁出） | `apps/CPCA_weekly/static-dist/` | [飞书妙搭 · 中国乘用车零售周报](https://xfmkp6q7le.feishu.cn/page/PRuqm03UddMAzXaEZGXcFVRNnIe) |

## 静态 HTML 部署

已拿到妙搭 `app_id` 的候选在应用目录放 `deploy.json`：

```json
{
  "version": 1,
  "app_id": "app_xxxxxxxxxxxx",
  "dist": "static-dist"
}
```

`dist` 相对应用目录，默认 `static-dist`。构建完成后从仓库根目录执行：

```sh
# 本地校验
.venv/bin/python -m capabilities.static_web_publishing.cli check --app apps/MIIT_Monitor

# 远端发布（轮询到 release 完成）
.venv/bin/python -m capabilities.static_web_publishing.cli deploy --app apps/MIIT_Monitor

# 预览发布请求
.venv/bin/python -m capabilities.static_web_publishing.cli deploy --app apps/MIIT_Monitor --dry-run

# 等价的 Makefile 入口
make app-check APP=MIIT_Monitor
make app-deploy APP=MIIT_Monitor DRY=1
```

没有 `deploy.json` 的候选可以先用 `--app-id` / `--path` 显式发布。该能力只部署已构建的静态 HTML，不构建源码、不创建应用、不部署全栈/数据库应用。
