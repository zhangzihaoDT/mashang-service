# 订单与锁单分析 · Codex 本地插件

从 mashang-service 根目录安装。需要本机 Codex CLI、仓库 .venv 和已授权的订单快照。插件不包含订单数据、凭证或刷新权限。

```bash
codex plugin marketplace add "$PWD"
codex plugin add automotive-order-analysis@mashang-service
```

在本仓库新会话中使用 **订单与锁单分析**。也可直接指定 [order-analysis](skills/order-analysis/SKILL.md) 试用。插件通过 [入口说明](skills/order-analysis/references.md) 引用数据、知识、代际算子和受控刷新连接器，仅使用本地读取路径。技能编辑源位于 [skills/order-analysis](../../skills/order-analysis/SKILL.md)。仓内插件和 OpenCode 使用同一来源。安装清单负责 Codex 发现，无常驻服务。

## 试用问题与验收

| 提问 | 检查重点 |
|---|---|
| 2026-12-13 LS8 新增订单和锁单分别多少？ | 区分创建与锁单，并列全车系和同名代际 |
| 全车系这批锁单哪些上牌城市并列第一？ | 继承日期和样本，保留并列，核对未知组 |
| 当天新增订单最终转化率多少？ | 固定创建队列，区分快照已锁和最终转化 |
| 比较最近两个完整周的城市贡献，能证明是投放减少吗？ | 对齐完整周，差额核平，识别因果证据缺口 |
| LS8 上市后锁单都是新增需求吗？ | 查官方上市日和预售池，区分历史释放与新增 |
| 快照未覆盖昨天，能否直接报零？ | 报告缺口，不刷新或推送 |

## 只读回归

在仓库根执行 `.venv/bin/python plugins/automotive-order-analysis/eval/check_snapshot.py`。需要覆盖 2026-12-13 且包含次日事件的本地快照。用原表与共享分类算子核对四个脚本的范围和漏斗边界，不固定历史单量。该检查不替代上面的 Agent 行为试用。业务入口若改变口径，先复核再更新样例。
