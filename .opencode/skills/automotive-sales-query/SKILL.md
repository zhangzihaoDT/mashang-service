---
name: automotive-sales-query
version: "0.2"
scope: standalone_feishu_parquet_query
description: 通过宿主已授权的飞书文件访问能力获取六张 TP&MIX-ways Parquet，并由随包 DuckDB 引擎执行 12 类汽车市场查询。
---

# automotive-sales-query v0.2

## 能力与数据源契约

本 Skill 是 **Standalone & Portable Connected Data Skill**。唯一正式查询数据源是指定飞书云盘目录：

<https://xfmkp6q7le.feishu.cn/drive/folder/KScufNbL5lvIzUdYholct2SlnEg>

目录中的六张 Parquet：

- `market_energy_monthly.parquet`
- `brand_monthly.parquet`
- `model_monthly.parquet`
- `geo_monthly.parquet`
- `price_segment_monthly.parquet`
- `product_segment_monthly.parquet`

ZIP 解压后可在没有 `REPO_ROOT`、`shared`、`utils`、`workspace`、本地 Registry、项目数据快照或项目虚拟环境的情况下运行。支持 Python 3.11+；查询逻辑只依赖 Skill 自带模块、Python 标准库和 DuckDB。

数据文件由**宿主环境已经授权的飞书文件访问能力**枚举和下载。宿主可以使用其可用的 MCP、CLI 或其他已授权适配器；Skill 不假设所有 Agent 安装相同工具，也不内置账号凭证或登录流程。宿主把 Parquet 下载到当前 Runtime 的临时目录/缓存目录，再将路径和版本清单显式交给 CLI。

如果宿主没有访问授权、下载能力或无法生成完整版本清单，必须停止并返回 `ACCESS_DENIED`、`DOWNLOAD_FAILED` 或 `DATA_VERSION_UNVERIFIED`。**禁止改用仓库本地快照、Registry、互联网数据或模型记忆代替云盘源文件。**

宿主受管 Business Job 另支持 `managed-local-v1`。宿主按主体、线程、Job 和清单 SHA-256 授权。清单用 `handed_off_at` 记录本地交接时刻，用 `historical_evidence` 固定历史验收报告及来源目录，各表登记历史文件 ID、修改时间、大小与历史 SHA-256。实际文件必须逐表与历史哈希一致。独立 CLI 默认仍使用上面的云盘交接契约。

## 12 个标准查询

| Query ID | 查询能力 | 飞书 Parquet |
|---|---|---|
| `market_overview` | 全国市场销量、同比、渗透率 | `market_energy_monthly` |
| `brand_sales` | 指定品牌销量 | `brand_monthly` |
| `brand_breakdown` | 品牌分车型销量组成 | `model_monthly` |
| `model_sales` | 指定车型销量 | `model_monthly` |
| `model_energy_sales` | 指定车型分动力销量 | `model_monthly` |
| `model_ranking` | 车型销量排名 | `model_monthly` |
| `brand_ranking` | 品牌销量排名 | `brand_monthly` |
| `geo_sales` | 区域市场销量 | `geo_monthly` |
| `price_segment` | 价格带市场结构 | `price_segment_monthly` |
| `product_segment` | 产品细分市场结构 | `product_segment_monthly` |
| `sales_trend` | 月度销量趋势 | 按主题选择对应表 |
| `dataset_status` | 六表覆盖月份、版本、新鲜度与可用性 | 六张表全部 |

查询映射、必要字段、grain、维度、别名和动力映射统一由 `scripts/query_catalog.json` 定义。

## 执行流程

### 1. 解析用户问题

Agent 只负责确定 Query ID 与参数，不自行拼 SQL 或重新实现计算。用户必须提供查询月份或趋势范围；缺少必要条件、品牌/车型歧义无法消解时，先澄清。

品牌别名包含 `小鹏汽车` → `小鹏`。车型优先精确匹配；未精确匹配时，仅允许唯一后缀匹配，例如 `--brand 腾势 --model N8` 可匹配唯一的 `腾势N8`。多候选时返回 `AMBIGUOUS_MATCH`，不得猜测。

动力代码：

