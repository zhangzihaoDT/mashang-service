# 用户画像看板

这是 LS8 M0（增程）、LS8 T1（LS8 NEO 纯电）和 LS6 M3 的上市以来用户车锁单画像看板。

页面采用“智己报告”版企业发布视觉主题：陶土橙与暖灰配色，品牌区为“IM”字标 + “IMM Research”。默认 Raccoon 报告主题不受影响。

- 妙搭应用：`app_17kjxfr52hh`
- 部署清单：`deploy.json`
- 已发布页面：[飞书妙搭用户画像看板](https://xfmkp6q7le.feishu.cn/page/F1AgmOQHFdUiJ3asAjMcEzDKnuh?from=from_copylink)
- 本地页面：`static-dist/index.html`
- 构建源：`build_dashboard.py`

从仓库根目录重新构建：

```sh
.venv/bin/python -m apps.user_profile_dashboard.build_dashboard
```

构建读取共享的 `data/production/order_data.parquet` 和 `knowledge/rules/business_definition.json`，输出自包含 HTML 与 `static-site-manifest.json`。发布前可校验，发布时轮询 release 完成：

```sh
.venv/bin/python -m connectors.static_web_publishing.cli check \
  --app apps/user_profile_dashboard
.venv/bin/python -m connectors.static_web_publishing.cli deploy \
  --app apps/user_profile_dashboard --dry-run
```

页面数据是聚合画像，不含订单号或直接个人标识。`static-dist/` 是可重建的本地发布包，不提交到 Git。
