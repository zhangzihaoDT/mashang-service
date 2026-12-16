# 数据归档物理迁移报告（Phase 2）

- **日期**：2026-12-16
- **范围**：将已确认退出活跃管理的历史数据从 `data/production/` 迁入 `data/archive/`；不重建更新机制，不改变业务能力。
- **结果**：73 个数据文件和 5 个支持文件完成迁移；数据文件迁移前后 SHA-256 一致率 **100%**；41 个活跃包文件、3 个历史重建输入和 54 个 staging 文件保持原位置。

## 1. 迁移前准备

- 生成迁移前完整清单：`.local/backups/data-archive-pre-2026-12-16.json`（逐文件记录原路径、归档路径、大小、SHA-256；本机保留）。
- 创建迁移前备份：`.local/backups/data-archive-2026-12-16.tar.gz`（53 MB，78 个文件，包含数据与支持文件原文；本机忽略目录）。
- 核对读取/写入路径：应用、研究脚本、support 文件、合同、文档和测试；对 41 个活跃包文件和 3 个历史重建输入做位置核对。
- Git 忽略规则：`/data/production/` 已有规则，新增 `/data/archive/`；通过 `git check-ignore` 确认两类实际数据均被忽略。
- 归档布局：`data/archive/` 镜像 `data/production/` 相对路径；`data/production/archive/official_config/` 单独映射为 `data/archive/official_config/`。
- 未发现未盘点的活跃依赖；所有历史消费者路径同步更新，未发现需要停止迁移的资产。

## 2. 迁移结果

| 项目 | 迁移前 | 迁移后 | 说明 |
|---|---:|---:|---|
| `data/production/` 数据文件（不含 staging） | 117 | 44 | 41 个活跃包文件 + 3 个历史重建输入 |
| `data/production/` 支持文件 | 5 | 0 | 5 个支持文件随资产迁入 archive |
| `data/archive/` 数据文件 | 0 | 73 | 主理、wechat、audience、A3、NEV-APEAL、FeedCoop、Gasgoo、官网配置、旧交付 raw |
| `data/archive/` 支持文件 | 0 | 5 | sync.py、audience EDA、Gasgoo fetch/plot、cpca_weekly README |
| `data/production/TP&MIX-ways/staging/` | 54 | 54 | 原状保留 |
| 登记数据集 | 16 | 16 | 未变更 |

完整资产级索引见 [data-archive.md](data-archive.md)；逐文件路径、大小、迁移前后哈希见 [data-archive-manifest.json](data-archive-manifest.json)。

## 3. 哈希核验

- **73 / 73** 个数据文件迁移前后 SHA-256 一致，**0** 个不一致。
- 78 个迁移文件全部存在于 archive，原 production 路径无残留。
- 5 个支持文件完成迁移后按任务要求修订了归档路径/历史状态说明，因此其文件哈希按设计变化，不计入“数据文件哈希一致率”。
- 校验字段摘要：`data_files_total=73`、`data_hash_match=73`、`data_hash_mismatch=0`、`missing=0`、`source_leftovers=0`、`data_hash_consistency=1.0`。
- 逐文件 `sha256_before`、`sha256_after` 和 `status` 见 manifest。

## 4. 依赖变更清单

### 应用与测试

- [apps/stores/store_dealer_profile.py](../../apps/stores/store_dealer_profile.py)：主理名册/在岗路径改为 `data/archive/`。
- [apps/stores/store_operation_observation.py](../../apps/stores/store_operation_observation.py)：主理在岗统计路径改为 `data/archive/`。
- [apps/stores/store_information_card.py](../../apps/stores/store_information_card.py)：主理来源通过 profile 常量读取 archive；历史冻结标识保留。
- [apps/market/voc_theme_analysis.py](../../apps/market/voc_theme_analysis.py)：微信群聊路径改为 `data/archive/wechat/`。
- [apps/nev_apeal/](../../apps/nev_apeal/) 的 verify / analyze / parse / explore 脚本：默认输入改为 `data/archive/research/nev_apeal/`。
- [tests/service/scripts/test_store_dealer_profile.py](../../tests/service/scripts/test_store_dealer_profile.py)：主理测试路径改为 archive，避免测试绕过归档位置。

### 研究脚本

- [workspace/research_scripts/competition_a3_flow.py](../../workspace/research_scripts/competition_a3_flow.py)：A3 读取路径改为 `data/archive/research/a3_flow/`。
- [workspace/research_scripts/cpca_weekly_early_signal.py](../../workspace/research_scripts/cpca_weekly_early_signal.py)：FeedCoop 默认输出目录改为 `data/archive/market/cpca_weekly/`，并标明不再作为活跃采集入口。

### 归档内支持文件

