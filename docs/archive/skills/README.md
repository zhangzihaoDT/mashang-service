# P2 能力归档

2026-12-18 · 基线 1b59806。按使用需求收敛能力，冻结专属资产，仅供审计。禁止发现、执行、测试或日常维护。下列原路径均映射到本目录下的 `<能力名>/<原路径>`。前三项移除 .dsh/skills 和 .opencode/skills 同名链接，第四项此前已停止投影。无专属 Make 或调度项。

## launch-user-profile-insights

停用上市画像工作流和 user_profile CLI。看板、上市和预售同期对比继续使用城市及年龄函数，订单规则与监控保留。

- `skills/launch-user-profile-insights/SKILL.md`
- `skills/launch-user-profile-insights/references/d1-d5-example.md`
- `apps/orders/user_profile.py`

## monthly-market-report

停用月报 runner、简报生成及查询配置。保留上险查询、品牌趋势和通用报告渲染。

- `skills/monthly-market-report/SKILL.md`
- `workspace/research_scripts/market_report/__init__.py`
- `workspace/research_scripts/market_report/generate_monthly_brief.py`
- `workspace/research_scripts/market_report/run_monthly_market_report.py`
- `workspace/configs/monthly_market_report_queries.yaml`
- `docs/业务能力/市场与竞争/monthly_market_report.md`
- `tests/service/test_monthly_market_report.py`

## cpca-market-retail-poster

注销同名 OpenCode Command、Job、应用及 poster/generation 生成链。CPCA Weekly 继续使用 briefing loader，飞书通知仍由公共连接器负责。

- `skills/cpca-market-retail-poster/SKILL.md`
- `skills/cpca-market-retail-poster/assets/reference-poster.png`
- `skills/cpca-market-retail-poster/references/generation-and-review.md`
- `skills/cpca-market-retail-poster/references/poster-prompt-v1.2.txt`
- `skills/cpca-market-retail-poster/references/poster-prompt.txt`
- `skills/cpca-market-retail-poster/references/production-baseline.json`
- `skills/cpca-market-retail-poster/scripts/generation.py`
- `skills/cpca-market-retail-poster/scripts/poster.py`
- `apps/market/cpca_market_retail_poster.py`
- `operators/cpca_retail.py`
- `.opencode/commands/cpca-market-retail-poster.md`
- `docs/数据获取/cpca_market_retail_poster_job.md`
- `tests/service/test_cpca_market_retail_poster_job.py`

## refresh-and-analyze

旧 Superagent refresh_snapshot / Ticket 编排已停用，无在用入口。保留独立数据刷新和 LS8、上市监控使用的只读 jobs.snapshot。

- `skills/refresh-and-analyze/SKILL.md`

## 配置摘录

海报目录另存 jobs/config/jobs_config.json 同名 Job 和 support/capabilities/registry.json 的 Command 条目。历史会话记录仅代表原验证日期。

月报目录另存 support/verification/tests/test_verification_scope.py 的专属测试片段。对应 scope_contract.json 的月报规则和测试目标随之注销。
