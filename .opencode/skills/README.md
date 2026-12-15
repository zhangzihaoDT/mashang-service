# Project Skills

本目录只描述和承载项目可发现的 Skill 能力本身。

```text
.opencode/skills/
├── README.md
├── branded_html_report/         # 品牌化业务报告
├── automotive-sales-query/      # 本地 TP&MIX-ways 乘用车上险查询
│   ├── SKILL.md
│   └── scripts/                  # 兼容外部已发布路径
├── monthly-market-report/        # 月度市场报告
├── vehicle-launch-deep-dive/     # 新车上市深度研究（等生命周期跨代际对比）
│   ├── SKILL.md
│   ├── references/               # method / metrics / pitfalls / evidence
│   └── templates/                # 报告骨架 / 口径说明骨架
├── cpca-weekly-data-capture/      # 乘联会周度数据采集
├── cpca-market-retail-poster/     # CPCA 正式零售简报海报
├── runtime-eval-diagnosis/        # 历史 Runtime 报告诊断
├── official_document_render/
├── doubao-search/
├── mashang-diagram/              # 项目自有：diagram 路由 Skill（实体目录）
│   ├── SKILL.md
│   └── references/
│       └── type-milestone-dumbbell.md
└── diagram-design -> ../../../diagram-design/skills/diagram-design   # upstream，只读消费
```

边界：

- Skill 的行为规范、references 和 scripts 放在对应 Skill 目录中。
- 外部 upstream 如何接入 `mashang-service`，放在 `.opencode/integrations/`。
- 显式调用入口放在 `.opencode/commands/`。
- 不在本目录复制 diagram-design upstream 源码。
- 项目自有派生 Skill（`mashang-diagram`）是**路由层**：自有图表类型指向 `capabilities/diagram`，通用类型委派 upstream，自身不内联上游 type references、不改 upstream。

当前 diagram 接入说明：

`.opencode/integrations/diagram-design.md`

项目从仓库根目录发现全部 Skills。

新技能维护在根目录 `skills/`。此处通过链接发现订单分析与上险查询，其他实体目录为迁移中的既有技能。上险引擎在 `operators/market/`，数据契约在 `data/contracts/`。DSH 继续使用已授权的发现入口与 Job，宿主链接不授予执行权限。