- `BEV` → `fuel_type=纯电动`
- `PHEV` → `fuel_type=插电式混合动力`
- `EREV` → `fuel_type=增程型电动`
- `FCEV` → `fuel_type=燃料电池`
- `NEV` / `OTHER` → 对相应表的 `fuel_type_group` 筛选

### 2. 请求宿主读取指定目录

调用宿主已有、已授权的文件访问能力：

1. 枚举指定 folder ID `KScufNbL5lvIzUdYholct2SlnEg`。
2. 只选择本次 Query ID 所需文件；`dataset_status` 需要六张表全部。
3. 下载到 Runtime 临时目录，不写入仓库数据集目录。
4. 宿主能力或 Agent 将其**实际返回/显示的元数据**序列化为符合 `scripts/host_adapter_contract.json` 的 JSON 清单。
5. 清单必须标明源 folder ID、Provider、枚举/下载时间，以及每个文件的名称、file ID、parent folder ID、最后修改时间、文件大小、下载完整标记和 SHA-256。不得包含 Cookie、Token、App Secret 或其他凭证。
6. CLI 校验清单、文件完整性、Parquet Schema 和数据月份。任一检查失败即停止查询。

清单只是授权文件访问结果的交接记录；每个来源字段必须来自实际云盘枚举/文件详情，下载字节数和 SHA-256 必须从实际文件计算，不得凭空填写。`--data-file` 路径必须对应清单中同名表的完整下载文件。

### 3. 执行独立 CLI

在 Skill 解压目录安装依赖：

```bash
python -m pip install -r scripts/requirements.txt
```

CLI 直接由 Skill 自带的 Python 文件执行；不要求安装全局 `automotive-query` 命令：

```bash
python scripts/automotive_query.py \
  --query brand_breakdown \
  --brand 小鹏汽车 \
  --month 2026-11 \
  --manifest "$RUNTIME_DIR/manifest.json" \
  --data-file "model_monthly=$RUNTIME_DIR/model_monthly.parquet" \
  --format json
```

腾势 N8 纯电示例：

```bash
python scripts/automotive_query.py \
  --query model_energy_sales \
  --brand 腾势 \
  --model N8 \
  --energy BEV \
  --month 2026-11 \
  --manifest "$RUNTIME_DIR/manifest.json" \
  --data-file "model_monthly=$RUNTIME_DIR/model_monthly.parquet" \
  --format json
```

数据集状态/覆盖范围需要提供全部六张表：

```bash
python scripts/automotive_query.py \
  --query dataset_status \
  --manifest "$RUNTIME_DIR/manifest.json" \
  --data-file "market_energy_monthly=$RUNTIME_DIR/market_energy_monthly.parquet" \
  --data-file "brand_monthly=$RUNTIME_DIR/brand_monthly.parquet" \
  --data-file "model_monthly=$RUNTIME_DIR/model_monthly.parquet" \
  --data-file "geo_monthly=$RUNTIME_DIR/geo_monthly.parquet" \
  --data-file "price_segment_monthly=$RUNTIME_DIR/price_segment_monthly.parquet" \
  --data-file "product_segment_monthly=$RUNTIME_DIR/product_segment_monthly.parquet" \
  --format json
```

CLI 接收的主要查询参数：

| 参数 | 含义 |
|---|---|
| `--query` | 上述 12 个 Query ID |
| `--month` | 单月 `YYYY-MM` |
| `--start-month` / `--end-month` | 趋势起止月，包含首尾 |
| `--topic` | 趋势主题：`market/brand/model/geo/price/product` |
| `--brand` / `--model` | 品牌、车型 |
| `--energy` | 动力代码 |
| `--region` / `--province` / `--city` | 区域筛选 |
| `--price-band` / `--price-grain` | 价格带值及 `5w` / `10w` 档位 |
| `--segment` | `saic_segment` 细分筛选 |
| `--dimension` | 结果分组维度 |
| `--limit` | 排名返回数量，默认 10 |
| `--manifest` | 宿主访问能力生成的数据来源/版本清单 |
| `--data-file TABLE=PATH` | 已下载 Parquet 的本地临时路径；可重复传入 |
| `--format` | `json`（默认）或 `terminal` |

`RUNTIME_DIR` 仅为示例变量，由宿主在当前 Runtime 中选择临时目录；Skill 不固定或假设任何宿主文件系统绝对路径。

