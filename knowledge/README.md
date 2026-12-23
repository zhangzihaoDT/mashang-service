# 汽车业务知识

- [业务术语](entities/business_glossary.md)、[车型映射](entities/vehicle_mapping.md) 和 [车型定位](entities/model_positioning.yaml) 用于辨别实体、别名和代际；[智己大区分布](entities/store_region_business_definition.md) 作为门店大区参考。
- [时间规则](rules/time_window_rules.md) 解释统计窗口。按[业务定义](rules/business_definition.json)核对上市和预售日期，车展事件见[日历](rules/auto_show_calendar.json)。
- [指标口径](metrics/metric_definitions.md) 对应[指标定义](metrics/metrics.json)。选配分析还需核对[配置语义](rules/config_semantics.json)。
- [IPMS 六阶段与八大分析模块](methodologies/ipms_methodology.html)：行业分析框架归纳，非华为官方文件。

定义变更时同步校验文档中的代际、上市窗口、优先级和指标。字段类型与表粒度见[数据契约](../data/contracts/schema.md)。
