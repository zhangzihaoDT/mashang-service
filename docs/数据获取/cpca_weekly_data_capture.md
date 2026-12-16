# CPCA Weekly Data Capture Dataset Contract

> **状态：2026-12-16 退出管理，历史归档。** FeedCoop 周度早源快照不再维护；`skills/cpca-weekly-data-capture`、OpenCode 发现链接和 Makefile 早源目标已移除。下方记录的是历史方法与历史产物，不再作为当前运行入口。当前官方周度口径使用 `mashang-data/exports/cpca/briefing.v1.json`。

## 归属与角色

- `cpca-weekly-data-capture` 曾为 workspace Skill；2026-12-16 起退出管理。
- `data/archive/market/cpca_weekly/` 保留为历史快照。
- 底层研究脚本：`workspace/research_scripts/cpca_weekly_early_signal.py` 保留为历史方法，数据输出路径已迁至 `data/archive/market/cpca_weekly/`；不再作为维护入口。

## 历史运行入口（已停用）

```bash
make cpca-weekly-data-capture WEEK=2026-W26
```

**`WEEK` 表示数据归属周，不是运行周。**
例如 2026-07-01（周三）运行时，应传 `WEEK=2026-W26`（上一周数据）。

## Dataset 文件

| 文件 | 说明 |
|------|------|
| `cpca_weekly_data_capture.json` | **evidence / 原材料捕捉结果** — first_signal、final_confirmation、evidence、core_metrics |
| `cpca_weekly_fact_result.json` | **事实确认后的结果资产** — 按 detected_period 归因，带置信度和可发布文本 |

## 消费规则

- 下游默认只消费：
  - `best_fact.publish_ready_text`
  - `best_fact.publish_ready_plaintext`
  - `best_fact.structured_metrics`
  - `best_fact.source_consensus`
- `candidate_facts` 仅作候选诊断，**不作为默认发布结果**
- `rejected_facts` 仅作排除原因诊断
- `consumer_contract` 定义在 `fact_result` 顶层字段

## capture_status 规则

| status | 条件 |
|--------|------|
| `evidence_only` | 有命中但未抽取到核心字段 |
| `early_only` | P0 命中 + 抽取到核心字段，CADA 未发布 |
| `final_confirmed` | CADA 发布且数据一致 |
| `conflict` | CADA 发布但数据不一致 |

## 历史 JSON 归档策略

- `data/archive/market/cpca_weekly/*.json` 是已冻结的历史产物
- `data/archive/` 在 `.gitignore` 中，实际数据不进入 Git
- 本页是历史方法说明，不再对应活跃运行入口
- README 与 JSON 均由历史归档保存

## Quality Gates

| Gate | 说明 |
|------|------|
| `period_confirmed` | period 与目标周兼容 |
| `headline_fields_complete` | PV + NEV + PEN 三个头部字段中 ≥2 个 |
| `full_publish_fields_complete` | 全部 11 个结构化字段齐全 |
| `complete_p0_pair_found` | passenger P0 与 NEV P0 均已找到 |
| `final_source_missing` | CADA 官网尚未命中 |

## Source Hierarchy

| 层级 | 源 | 角色 |
|------|-----|------|
| P0 | stcn.com / 人民财讯 / 证券时报网 | early_signal |
| P0_final | CADA 官网 | final_authoritative |
| P1 | 新浪财经、东方财富、财联社、每日经济新闻 | fast_repost |
| P2 | 搜狐 | near_fulltext_sync |
