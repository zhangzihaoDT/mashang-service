# 研究工作区

从[项目首页](../README.md)定位资产，按[研究约定](AGENTS.md)记录实验与证据。试算与草稿留在课题目录，确认正式交付的定稿放到根目录 [outputs](../outputs/)，有复用价值的部分按职责归入六类资产。

已有[车型上市研究入口](../docs/业务能力/车型预售与上市/vehicle_launch_capabilities.md)保留在研究区。[评测](../eval/) 从仓库根目录运行。业务脚本目录仅保留兼容命令和链接。订单稳定命令见 [apps/cli/orders](../apps/cli/orders/)。

## 旧调用的退出条件

应用入口在 [apps](../apps/)。兼容链接只为旧 Job、调度、评测及已有调用保留。确认直接调用新入口、回执一致且一个完整运行周期无旧访问后逐项移除。计算分别由 [门店匹配](../operators/store_matching.py)、[线索转化](../operators/assign_conversion.py)、[配置判断](../operators/orders/attribute_penetration.py)、[权益价](../operators/equity_price.py)、[库存状态](../operators/inventory_state.py)、[订单算子](../operators/orders/) 和 [CPCA 零售](../operators/cpca_retail.py) 维护。监控的新鲜度检查在 [Data](../data/loaders/order_freshness.py)，卡片在 [应用](../apps/sales_monitor/)。

DSH 的 order-config-ratio 仍从 `utils/monitors/launch.py` 导入上市日期与开售时间，business_runtime 仍按文件路径加载 `utils/monitors/phase.py`。外部调用方改用新来源、代际窗口回放一致并确认一个调用周期无旧访问前保留这两个导入入口。此处不维护计算副本。
