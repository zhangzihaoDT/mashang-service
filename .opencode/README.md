# OpenCode 宿主适配

[技能链接](skills/README.md) 发现根目录的 [Skills](../skills/)。项目技能及其参考资料只在源目录维护。外部 diagram-design 由上游维护。

[图表命令](commands/diagram.md) 转交 [图表路由](../skills/mashang-diagram/SKILL.md)，[海报命令](commands/cpca-market-retail-poster.md) 调用现有 Job。图表上游的宿主接入见[适配说明](integrations/diagram-design.md)。

工程验证由 [support/verification](../support/verification/README.md) 维护，从根目录依次执行 `make verify-scope` 和 `make verify`。能力投影由 `make capabilities-generate` 生成，`make capabilities-check` 检查。
