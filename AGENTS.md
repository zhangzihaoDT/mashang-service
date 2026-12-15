# AGENTS.md — mashang Service Guide

## V3 订单只读资产

订单研究先按事实、定义、判断经验和计算定位资料。当前落点见 [数据路径契约](data/contracts/data_path.md)、[指标口径](knowledge/metrics/metric_definitions.md)、[订单技能](skills/order-analysis/SKILL.md)、[业务算子](operators/)、[飞书鉴权连接器](connectors/feishu/auth.py)及[订单插件](plugins/automotive-order-analysis/README.md)。稳定每日锁单命令位于 `apps/cli/orders/daily_lock_count.py`。已发布的旧命令继续转发。生产数据仍按现有 `dataset/` 路径读取，业务定义 JSON 和受管快照契约保持有效。工作区用于研究与孵化，交付研究可只保留结果。按有效授权操作。

`apps/cli/` 只负责参数解析、调用资产和结果呈现。可独立复用的计算进入 `operators/`，口径进入 `knowledge/`，事实与读取契约进入 `data/`，判断经验进入 `skills/`。外部访问、能力交付和受控执行分别由 `connectors/`、`plugins/` 和 `jobs/` 承担。一次性研究和候选资产留在 `workspace/`。每次迁移按职责拆解，禁止批量搬运旧业务脚本。回归验证覆盖受影响的调用契约、口径和兼容退出条件。

