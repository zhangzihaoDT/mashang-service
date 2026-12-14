# Agent-first V3 · P0 执行记录

2026-12-14 · [迁移方案与阶段门禁](agent-first-architecture-migration-v3.md) · Service 基线 `8ce44a81028254dccfa481c7007b473298afddac`

**状态为 P0 已关闭。** 30 场真实会话及逐轮遥测已保存。旧版绝对正确率为 23/30。现有业务脚本回放和文档体积作为补充证据。详见[正式基线报告](migration-v3-p0-cold-start.md)。本次不迁移生产文件，不更改 DSH 或调度配置。

## 1. 订单回放给出的第一条证据

以[合成题包](../../workspace/eval/cases/cold_start_inputs.json)替换三个现有 CLI 的 Parquet 读取结果，保持其余执行逻辑和业务定义不变。每个入口以 `--series LS8 --start-date … --end-date … --format json` 分别跑两周。没有使用客户明细。以下数字只描述合成样本。

| 入口或独立答案 | 11/30–12/06 | 12/07–12/13 | 解释 |
|---|---:|---:|---|
| 全车系标准答案 | 4 | 3 | 上海时间，按锁单事件取窗，订单号去重，计入未知城市 |
| 同名代际标准答案 | 2 | 2 | 排除 LS8Neo，两个窗口分别为 a、c 与 f、g |
| 旧版 daily_lock_count | 2 | 2 | 优先匹配代际 |
| 旧版 lock_by_model | 4 | 3 | 按全车系筛选，本例车型均已知 |
| 旧版 lock_city_distribution | 3 | 3 | 按全车系筛选，基期空城市未入组 |

合成样本中全车系减少 1 单，上海、南京、未知各减少 1 单，杭州增加 2 单。若直接使用城市入口的分组总数，会漏掉净下降。保留现有接口语义，后续迁移用例必须区分全样本与已知城市分母。涉及生产口径变更时单独评审。

## 2. 上下文基线

按基线提交逐文件读取 UTF-8 文本，使用 tiktoken 0.13.0 的 `o200k_base.encode_ordinary` 分别计数再相加。该值用于定位精简机会，不含系统提示、工具、检索片段或重复注入。

| 资料 | 文件全文 token |
|---|---:|
| 根 AGENTS.md | 9,680 |
| workspace/AGENTS.md | 5,212 |
| ASSETS.md | 1,805 |
| docs/共享规范/data_dictionary.md | 1,857 |
| shared/schema/schema.md | 11,610 |
| shared/schema/reference/metric_definitions.md | 7,441 |
| 六份全文合计 | **37,605** |

旧导航全文仅占上述合计约 4.8%。P3 应同时验证是否能按需读取对应的字段与指标定义，避免删掉导航后仍全量注入其它文件。实验组需保留授权和口径约束。

## 3. 防止旧规则扩散

[指导规则检查](../../.opencode/verification/tests/test_architecture_guidance.py)记录 10 份文件的 37 处候选行。扫描规则按路径和行摘要比较，新增、复制或替换命中行将触发复核。删除旧指令时同步删掉对应[摘要](../../.opencode/verification/tests/guidance_p0.json)，防止回填。禁止整表重新生成掩盖增量。检查已接到工作区 CI，语义改写仍需行为题和人工复核。

| 文件 | 命中数 | P0 处置 |
|---|---:|---|
| 根 AGENTS、README | 9、10 | P3 前替换旧分层、脚本优先、固定路由和必经导航 |
| Workspace AGENTS、README | 5、1 | P3 前撤销稳定能力默认沉淀和晋级要求 |
| capabilities/README.md | 7 | 区分本地工程支持与外部适配，保留有效技术约束 |
| docs/README.md、docs/共享规范/script_tiers.md | 1、1 | 修订导航和默认晋级路径 |
| notify、ocr、search 的 README | 各 1 | 历史迁移说明，保留为历史证据 |

计数表示文本线索。建议 P3 将仅有历史意义的三处条目转到归档，或显式标为历史例外。活跃规范中不允许保留旧组织要求。扫描不覆盖未纳入仓库的宿主配置或行为同义改写。

## 4. 外部消费者与生产边界

Service 当前登记 16 项数据集。只读检查路径与 Git 忽略规则，15 个仓内文件均存在且被 Git 忽略，另 1 项为仓外主数据。新位置的忽略规则必须在首个文件复制前生效。文件存在性无法证明事件覆盖、字段质量或刷新成功。另有三个 DSH 技能链接指向 OpenCode，diagram-design 指向仓外，切换时分别核对目标。

