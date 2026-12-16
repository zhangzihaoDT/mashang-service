# 区域上险量

区域上险量和 TIPMIX 是两个平级的数据资产。区域上险量从 Tableau 视图 `_17942928090430/1` 刷新到 `data/production/regional_registration/`，并通过独立命令运行。车型匹配读取同月本地 TIPMIX 的 `model_monthly`。 [Tableau 视图](https://tableau-hs.immotors.com/#/views/_17942928090430/1)

## 从仓库根目录运行

```bash
make update-regional-registration-dataset
make update-regional-registration-dataset MONTH=2026-10
make update-regional-registration-dataset INPUT=/path/to/export.csv
make match-regional-registration MONTH=2026-10
make -s match-regional-registration MONTH=2026-10 FORMAT=json
```

更新使用项目已有的 Tableau PAT。必要时可传 `MOBILE=1` 使用移动链路。默认按月发布本次导出涉及的月份，针对单月可以传 `MONTH`。每次先校验导出表头、日期、品牌、车型、燃料和销量，再原子替换各月快照。文件窗口之外的月份保留原快照。每日和全量业务刷新仍各自按其调度契约运行，区域上险量通过自己的入口更新。

| 路径 | 内容 |
|---|---|
| `data/production/regional_registration/raw_csv/YYYY-MM.csv` | 区域上险量 Tableau 原始字段的月度快照 |
| `data/production/regional_registration/matches/YYYY-MM.csv` | 每个 CSV 品牌和车型名称的销量、匹配结论、TIPMIX 品牌及 `model`、候选列表 |
| `knowledge/rules/regional_registration_aliases.csv` | 按车型审定的别名及待复核候选、复核月份与证据标记 |

## 匹配和覆盖率

按指定月份分别读取两份数据。区域上险量按 `品牌 + 车型_CN` 汇总 `量`。TIPMIX 按 `brand + model` 汇总，保留 `sub_model` 与燃料销量作为匹配证据。名称比较统一全半角、大小写及空格。相同 `model` 名称跨品牌时各自保留。

- 已核实的别名优先使用，其目标须出现在 TIPMIX 的同月数据中。映射表的 `mode=review` 保留待核、待拆分的候选。
- 新车型先检查同品牌 `model` 同名；同品牌的子车型同名和品牌前缀规则须得到唯一候选，并通过分燃料销量核对。销量差为各燃料绝对差之和，容差取 6 辆与 CSV 车型销量的 6% 二者中较大值。比较时将 CNG 和两种双燃料写法统一到 TIPMIX 的双燃料口径。
- 多个区域车型可以归到同一 TIPMIX `brand + model`。匹配明细中的 `tipmix_model_fuel_sales` 是 TIPMIX 车型级销量，同一个目标的明细行会重复显示。车型归并时用 `regional_sales` 按 TIPMIX 品牌和 `model` 加总。

未匹配率等于未映射到单一 TIPMIX 品牌和 `model` 的区域上险量除以该月区域上险总量。终端给出摘要，`FORMAT=json` 输出 Result Contract 和分状态销量；`OUTPUT=...` 可指定明细路径。缺少区域上险量月份时返回错误。TIPMIX 缺少同期数据时返回 `partial_success`，全部销量标记为 `tipmix_month_missing`。该状态表示同期覆盖缺口。
