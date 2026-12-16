---
description: 直接调用 CPCA 全国乘用车市场零售简报海报 Business Job
---

从仓库根目录调用 `.venv/bin/python -B -m jobs.cli --job cpca-market-retail-poster --format json`。有明确统计截止日时传 `--job-param date=YYYY-MM-DD`。生成模型是外部付费/联网副作用，只有用户明确授权生成时才传 `--job-param mode=render`；不得因用户要“报告/查看”就自动生成。将 Job 返回的预检、待验收或失败状态直接反馈给用户，手动验收入口见 Job 契约。

$ARGUMENTS