现有桥接按[首批兼容入口退出条件](docs/architecture/agent-first-architecture-migration-v3.md#首批兼容入口退出条件)管理。新增调用直接引用权威入口。

> **MIIT 已于 2026-10-15 迁出至独立仓库 [`mashang-miit`](../mashang-miit)**，与 mashang-service 平级。公告采集、解析、归档、车型结构化数据及其管线报告均由该仓库维护。Service 负责利用汽车行业数据开展业务分析与产品战略研究；后续通过约定的数据产物或接口消费 MIIT 数据，对接尚未实现。Service 中残留的历史分析产物不作为 MIIT 的维护入口。

## 启动位置与宿主层

**OpenCode 应从仓库根目录启动。** 根目录是所有 Agent 命令、Makefile、MCP 配置的统一执行入口。

mashang-service 根目录是 **Agent Harness / service 宿主层**，承载以下能力：

- `Makefile` / `pyproject.toml` — 构建与调度
- `.opencode/`、`opencode.jsonc`、MCP 配置 — OpenCode / MCP 能力
- `.env` / `.venv/` — 本地环境
- `dataset/` — 共享数据入口
- `shared/` — 共享定义、读取支撑与兼容入口
- 根 [README.md](README.md) — 项目定位与使用说明
- 根 `AGENTS.md` — Agent 工作规范与约束
- 根 [ASSETS.md](ASSETS.md) — 生产资料导航与使用契约
- `docs/` — 统一业务手册与项目文档
- `.opencode/skills/` — 统一项目 Skills

Agent 工作边界：**启动在根目录，工作在 `workspace/`**。

**目录创建与清理**：不要为占位、预想用途或尚未生成的产物创建空目录；写文件前先确认目标目录已存在，或在确认确有需要后创建最小必要目录。临时输出优先使用现有 `workspace/scratch/` / `workspace/outputs/` 子目录。任务结束时删除本次创建且已空的临时目录；盘点清理时保留 `.venv/`、缓存、原始数据管线及其约定目录等运行所需结构，不递归清理它们。

## 当前架构与任务授权边界

- **mashang-Hub 已于 2026-12-02 退役**；Hub Worker 已停止，相关 LaunchAgent 已禁用并归档。Hub → Worker → OpenCode 不再是有效运行链路。`mashang_runtime/` 与 `mashang_runtime_v2/` 也继续保持退役状态。
- 当前外部业务任务入口为 **DSH-superagent + 自建飞书应用**。DSH-superagent 负责其任务触发、身份/权限、审批与工单等宿主职责；调用 Service 时只使用现有、明确授权的 Jobs/脚本及契约。Service 文档不覆盖、不替代或放宽 DSH-superagent 自身的授权与安全规则。
- **DSH-superagent 发起的外部业务任务**是业务执行，不是软件开发。按该任务的授权范围调用现有能力，遵守数据新鲜度、字段与口径检查、刷新校验、Result Contract 错误处理及推送前 dry-run；不得借业务任务修改程序、Agent 规则、开发配置、依赖或测试，也不得绕过 DSH 的授权路径扩大副作用。能力不足或发现程序缺陷时，说明阻塞并交由用户另行授权开发，不宣称未完成任务成功。
- **用户直接授权的 OpenCode 开发、维护或研究任务**可在明确范围内修改代码/文档并按改动范围验证。生产数据写入、飞书推送等业务副作用仍须另有明确授权并遵守既有契约。
- OpenCode 保留为独立的开发、维护及研究执行入口，不再被描述为 Hub Worker 的下游运行时。若任务来源或授权边界不清，先向用户确认。

本指南中的代码开发与验证规则适用于用户直接授权的独立开发任务；外部 DSH 业务任务遵循上述业务执行边界。

## 项目定位

mashang-service 是一个**汽车业务数据分析项目**，包含以下分支 / 模块：

| 分支 | 目录 | 定位 |
|------|------|------|
| **Jobs** | `jobs/` | 确定性执行契约层：声明式 job + 参数白名单 + 固定执行入口 + 状态/摘要/artifact 契约（供 DSH-superagent 等明确授权的调用方使用） |
| **Workspace** | `workspace/` | **Daily Business Analytics Workspace** —— 日常业务分析工具箱（research → business → eval） |
| **Shared** | `shared/` | 共享 JSON 定义和兼容入口 |
| **Base Capabilities** | `capabilities/` | 领域无关基础能力层（OCR/Search/Notify/Static Web Publishing 等），与日常业务分析能力平级，供 workspace / jobs / 独立研究仓库复用 |

> `mashang_runtime/`（legacy frozen Runtime）、`mashang_runtime_v2/`（NL 问数 Runtime）及 mashang-Hub 均已退役。
> 当前外部业务任务由 **DSH-superagent + 自建飞书应用**承接；OpenCode 独立用于开发、维护及研究。
> Service 维护「业务能力 + 确定性 Job Contract」，即 `workspace/` + `jobs/`，不承担已退役 Hub 的控制面职责。
> `workspace/business_scripts/` 在部分脚本分层文档中的 `runtime` 是历史 tier 名称，不代表旧 Runtime 软件包或任务路由运行时仍在运行。
> 独立研究仓库（`mashang-auto-launch` / `mashang-product-expert` / `mashang-nev-apeal` / `mashang-miit`）与 service 平级维护。

**共享底座**：
- `dataset/` — 原始数据
- `.env` — 环境变量
- `.venv/` — Python 虚拟环境
- `requirements.txt` — 依赖
- `shared/` — 共享定义、读取支撑与兼容入口

**核心数据集**：
- `dataset/order_data.parquet` — 订单主表（含锁单、交付、开票、退订等时间戳）
- `dataset/assign_data.csv` — 下发线索表（含渠道拆解、7/30日转化）
- `dataset/config_attribute.parquet` — 选配属性表（配置渗透率分析）

**共享数据集文件访问规则**：共享数据集统一位于仓库根目录的 `dataset/`。OpenCode 使用 `read` 等文件工具访问共享数据集时，必须依据仓库现有目录结构传入以仓库根目录为基准的正确路径；例如 `dataset/assign_data.csv`，若工具要求绝对路径则使用 `<REPO_ROOT>/dataset/assign_data.csv`。禁止只传裸文件名（如 `assign_data.csv`），也禁止将共享数据路径构造为 `workspace/dataset/assign_data.csv`。路径必须先依据已有目录结构确认，不允许猜测。

## MIIT 独立仓库边界

- MIIT 的实现、配置、依赖和数据管线统一在平级 `mashang-miit/` 维护，不在 Service 中恢复 MIIT 实现或复制代码。
- 需要修改或运行 MIIT 时，进入独立仓库并遵守其 AGENTS.md；不得假设复用 Service 的虚拟环境或凭证。
- Service 仅按后续约定消费 MIIT 数据产物或接口；当前尚无已实现的 MIIT job/API 对接。
- 独立研究仓库（`mashang-auto-launch` / `mashang-product-expert` / `mashang-nev-apeal` / `mashang-miit`）不在 Service 内，也不计入 Service 能力清单。

## 工作原则

1. **新分析能力**：优先进入 `workspace/`
2. **运行时分层**：`mashang_runtime/`、`mashang_runtime_v2/` 与 mashang-Hub 均已退役；Hub Worker 已停止，Hub → Worker → OpenCode 链路失效。当前外部业务任务入口为 DSH-superagent + 自建飞书应用；OpenCode 是独立的开发、维护及研究入口。Service 保留业务能力 + 确定性 `jobs/` contract，算子源位于 `operators/`，受管 JSON 定义仍位于 `shared/schema/`。
3. **不要移动 `dataset/` `.env` `.venv/`**
4. **不要在 `jobs/` 中做临时分析**（jobs 只承接确定性执行契约）
5. **不要在 workspace 中引入破坏 `jobs/` 契约的改动**
6. **`workspace` 是日常唯一主工作区**
7. **OpenCode 应优先读取 `workspace/AGENTS.md`**
8. **根 `docs/` 统一维护文档；不要在根目录新增 `scripts/eval/tests/utils` 类目录**
9. **新分析能力优先沉淀到 `workspace/business_scripts/ + workspace/research_scripts/ + docs/ + workspace/eval/`**
10. **验证范围必须与改动范围匹配**：改动后先 `make verify-scope` 解析本次改动的最小验证范围，再 `make verify` 执行。**scope 外失败不算本次回归**；扩大范围必须显式（`make verify-all` / `--include`），不得把「充分验证」等价成「跑全量 pytest / `make ci`」。契约见 `.opencode/verification/README.md`。
    同一份代码的相同检查只执行一次，不要在 `make verify` 前单独重复运行它包含的 pytest。存在其他任务的未提交改动时，两步都用 `VERIFY_CHANGED="本次修改的文件路径列表"` 限定范围。
11. **资产沉淀**：按事实、定义、经验、专有计算、外部连接及交付需求分别评估复用价值。受控对外执行由 `jobs/` 承担，沿用既有授权。
12. **`shared/` 边界**：保留共享 JSON 定义、数据读取支撑与旧算子路径兼容。如修改需说明影响范围，并同步相关测试。
13. **MCP 边界**：MCP 能力由根目录统一提供（`.opencode/` / `opencode.jsonc`），workspace 只消费能力。飞书文件暂存于 `.local/downloads/feishu/`，通用浏览器采集文件暂存于 `.local/downloads/browser/`。不得将本地 profile、cookies、API key 或下载的原始数据提交进仓库。
14. **`capabilities/` 边界**：Base Capabilities 是领域无关基础能力层。新基础能力先以 `capabilities/ocr/` 为样板归位并自描述（接口 + provider + mock + tests + 消费方记录）；不要在 capabilities/ 中写入业务规则或领域解析逻辑。OCR 已从历史根 `ocr/` 迁移至此（namespace `capabilities.ocr`）。
15. **能力引用口径**：领域无关原语（OCR/检索/抓取/渲染/通知等）若未来复用于多个上层，优先沉淀到 `capabilities/`，而非内嵌在各独立研究仓库 / 模块中复制实现。

其余原则详见 `workspace/AGENTS.md`。

## 业务分析工作原则

订单只读任务从本页 V3 入口发现资产。尚未迁移的领域可参考 [ASSETS.md](ASSETS.md)。核对原始定义与授权范围。

1. **优先阅读 docs**：根 `docs/` 目录下的文档是首要参考资料，包含业务术语、指标口径、车型映射、时间规则、分析范式、追问规则。
2. **优先复用脚本**：`workspace/business_scripts/`（runtime）、`research_scripts/`（research）、`utility_scripts/`（utility）已有脚本，新需求优先基于现有脚本扩展。根 `scripts/` 仍承载上险数据构建和正式文档渲染等既有入口。新增日常分析脚本放在 workspace 对应目录。
3. **不要随意修改原始数据**：`dataset/` 下的 CSV/Parquet 是原始数据，分析应使用副本或只读方式。

**上市时间必须从业务定义读取**：涉及"上市以来"的时间范围，必须使用 `shared/schema/business_definition.json` 中 `time_periods.{series}.end` 字段，不得从数据中取 `lock_time` 最小值推断。脚本优先使用 `--since-launch` 参数，临时分析使用 `workspace/utils/business.py` 的 `get_launch_date()`。
4. **不要编造数据**：在数据无法支撑结论时，明确说明"无数据/数据不足"。
5. **所有分析结果必须说明来源**：包括数据源、过滤条件、时间窗口、指标口径。
6. **临时代码放 `scratch/` 或 `outputs/`**，稳定脚本再沉淀到 `workspace/{business_scripts,research_scripts,utility_scripts}/`。
7. **高频能力先在 workspace 内沉淀**：高频分析路径先沉淀到 `workspace/business_scripts/`；需外部调用时再通过 `jobs/` 声明确定性契约并按 DSH-superagent 授权接入；业务代码不复制进 `jobs/`。
8. **回答数据问题前，先看 `docs/共享规范/data_dictionary.md`、`shared/schema/schema.md` 和 `knowledge/metrics/metric_definitions.md`**，确认字段名和口径。
9. **对标准分析问题，优先调用 `workspace/{business_scripts,research_scripts,utility_scripts}/` 下已有脚本**，不要重复造轮子。
10. **如果脚本缺少参数，先小范围补充 CLI 参数，不要重写脚本**。
11. **如果临时分析重复出现 2 次以上，再沉淀为 workspace 稳定脚本**。
12. **所有脚本在 `--format json` 时输出标准 Result Contract**，包含 scope/result/followup_context。
13. **分析结果可通过 `workspace/eval/run_numeric_eval.py` 做结构校验和非负校验**。

## Phase 2: Script Interface & Data Contract

### 标准 CLI 参数

所有核心脚本至少支持 `--help`，并尽量支持以下通用参数：

| 参数 | 说明 | 示例 |
|------|------|------|
| `--date` | 单日查询 | `--date 2026-06-01` |
| `--start-date` | 开始日期 | `--start-date 2026-06-01` |
| `--end-date` | 结束日期 | `--end-date 2026-06-10` |
| `--series` | 车系过滤 | `--series LS8` |
| `--model` | 车型过滤 | `--model "66 Ultra"` |
| `--city` | 城市过滤 | `--city 上海` |
| `--output` | 输出目录 | `--output outputs/tables/` |
| `--format` | 输出格式 | `--format csv` / `--format json` |
| `--limit` | TopN | `--limit 5` |

### 统一输出格式

```
[Summary]
  一句话结论

[Scope]
  数据源:
  时间窗口:
  过滤条件:
  指标口径:

[Result]
  核心表格或关键数字

[Output]
  输出文件路径 (如果有)
```

### 数据字典

```bash
python workspace/utility_scripts/data_dictionary.py              # 终端输出
python workspace/utility_scripts/data_dictionary.py --format csv # CSV 输出
python workspace/utility_scripts/data_dictionary.py --format json # JSON 输出
```

### Smoke Test

```bash
pytest workspace/tests/scripts -q             # 运行所有脚本 smoke test
python workspace/tests/scripts/test_script_help.py  # 验证 --help
```

### Follow-up Eval Cases

多轮追问测试用例在 `workspace/eval/cases/followup_cases.json`，覆盖:
- 锁单分车型 → 追问城市分布 (时间继承 + 代指消解)
- LS6 增程/纯电 → 追问改时间窗口 (时间替换)
- LS8 分车型 → 追问加过滤条件 (条件追加)
- 分城市 → 追问改分车型 (维度切换)
- 预测锁单 → 追问释放曲线 (分析类型切换)

## Phase 3: Follow-up Runner & Workflow Validation

### Follow-up Eval Runner

```bash
python workspace/eval/run_followup_eval.py                     # dry-run 模式 (默认)
python workspace/eval/run_followup_eval.py --format json       # JSON 输出
python workspace/eval/run_followup_eval.py --execute           # 真实执行
python workspace/eval/run_followup_eval.py --as-of-date 2026-06-11  # 指定基准日期
```

Runner 功能:
1. 读取 `workspace/eval/cases/followup_cases.json`
2. 逐轮解析 expected_context → 推荐脚本 + CLI 参数
3. 多轮上下文继承 (时间/指标/车型/筛选条件)
4. Symbolic time_window 解析为真实日期
5. dry-run (默认) 或 execute 模式

### Context → Script 映射规则

| expected_context | 脚本 |
|-----------------|------|
| lock_count + group_by=model/series | `workspace/business_scripts/lock_by_model.py` |
| lock_count + group_by=city | `workspace/business_scripts/lock_city_distribution.py` |
| lock_count (无分组) | `workspace/business_scripts/daily_lock_count.py` |
| lock_forecast/cohort_forecast | `workspace/research_scripts/cohort_forecast.py` |
| release_curve | `workspace/research_scripts/release_curve_analysis.py` |
| voc_theme/jtbd_theme | `workspace/utility_scripts/voc_theme_analysis.py` |

详见 `docs/共享规范/followup_rules.md`。

### Eval Tests

```bash
pytest workspace/tests/eval -q               # 运行 eval 测试
pytest workspace/tests -q                    # 运行所有 workspace 测试
```

## Phase 4: Natural Language Context Parser

### Context Parser

`workspace/eval/context_parser.py` 将用户自然语言解析为结构化 context，支持两种模式：

```bash
# 单轮解析 CLI
python workspace/eval/parse_context_cli.py "昨天锁单数分车型"
python workspace/eval/parse_context_cli.py "那最近 7 天呢？" --previous-context '{"metric":"lock_count_share","time_window":"last_15_days","series":"LS6","group_by":"energy_type"}'

# Runner 的 parse-text 模式
python workspace/eval/run_followup_eval.py --parse-text
python workspace/eval/run_followup_eval.py --parse-text --format json --output outputs/tables/parse_result.json
```

### Parser 支持的字段

| 字段 | 说明 | 示例解析 |
|------|------|----------|
| metric | 指标类型 | "锁单数"→lock_count, "占比"→lock_count_share |
| time_window | 时间窗口 | "昨天"→yesterday, "近15日"→last_15_days |
| series | 车系 | "LS6", "LS8" |
| model | 车型 | 含具体型号的文本 |
| city | 城市 | "上海" |
| group_by | 分组维度 | "分车型"→model, "城市分布"→city |
| filters | 过滤器 | "只看大电池组"→large_battery |
| analysis_type | 分析类型 | "趋势"→trend, "回测"→backtest |

### Context Match Rate

Parse-text 模式下比较 parsed context 与 expected_context，评估解析质量。

```bash
python workspace/eval/run_followup_eval.py --parse-text --as-of-date 2026-06-11
```

目标: context match rate >= 80%。当前: **92.9%** (13/14 turns)。

详见 `docs/共享规范/followup_rules.md` 和 `workspace/eval/context_parser.py`。

## Phase 5: Execution Result Contract & Numeric Eval

### Result Contract

所有核心脚本支持 `--format json` 时输出统一 Result Contract：

```json
{
  "status": "success | partial_success | error",
  "script": "workspace/business_scripts/lock_by_model.py",
  "scope": { "data_source": "...", "time_window": {...}, "filters": {...}, "metric_definition": "..." },
  "result": { "summary": "...", "metrics": {...}, "dimensions": [...], "tables": [...] },
  "artifacts": { "csv": "...", "json": "..." },
  "followup_context": { "metric": "...", "top_entities": [...], "available_dimensions": [...] },
  "warnings": [],
  "errors": []
}
```

已支持 Contract 的脚本 (6个):
- `workspace/business_scripts/daily_lock_count.py`
- `workspace/business_scripts/lock_by_model.py`
- `workspace/business_scripts/lock_city_distribution.py`
- `workspace/research_scripts/cohort_forecast.py`
- `workspace/business_scripts/assign_conversion_analysis.py`
- `workspace/business_scripts/attribute_penetration_report.py`

详见 `docs/共享规范/result_contract.md`。

### Numeric Eval

```bash
python workspace/eval/run_numeric_eval.py                              # 执行并校验结果
python workspace/eval/run_numeric_eval.py --format json                # JSON 输出
python workspace/eval/run_numeric_eval.py --cases workspace/eval/cases/numeric_cases.json
```

当前: 5/5 cases passing (100%)。

### Result Reference

context_parser 支持解析 "这 75 个" → 自动继承上一轮 top_entities 中的字段值。

```bash
python workspace/eval/parse_context_cli.py "这 75 个锁单城市分布" --previous-context '{"series":"LS8","top_entities":[{"field":"series","value":"LS8","metrics":{"lock_count":75}}]}'
```

详见 `docs/共享规范/followup_rules.md`。

## 追问处理规则

1. **时间继承**：用户追问中省略时间窗口时，优先继承上一轮的 `time.start` / `time.end`。
2. **指标继承**：用户追问中省略指标时，优先继承上一轮的 `metric` / `analysis_intent`。
3. **代指消解**：
   - "这 75 个" → 继承上一轮的过滤结果并作为新的过滤条件
   - "刚才那个车型" → 继承上一轮的 `filters.series` 或 `filters.product_name`
   - "昨天 LS8" → 继承 `series=LS8` + `time=昨天`
4. **上下文不足时**：先输出需要澄清的字段（时间、车型、指标），不要假设业务口径。
5. **口径一致**：同一次 session 内保持口径一致，除非用户主动要求变更。
6. **追问→脚本映射**：根据继承的上下文选择对应脚本并传参（详见 `docs/共享规范/followup_rules.md`）。

## 输出规范

- **简洁结论**：先给结论，再给关键数字
- **表格**：优先用 Markdown 表格呈现结构化结果
- **文件输出**：必要时生成 CSV/HTML/PNG 到 `outputs/` 目录
  - `outputs/tables/` — CSV/JSON 结构化数据
  - `outputs/reports/` — HTML/Markdown 报告
  - `outputs/charts/` — PNG/SVG/HTML 图表
- **口径说明**：每次输出附带数据来源、过滤条件、时间窗口
- **脚本路径**：如果通过 workspace 脚本执行，注明脚本路径（`workspace/{business_scripts,research_scripts,utility_scripts}/...`）

## 目录结构

```
mashang-service/
├── AGENTS.md              ← 本文件 (项目级 Agent 指南)
├── README.md              ← 项目主文档
├── .env                   ← 共享环境变量
├── .venv/                 ← 共享虚拟环境
├── dataset/               ← 共享原始数据
├── requirements.txt       ← 共享依赖
├── docs/                  ← 项目文档与业务手册
├── shared/        ← 共享定义、读取支撑与兼容入口
│
├── jobs/                  ← 确定性执行契约层（供 DSH-superagent 等授权调用方使用）
│   └── README.md          ← jobs 说明
│
├── capabilities/          ← Base Capabilities（领域无关原语：OCR/Search/Notify/Diagram/Feishu/Static Web Publishing）
│
└── workspace/     ← Daily Business Analytics Workspace（日常业务分析工具箱）
    ├── AGENTS.md          ← Workspace Agent 指南
    ├── README.md
    ├── business_scripts/    ← business tier（稳定业务能力；外部调用经授权 jobs/）
    ├── research_scripts/   ← research tier（预测/回测/报告）
    ├── utility_scripts/    ← utility tier（DataOps/SyncOps/生成/检查）
    ├── eval/               ← Eval 测试框架
    ├── tests/              ← Smoke test (pytest)
    ├── utils/              ← 工具模块
    └── outputs/            ← 输出文件
        ├── reports/
        ├── charts/
        └── tables/
```

## Canonical Entry Map（入口与副作用分级）

同一能力存在多个入口时，以下为 canonical 入口；旧名作为兼容别名保留。新文档、新脚本、Agent 路由一律引用 canonical 名。

| 能力 | Canonical 入口 | 旧名 / 兼容别名 | 副作用等级 |
|------|----------------|-----------------|-----------|
| Daily 数据集刷新（订单 + 下发线索） | `make data-refresh-daily` | — | local write |
| 全量数据集刷新 | `make data-refresh` | `dataset-update` | local write |
| 全量更新 + 校验（canonical 入口） | `make allupdate` | `updateall`（兼容别名） | local write |
| 数据集校验 | `make data-validate` | `dataset-validate` | read-only |
| 每日观察预检 | `make observe-dry-run` | `daily-observation-dry-run` | read-only |
| 每日观察同步 | `make observe-sync` | `daily-observation-sync` | Feishu write（多维表 + 机器人） |
| 数据管道（订单+下发线索 → 观察同步） | `make data-pipeline` | `daily-data-pipeline` | local + Feishu write |
| 数据管道预检 | `make data-pipeline-dry-run` | `daily-data-pipeline-dry-run` | read-only |
| 每日运营 | `make daily-ops` | — | local + Feishu write + 卡片 |
| 当前预售/上市监控 | `make sales-monitor` | `monitor` | Feishu card |
| 监控预检 | `make sales-monitor-dry-run` | `monitor-dry-run` | read-only |
| 数据更新+指定代际监控走廊 | `make monitor-sync SERIES=<GEN> [PHASE=launch\|presale] [DRY=1]` | `sales-monitor-sync` | local write（仅订单表）+ Feishu card |
| 指定代际预售小订快照 | `make presale-snapshot SERIES=<GEN>`（= `sales-monitor --force-phase --phase presale`） | — | Feishu card |
| 常驻调度（08:50 daily 刷新订单+下发线索；key day 高频刷新订单） | `make sales-scheduler` | `scheduler` | 常驻 + local + Feishu |
| 预售累计订单对比报告 | `presale_cumulative_order_compare.py` | `l6_m2_presale_report.py`（shim） | local write（可选 Feishu docx） |

副作用等级定义：

- **read-only**：只读本地数据，可安全直接执行。
- **local write**：写本地 `dataset/` 或 `outputs/`。
- **Feishu write**：写飞书多维表 / 云文档。
- **Feishu card**：发送飞书群卡片消息。
- **常驻**：常驻进程，写日志并周期性触发上述副作用。

**推送类操作（Feishu card / Feishu write）执行前必须先 `--dry-run` 预览**，确认口径后再正式发送；stale 数据默认阻断正式推送，只有显式 `ALLOW_STALE=1` / `--allow-stale` 才可强制发送。

### 小订 / 预售 / 上市入口边界（勿混用）

- “小订监控 / 预售小订” 默认指**指定代际预售快照** → `make presale-snapshot SERIES=<GEN>`（底层 `presale_metrics_to_feishu.py` shim → `vehicle_sales_monitor --force-phase --phase presale`）。
- **唯一监控实现** = `business_scripts/vehicle_sales_monitor.py`：`sales-monitor`（按 active phase）与 `presale-snapshot`（`--force-phase` 忽略 phase）共用同一 compute/card，不再有独立预售实现。
- “当前预售/上市监控” 指**当前 active 代际的 phase 监控** → `make sales-monitor`（底层 `vehicle_sales_monitor.py`，带 freshness gate；**不刷新数据**）。
- “数据更新并同步 <代际> 上市/小订/预售监控”（**仅刷新订单表** → 计算 → 推送）→ `make monitor-sync SERIES=<GEN> PHASE=<launch|presale>`（`DRY=1` 预览；底层 `order_data_to_parquet.py` + `vehicle_sales_monitor.py`）。对应关系：上市监控→`PHASE=launch`，小订/预售监控→`PHASE=presale`。
- 指定代际已进入 `launch` 阶段时，`sales-monitor` / `monitor-sync` 会按 launch 口径监控，而 `presale-snapshot` 仍按该代际预售口径生成快照（用于上市日最终预售快照）。
- 发送指定代际快照时，输出必须标注：统计截止时间、预售窗口、当前所处阶段（presale/launch）。
- `make data-pipeline` / `daily-data-pipeline` **只刷新订单 + 下发线索**，且**不含**销售监控；如需“数据更新 + 监控推送”一体执行：用 `make daily-ops`（= daily pipeline + sales-monitor），仅订单表用 `make monitor-sync`。
- 试驾数据 / 锁单归因等其余数据集**不在 Daily pipeline 内**，只在 `make allupdate`（全量更新 + 校验）或各自独立更新入口维护，走“更新 + 整理”路径。
- `monitor-sync` 仅刷新订单表（`order_data`），不等价于 `make allupdate`（全量数据集）；需要全量刷新时用 `make allupdate` 或 `make data-refresh`。
- `make sales-scheduler` 的 08:50 每日管道同样**只刷新订单 + 下发线索**（daily scope）+ 校验 + 观察同步 + 监控；key day 17–23 点仅刷新订单表。试驾 / 锁单归因不在调度器内，走 `make allupdate` 或独立更新入口。

## Fast Reference

| 查询类型 | CLI 方式 |
|----------|----------|
| 执行 service job | `make jobs-run JOB=daily_lock_count JOB_PARAMS="--job-param date=YYYY-MM-DD"` 或 `python -m jobs.cli --job daily_lock_count --job-param date=YYYY-MM-DD` | jobs |
| 锁单总览 | `python workspace/business_scripts/daily_lock_count.py` | runtime |
| 车型拆分 | `python workspace/business_scripts/lock_by_model.py --limit 5` | runtime |
| 城市分布 | `python workspace/business_scripts/lock_city_distribution.py` | runtime |
| 线索转化 | `python workspace/business_scripts/assign_conversion_analysis.py` | runtime |
| 配置渗透率 | `python workspace/business_scripts/attribute_penetration_report.py` | runtime |
| ATP 月报 | `python workspace/business_scripts/atp_price_report.py 2026-05` | runtime |
| 业务状态排查 | `make state-diagnosis` 或 `python workspace/business_scripts/current_state_diagnosis.py [--as-of YYYY-MM-DD]`(库存×待开票未退订×风险暴露;`AS_OF` 支持历史时点 PIT 重建,可选 `SERIES/FORMAT/OUTPUT`) | runtime |
| 门店→经销商主体画像 | `python workspace/business_scripts/store_dealer_profile.py 门店1 门店2`(返回 门店/经销商主体(Bloc)/大区/该主体门店数(在营)/城市分布 + 近期主理 + 近7日下发线索 + 近7日锁单及车系分布 + CM3留存小订，含主体内排名占比，无独立口径时回落关联车城店;`--status` 在营口径;`--as-of`/`--window-days`;`--format json/csv`) | runtime |
| 主理数据更新 | `python dataset/updater/store_daily_zhuli_to_csv.py [--with-roster]`(Tableau→`dataset/门店日报_主理_当月.csv`;`--with-roster` 另出 `dataset/主理信息表.csv`) | DataOps |
| 每日下发线索（by门店）更新 | `python dataset/updater/store_daily_leads_to_csv.py`(Tableau 165 门店级视图 → `dataset/store_daily_leads.csv`;**滚动窗口增量合并**,逐日扩长;`--dry-run`/`--rebuild`;非办公网 `--mobile`) | DataOps |
| 下发线索（全局渠道级）更新 | `python dataset/updater/assign_data_to_csv.py`(Tableau `core_metric_observation/assign` → `dataset/assign_data.csv`,含门店/平台/APP/快慢闪/直播渠道拆分 + 当日/7/30日转化;Daily pipeline 调用;非办公网 `--mobile`) | DataOps |
| 试驾数据更新 | `python dataset/updater/test_drive_data_to_csv.py`(Tableau `core_metric_observation/7` → `dataset/test_drive_data.csv`;仅 `allupdate` 或独立更新;非办公网 `--mobile`) | DataOps |
| 锁单归因数据更新 | `python dataset/updater/lock_attribution_data_to_parquet.py`(Tableau `1h/sheet10` → `dataset/lock_attribution_data.parquet`;仅 `allupdate` 或独立更新;`--no-export` 仅整理本地 CSV;非办公网 `--mobile`) | DataOps |
| 门店经营状况观察 | `python workspace/utility_scripts/store_operation_observation.py`(全门店 门店/门店类型/门店形态/近7日下发线索/CM3小订/小订线索比;默认仅保留有线索或小订的门店,`--include-relations` 额外纳入无数据快闪/慢闪并标关联门店;`--format csv` 落 `outputs/tables/store_operation_observation.csv`) | utility |
| 门店线索×小订四象限 | `python workspace/research_scripts/store_leads_intention_quadrant.py`(读观察 CSV → 四象限散点 HTML;高/低线索×高/低转化,中位数切分;`--color-by type/format/quadrant` 默认按门店分类着色;`--input`/`--top-label`;落 `outputs/reports/`) | research |
| 释放曲线 | `python workspace/research_scripts/release_curve_analysis.py` | research |
| 预测锁单 | `python workspace/research_scripts/cohort_forecast.py` | research |
| 回测 | `python workspace/research_scripts/lock_predict_backtest.py` | research |
| 同比分析 | `python workspace/research_scripts/quick_lock_ratio.py` | research |
| 预售累计订单跨代际对比 | `python workspace/research_scripts/presale_cumulative_order_compare.py --gens DM1 CM2 LS9 LS8 DM2 --as-of YYYY-MM-DD --format html`(通用预售固定框架:末位=主代际,其余为对标;默认当前 presale 代际;`--format terminal/json/html`;`--to-feishu` 额外产出飞书云文档,默认仅 HTML) | research |
| 预售累计订单跨代际对比（旧入口 shim） | `python workspace/research_scripts/l6_m2_presale_report.py` 已降为 **compatibility shim**（默认 DM2 + HTML，转调上面的通用脚本）；后续功能扩展一律走通用入口，勿再围绕旧脚本开发 | research |
| 预售小订转化漏斗 | `python workspace/business_scripts/presale_intention_funnel.py --series CM3 --as-of YYYY-MM-DD`(泛化任意代际;`--series A B C` 多代际对比;`--list` 列可用代际;`--format terminal/json/csv`;`make presale-funnel SERIES=CM3`;固定链路=series_group_logic→预售窗口→小订池→退订/留存/转大定/锁单) | runtime |
| 锁单月度预估 | `make lock-forecast` 或 `python workspace/research_scripts/structured_business_forecast.py --as-of YYYY-MM-DD --target-month YYYY-MM [--prior-strength N]` | research |
| 开票月度预估 | `make invoice-forecast` 或 `python workspace/research_scripts/invoice_monthly_forecast.py --as-of YYYY-MM-DD --target-month YYYY-MM --lock-regime mode` | research |
| 锁单归因分析 | `make lock-attribution START=2026-01-01 END=2026-08-31 HTML=1`(单样本;可选 `SERIES/CHANNEL`) | make |
| 锁单归因对比 | `make lock-attribution-compare START=2024-01-01 END=2024-08-01 START_B=2026-01-01 END_B=2026-08-01 HTML=1`(两任意样本对比,差异高亮报告;可选 `LABEL/LABEL_B/SERIES_B/CHANNEL_B`) | make |
| Auto Launch（独立仓库） | `cd ../mashang-auto-launch && PYTHONPATH=research_apps python -m auto_launch.cli ...` | sibling |
| Product Expert（独立仓库） | `cd ../mashang-product-expert && python scripts/build_report.py ...` | sibling |
| NEV-APEAL（独立归档仓库） | `cd ../mashang-nev-apeal && python cli.py ...` | sibling |
| VOC 分析 | `python workspace/utility_scripts/voc_theme_analysis.py` | utility |
| 数据字典 | `python workspace/utility_scripts/data_dictionary.py` | utility |
| 分组重叠审计 | `python workspace/utility_scripts/audit_series_group_overlap.py [--json] [--strict]` | utility |
| 每日观察 | `python workspace/utility_scripts/skills_order_observation_daily.py` | utility |
| 达成率预警 | `python workspace/utility_scripts/skills_attainment_rate_alert.py --days 10` | utility |
| 数据更新并同步 | `make data-pipeline`（写操作；**仅刷新订单 + 下发线索**；旧名 `daily-data-pipeline`；办公网不可达时自动回退移动链路，可 `MOBILE=1` 强制） | DataOps |
| 全量更新 + 校验 | `make allupdate`（写操作：`data-refresh` + `data-validate`；含试驾 / 锁单归因“更新 + 整理”；`make updateall` 为兼容别名） | DataOps |
| 数据更新 + 监控推送 | `make daily-ops`（写操作：data-pipeline + sales-monitor） | DataOps |
| 预检数据 | `make data-pipeline-dry-run`（只读；旧名 `daily-data-pipeline-dry-run`） | DataOps |
| 当前预售/上市监控 | `make sales-monitor`（当前 active 代际 + phase；旧名 `monitor`；先 `make sales-monitor-dry-run` 预览） | monitor |
| 数据更新+指定代际监控走廊 | `make monitor-sync SERIES=CM3 PHASE=launch|presale [DRY=1]`（仅刷新订单表 → 计算 → 推送/dry-run；旧名 `sales-monitor-sync`） | monitor |
| 指定代际小订快照 | `make presale-snapshot SERIES=CM3`（先 `DRY=1` 预览；底层 `presale_metrics_to_feishu.py --series CM3`） | monitor |
| 常驻调度 | `make sales-scheduler`（旧名 `scheduler`；08:50 刷新订单+下发线索，key day 仅刷新订单） | monitor |
| 解析验证范围 | `make verify-scope`（按改动解析最小验证范围） | harness |
| 执行验证 | `make verify`（仅 scope 内；baseline 不算回归） | harness |
| 扩大验证 | `make verify-all`（显式全量） | harness |
| 运行 Follow-up Eval | `python workspace/eval/run_followup_eval.py` |
| 运行 Numeric Eval | `python workspace/eval/run_numeric_eval.py` |
| 解析自然语言 | `python workspace/eval/parse_context_cli.py "昨天锁单数分车型"` |
| Smoke Test | `pytest workspace/tests -q` |
| 根数据集构建测试 | `pytest tests/ -q`（根 `tests/`，TP&MIX-ways 构建契约） |