- [data/archive/wechat/sync.py](../../data/archive/wechat/sync.py)：更新历史说明与路径。
- [data/archive/research/audience/audience_evolution_eda.py](../../data/archive/research/audience/audience_evolution_eda.py)：仓库根解析、输入目录和文档路径改为 archive。
- [data/archive/market/gasgoo/fetch_gasgoo_data.py](../../data/archive/market/gasgoo/fetch_gasgoo_data.py)、[plot_top50_threshold.py](../../data/archive/market/gasgoo/plot_top50_threshold.py)：标注历史冻结支持脚本并更新路径说明。
- [data/archive/market/cpca_weekly/README.md](../../data/archive/market/cpca_weekly/README.md)：改为历史冻结目录说明。

### 契约、协议与文档

- [AGENTS.md](../../AGENTS.md)、[workspace/AGENTS.md](../../workspace/AGENTS.md)：新增 `data/archive/` 与 staging 发现范围边界。
- [data/README.md](../../data/README.md)：改写为 production / archive / staging 边界和数据索引。
- [data-governance.md](data-governance.md)、[external-relations.md](external-relations.md)、[dataset_operations.md](../数据获取/dataset_operations.md)、CPCA、门店、车型预售和通用分析文档：消除旧 production 历史路径引用。
- `.gitignore`：新增 `/data/archive/`。

## 5. 回归与运行核验

- `make verify`：**13 个目标全部通过**（`eval.ci`、`eval.core`、`pytest.scripts`、静态发布测试、门店画像测试、订单资产测试、门店/VOC 应用冒烟、Tableau 导出与 workspace 研究脚本冒烟）。
- 验证器将 `.gitignore` 和 `data-archive-manifest.json` 报为未分类元数据（no target）；不影响通过结果。
- 相关门店脚本测试通过：`test_store_dealer_profile.py`、`test_store_operation_observation.py`、`test_store_information_card.py`。
- `make data-validate`：16 个生产数据集全部 OK。
- 历史消费者可读性检查：主理名册、wechat Parquet、audience CSV、A3 CSV、NEV-APEAL SAV、FeedCoop JSON、Gasgoo CSV、官网配置 JSON、旧交付 raw 均可读取。
- 生产目录检查：`data/production/` 为 44 个数据文件；`wechat/`、`research/`、`market/gasgoo/`、`market/cpca_weekly/`、`archive/` 已从 production 消失；`TP&MIX-ways/staging/` 保持 54 个文件。
- 生产刷新入口检查：`Makefile`、`jobs/`、`data/updater/`、`dataset_registry.py` 中未发现指向 archive 的默认刷新入口。
- Git 检查：`data/production/` 与 `data/archive/` 的实际数据均被 `.gitignore` 忽略，未进入工作区 Git 状态。

## 6. 回滚方案

### 快速恢复（使用迁移前备份）

```bash
# 在仓库根目录执行；备份为本地忽略目录，不在 Git 中
tar -xzf .local/backups/data-archive-2026-12-16.tar.gz -C .

# 校验恢复后的 73 个数据文件哈希（对照 manifest 的 sha256_before）
.venv/bin/python - <<'PY'
import hashlib, json
from pathlib import Path
manifest = json.loads(Path("docs/architecture/data-archive-manifest.json").read_text())
for e in manifest["files"]:
    if e["kind"] != "data":
        continue
    p = Path(e["original_path"])
    assert p.is_file(), p
    assert hashlib.sha256(p.read_bytes()).hexdigest() == e["sha256_before"], p
print("restored data files: SHA-256 OK")
PY
```

恢复后，旧生产路径会重新出现；确认全部哈希一致后，再回滚本次 `refactor(data)` 代码/文档提交，最后将 `data/archive/` 作为只读副本保留或单独隔离。**不要在未确认哈希前删除 archive 副本。**

### 只回滚物理数据

按 [data-archive-manifest.json](data-archive-manifest.json) 的 `files` 条目，将 `archive_path` 移回 `original_path`；仅对 `kind=data` 的条目要求 `sha256_before == 当前归档文件哈希`。5 个支持文件已被路径修订，若要恢复到迁移前内容，使用上面的 tar 备份。

### 回滚边界

- 回滚物理数据不会自动回滚代码路径；两者必须同时回滚，否则会重新出现路径漂移。
- 回滚属于高风险操作，需单独授权；本次迁移只执行了迁移与校验，没有执行回滚。

## 7. 后续

- 归档索引、manifest 与迁移报告纳入版本化文档；archive 实际数据继续留在本机并被 Git 忽略。
- 本阶段未处理 staging 事务文件、历史订单重复副本，未移动 `store_info.csv` 和 SAIC 原始 Excel，未复制 CPCA/MIIT 外部数据。