### 4. 解释结果

CLI 输出标准 JSON Result Contract，包含 `status`、`scope`、`result`、`warnings`、`errors`。仅在 `status=success` 时报告销量；明确引用云盘目录、文件版本/更新时间、查询月份和销量口径。

错误码语义：

| 错误码 | 含义 |
|---|---|
| `ACCESS_DENIED` | 宿主访问云盘权限不足；由宿主能力报告 |
| `DOWNLOAD_FAILED` | 指定文件未下载、文件缺失或宿主未确认下载完成 |
| `DATA_VERSION_UNVERIFIED` | 来源目录、文件 ID/版本或修改时间无法确认 |
| `FILE_INTEGRITY_FAILED` | 文件大小或 SHA-256 与宿主清单不一致 |
| `PARQUET_INVALID` | 文件损坏或不是可读 Parquet |
| `SCHEMA_INVALID` | 必要字段或关键类型不符合契约 |
| `DATA_QUALITY_FAILED` | 日期无效、销量非数值或负销量 |
| `DATA_NOT_AVAILABLE` | 请求月份在实际 Parquet 中不存在，或范围内有缺月；不是零销量 |
| `NO_MATCH` | 该月有数据，但品牌、车型或筛选条件无匹配 |
| `AMBIGUOUS_MATCH` | 品牌/车型名称匹配多个候选 |
| `INVALID_FILTER` | 当前数据表不支持所请求筛选或分组维度 |

不得把 `DATA_NOT_AVAILABLE` 或 `NO_MATCH` 改述成销量为 0。

## 已确认的业务口径

- `sales` 按表内 grain 聚合；`brand_monthly` 聚合品牌时保留同品牌不同 `ownership_type` / `oem` / `domestic_import` 行后再求和。
- `model_monthly` 按车型汇总时合并子车型、驱动形式和燃料拆分行；车型排名以品牌+车型区分同名车型。
- 加权指标不得求和或简单平均；本 CLI 现有 12 个 Query ID 只报告销量及市场概览派生值。
- 同比为本月销量 / 去年同月销量 − 1；去年同期缺失/为零时同比返回 `null` 并说明原因。
- 新能源渗透率的分子/分母从互斥 `fuel_type` 行计算，不混加燃料分组与燃料明细。
- 价格段使用 `tp_bucket_5w` 或 `tp_bucket_10w`，不可混用。
- 只消费本次宿主提供的文件路径；不访问 URL、不查询其他目录、不读取仓库 Parquet。

## 安全边界

- 只下载和读取指定目录内六张 Parquet；只在 Runtime 临时目录/缓存目录保存下载副本。
- 不修改、上传、移动、删除或发布云盘源文件；不扩大飞书应用权限。
- 不把 App ID/Secret、Cookie、访问令牌放进 Skill、manifest、日志、ZIP 或命令行参数。
- 不实现浏览器登录，不要求某个固定 MCP、CLI、服务器或 Mac 连接器；宿主负责既有授权与文件访问。
- 不包含业务 Parquet 数据，不从仓库旧快照或互联网补数。
- DuckDB 仅用于 Skill 进程内存连接，查询语句固定为只读 `SELECT`；用户输入只作为绑定值，标识符只接受 catalog allowlist。

## 本地独立验收与交付文件

在仓库外临时目录解压后执行：

```bash
python -m pip install -r scripts/requirements.txt
python -m unittest discover -s scripts/tests -p 'test_*.py' -v
```

真实云盘查询、月份覆盖、独立 SQL 对账及验收环境记录见 `reports/cloud_query_acceptance.md`。ZIP 中包含该报告和必要模块，但不含 Parquet、仓库绝对路径或任何凭证。

## Skill 文件

- `scripts/automotive_query.py` — 独立参数化 DuckDB 查询引擎
- `scripts/query_catalog.json` — 12 个查询、Schema、grain、参数维度与别名
- `scripts/host_adapter_contract.json` — 已授权宿主文件访问 handoff 契约
- `scripts/requirements.txt` — 运行依赖
- `scripts/tests/` — 独立运行测试
- `reports/cloud_query_acceptance.md` — 实际云盘下载与查询验收记录
