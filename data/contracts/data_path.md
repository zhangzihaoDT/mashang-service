下发线索转化率：data/production/assign_data.csv
试驾分析：data/production/test_drive_data.csv
订单分析：data/production/order_data.parquet
锁单归因：data/production/lock_attribution_data.parquet
选配信息：data/production/config_attribute.parquet
微信群聊：data/production/wechat/\*.parquet
正反向对比：data/production/competition_pk_weekly.csv
智己大区分布：/Users/zihao\_/Documents/coding/dataset/original/store_region_business_definition_data.csv
门店信息（门店代码/名称/城市/大区/类型/开业时间/停业时间）：/Users/zihao\_/Documents/coding/dataset/original/store_info.csv
门店信息备注（字段定义见 store_info_schema.json；读取统一用 data/loaders/store_info_loader.py，data_path 匹配关键词『门店信息』）：/Users/zihao\_/Documents/coding/dataset/original/store_info.csv
交付-库存（VIN 级生产/质检/入库/发运/交付事件时间线）：data/production/delivery_inventory.parquet

> 仓库内路径相对仓库根解析；外部 original 路径为机器特定绝对路径，换机时需更新。
