# Capability Consumption

本目录是 V3 生产能力消费关系的 machine-readable 来源与检查器。

## 来源与产物

- [registry.json](registry.json)：Canonical Skills、调用入口、Job、runtime-only 配置、宿主投影例外和验证记录。
- [project.py](project.py)：生成/检查宿主 Skill 软链接和消费矩阵。
- [independent-session-check.md](independent-session-check.md)：独立新 Session 的消费验收提示与回执要求。
- [capability-consumption-matrix.md](../../docs/architecture/capability-consumption-matrix.md)：由 registry 生成的审计矩阵。
- [capability-maturity-v1.md](../../docs/architecture/capability-maturity-v1.md)：七维成熟度口径（含第七维 `Efficient`）。
- [v3-capability-consumption-audit-2026-12-16.md](../../docs/architecture/v3-capability-consumption-audit-2026-12-16.md)：先行审计问题和原始矩阵基线。

## 使用

```bash
make capabilities-generate   # 生成 active Canonical Skills 的宿主投影与矩阵
make capabilities-check      # 只读检查投影、入口、Job、权限边界和 smoke
make verify-scope            # 解析本次改动的验证范围
make verify                  # 运行 scope 内验证
```

规则：

- 12 个 Canonical Skills 中，11 active 必须投影到 `.dsh/skills` 和 `.opencode/skills`；唯一 retired 的 `refresh-and-analyze` 不投影。
- `.opencode/skills/diagram-design` 是显式仓外 upstream exception，不由本仓复制。
- 私密运行配置、外部服务授权和宿主 Session 行为不得由 symlink、单测或当前实现 Session 的 `--help` 推断为 `Verified`；只有 `verification_runs` 中两个宿主的独立新 Session 回执（实际发现 + 至少一个安全可调用 smoke）才能驱动 `Verified`。
- Capability Consumption Matrix 使用七个评价维度：Implemented、Tested、Discoverable、Configured、Callable、Verified、**Efficient**。`Efficient` 不得由测试通过、主观观感或单次耗时推断；只有 registry 的 `efficiency_evidence` 中已登记、且汇总通过全部门槛的正式基准证据才能驱动（当前唯一证据覆盖 `automotive-sales-query` + `mashang-diagram` 的 V1 Ranked Bar 联合消费流；不外推至 Diagram Capability Extension V1.1 的 Trend Line / Diverging Bar）。
- 新 capability 变更需同步 registry、生成产物、测试与验证；`make verify` 会命中 `capability.projection`。
