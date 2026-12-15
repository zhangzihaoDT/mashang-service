# 研究工作区

从[项目首页](../README.md)定位资产，按[研究约定](AGENTS.md)记录实验与证据。研究成果可直接交付，有复用价值的部分按职责归入六类资产。

已有[车型上市研究入口](../docs/业务能力/车型预售与上市/vehicle_launch_capabilities.md)与 [评测](eval/) 仍在原位置运行。现存业务脚本和工具仅承接尚未完成迁移的调用。订单稳定命令见 [apps/cli/orders](../apps/cli/orders/)。

## 生产调用的临时位置

原有门店、线索、配置、价格、库存、监控与 CPCA 命令仍承接参数、报告和已授权执行。计算分别由 [门店匹配](../operators/store_matching.py)、[线索转化](../operators/assign_conversion.py)、[配置判断](../operators/orders/attribute_penetration.py)、[权益价](../operators/equity_price.py)、[库存状态](../operators/inventory_state.py)、[订单算子](../operators/orders/) 和 [CPCA 零售](../operators/cpca_retail.py) 维护。监控的新鲜度检查在 [Data](../data/loaders/order_freshness.py)，卡片在 [应用](../apps/sales_monitor/)。

DSH 的 order-config-ratio 仍从 `utils/monitors/launch.py` 导入上市日期与开售时间，business_runtime 仍按文件路径加载 `utils/monitors/phase.py`。外部调用方改用新来源、代际窗口回放一致并确认一个调用周期无旧访问前保留这两个导入入口。此处不维护计算副本。