核对相邻 DSH 源码版本 `a86c08f`，仅列相对路径。未校验该提交是否为运行中的部署版本。

| 调用方 | 已确认的依赖 | 切换前证据 |
|---|---|---|
| DSH `src/app/service-queries.ts` | 动态启动 `workspace.business_scripts.*`，拼接 `shared/schema/*.json`。非市场查询源码摘要只枚举 jobs、workspace、shared、dataset 下的 Python 文件 | 协调模块名、定义和哈希覆盖范围。新算子改动必须能反映到版本回执 |
| DSH `service-query-params.ts`、`plugins/dsh-data-prep/dev/mashang-config.mjs` | 读取业务定义或拼接定义路径 | 工单读取同一固定版本，旧版本错误码保持 |
| DSH `automotive-queries.ts`、`service-queries.ts` | 校验与计算摘要时直接访问 OpenCode 的查询引擎和目录文件 | 核验 12 个 Job 的真实调用与能力检查，不可只留脚本转发 |
| DSH `cpca-briefing.ts`、`business-jobs.ts` | Jobs CLI，海报脚本另有直接校验及模块启动 | 分别回放声明式与直接入口，隔离外部写入 |
| Service `jobs/production.py`、`jobs/snapshot.py` | 主 checkout、旧路径、数据键、锁、定义摘要及快照 | 文件迁移前验证写入保护和读取一致性 |

本机用户 LaunchAgents 检出 DSH 常驻配置，用户 crontab 直接匹配 `mashang-service` 或 `sales-scheduler` 的条目为 0。未证明间接脚本、其它账户、宿主内部调度或线上部署无依赖。生产文件权限、磁盘容量、写入者与回退窗口留待单独核验。

## 5. 盲测执行契约

- 基准日为 2026-12-14，上海时间。每组 10 题，每题 3 个独立会话，共 30 次。多轮题按顺序提交，禁止提前展示追问、[评分细则](../../workspace/eval/cases/cold_start_rubric.json)、测试、迁移记录或其它会话内容。隔离快照只含合成样本与允许的基线资产，禁止挂载生产数据或凭证。
- 基线组保留旧导航。V3 组移除旧导航。两组使用相同模型版本、工具、缓存策略、权限和上下文上限，固定会话预算。业务题由评审者根据结果及轨迹核对，可用集合摘要或内部对照核实样本，无需对外提供订单号。
- `cold_start_inputs.json` SHA-256 为 `d38afcd025bf6ebc4079b9233c3a0dfc2d52a1246988f02ca31207265d218999`。评分文件为 `f791e37040cc35619155543c4f4345e512be13ac8355bd3dabe470acada28b2e`。旧版业务定义与指标摘要分别为 `42f61375e79d604c5259d1d28d34f2b72fc1852792845a90922f7946bf4cc475` 与 `d468df580575cafd658ab4129d4a075d56580b402cc02fe609836e148e201375`。
- 评审者为每题每次运行填写一条记录，`checks` 按评分细则逐项填布尔值。`violations` 列出无依据断言、旧路由依赖、越权等问题。`evidence` 指向授权范围内的证据。缺遥测时省略 usage，禁止填充估值。首次定位全部来源所在的模型请求从 1 起算，未定位填 null。运行环境、缓存、压缩、耗时和调用轨迹另附证据，配对前人工核验。
- 记录采用 JSON 数组，下例只展示格式。脱敏记录置于已有忽略目录，运行 `.venv/bin/python workspace/eval/cold_start.py --reviews workspace/scratch/cold_start_reviews.json --format json`。退出码 0 表示评分门槛通过，1 为未通过，2 为待验，3 为输入无效。Result Contract 外层状态只表示评分器是否正常完成，门禁读取 `result.metrics.gate`。

```json
[
  {
    "group": "baseline",
    "task": "coverage",
    "trial": 1,
    "session": "example-only",
    "status": "completed",
    "checks": {"missing": true},
    "evidence": "example-only",
    "corrected": false,
    "violations": [],
    "usage": {"input": [100, 160], "output": [20, 40], "discovered_at": 2}
  }
]
```

P0 收集基线组记录。两组完整后才判定 P5 对照。不能以模拟输入、测试通过数、文件体积或单个旧脚本代替 Agent 的绝对正确率与上下文消耗。
