# 新车型预售对标

独立静态报告页，使用随项目保存的已审阅数据快照及预售对标呈现逻辑，不依赖 Data App / OpenAI 组件。页面采用智己报告版（IMM Research）陶土橙与暖灰视觉主题。

## 页面内容

- 主车型与历史对标车型切换（统一工具栏）
- 累计小订、累计留存摘要及同日对标差额
- 按开放日对齐的累计留存折线及每日净增柱形图（末端标注、上市时点与上市后区间）
- 品牌下发线索和较 7 天前变化趋势（紧凑布局）
- 产品版本结构、版本标注覆盖及大区偏好指数（LQ）双列排行
- 查询级数据来源、指标定义与快照生成时间

原始锁单、测试单处理、订单去重、代际归类及 LQ 算法不在本应用中重算。页面使用 `data/reviewed_snapshot.json` 内既有已审阅结果；快照来源与口径随数据一并保留。

## 构建

从仓库根目录运行：

```sh
.venv/bin/python -m apps.presale_replay.build
```

可指定数据快照或发布目录：

```sh
.venv/bin/python -m apps.presale_replay.build \
  --snapshot apps/presale_replay/data/reviewed_snapshot.json \
  --output-dir apps/presale_replay/static-dist
```

产物为自包含 HTML 和 `static-site-manifest.json`。发布前校验：

```sh
.venv/bin/python -m capabilities.static_web_publishing.cli check \
  --path apps/presale_replay/static-dist
```

`static-dist/` 可重建，不入库。当前快照生成时间：`2026-12-09T08:57:05+08:00`。
