# Shared 兼容入口

本目录只保留外部消费者仍在使用的四个符号链接。仓内代码直接读取目标文件。禁止在此维护定义、读取器或算子。

| 入口 | 目标 | 外部阻塞及退出验证 |
|---|---|---|
| schema/business_definition.json | [代际和业务定义](../knowledge/rules/business_definition.json) | DSH 的 scripts/business_runtime.py、scripts/scheduler_service.py 和 src/app/service-query-params.ts 仍以旧路径解析代际。需逐一切换并回放代际与时间窗口。 |
| schema/metrics.json | [指标](../knowledge/metrics/metrics.json) | DSH 的 plugins/dsh-data-prep/dev/mashang-config.mjs 与 src/app/service-queries.ts 按定义 ID 拼接旧路径，涉及三份 JSON。需验证快照摘要和版本。 |
| schema/config_semantics.json | [配置语义](../knowledge/rules/config_semantics.json) | 除上述快照依赖，DSH 的 plugins/order-config-ratio/query.py 仍读取旧路径。需复核选配占比及缺失值。 |
| operators | [算子](../operators/) | 同一配置占比插件仍将 shared 加入模块路径以加载 product_attributes 和 series_group_logic。需验证移除路径后导入及结果。 |

Service 维护者在外部联调时向 DSH 维护者核对调用记录。所有对应消费者改用新路径、回放一致且一个完整调用周期无旧访问后逐项删除。此次未修改外部仓库，未核验的生产调用不能视为已退出。
