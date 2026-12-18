"""Schema ↔ docs drift guard.

守护 `knowledge/` 的机器可读契约与 `reference/*.md` 语义视图不漂移：
- 注册表中的每个 metric / derived / relation 都在 reference 文档中出现；
- reference 文档引用的仓库内路径真实存在，且不再引用已删除的 `scripts/` 目录；
- reference 文档都被 `knowledge/README.md` 索引；
- `vehicle_mapping.md` 的系列分组规则 / 代际分组关系 / 上市时间窗 / 电池容量四张视图
  与 `business_definition.json` 逐项一致（历史上 CM3/DM2 曾因漏登记长期缺行）。
"""

import json
import re
from pathlib import Path

import pytest

_PRJ = Path(__file__).resolve().parents[2]
_KNOWLEDGE = _PRJ / "knowledge"
_DOCS = {p.name: p for p in _KNOWLEDGE.glob("*/*.md")}
_METRICS = json.loads((_KNOWLEDGE / "metrics/metrics.json").read_text(encoding="utf-8"))
_METRIC_DOC = _DOCS["metric_definitions.md"]
_BUSINESS_DEF = json.loads((_KNOWLEDGE / "rules/business_definition.json").read_text(encoding="utf-8"))
_VEHICLE_DOC = _DOCS["vehicle_mapping.md"]

# `CM3 (precedence=4): product_name LIKE '%M3%' ...` —— 仅用于 series_group_logic 代码块。
_RULE_LINE = re.compile(
    r"^(?P<gen>[^\s(]+?)\s*\(precedence=(?P<priority>\d+)\)\s*:\s*(?P<condition>.+)$"
)


def _norm(text: str) -> str:
    """去掉空白并统一全角括号，避免「省份 TopK 占比」这类写法误判。"""
    return (
        re.sub(r"\s+", "", text)
        .replace("（", "(")
        .replace("）", ")")
        .replace("，", ",")
    )


def test_all_registry_metrics_documented():
    doc = _norm(_METRIC_DOC.read_text(encoding="utf-8"))
    missing = [name for name in _METRICS["metrics"] if _norm(name) not in doc]
    assert not missing, f"metrics.json 中的指标未写入 metric_definitions.md: {missing}"


def test_all_derived_and_relations_documented():
    doc = _norm(_METRIC_DOC.read_text(encoding="utf-8"))
    missing_derived = [
        name for name in _METRICS.get("derived_metrics", {}) if _norm(name) not in doc
    ]
    missing_relations = [
        name for name in _METRICS.get("metric_relations", {}) if _norm(name) not in doc
    ]
    assert not missing_derived, f"derived_metrics 未写入文档: {missing_derived}"
    assert not missing_relations, f"metric_relations 未写入文档: {missing_relations}"


def test_as_to_delivery_period_contract():
    """AS 至交付周期是自然日差，不是交付日零点与 AS 时刻的时间戳差。"""
    cfg = _METRICS["derived_metrics"]["AS 至交付周期"]
    assert cfg["field"] == "as_to_delivery_days"
    assert cfg["formula"] == "delivery_date.date() - real_as_offline_time.date()"
    assert cfg["unit"] == "day" and cfg["time_granularity"] == "date"
    assert cfg["grain"] == "vehicle"
    assert cfg["display_precision"] == 1
    assert cfg["missing_handling"] == "exclude_from_aggregation_and_disclose_separately"
    assert cfg["negative_handling"] == "flag_separately_and_review"
    assert cfg["join"] == {"dataset": "delivery_inventory", "on": "vin"}
    doc = _METRIC_DOC.read_text(encoding="utf-8")
    assert "as_to_delivery_days" in doc
    assert "delivery_date.date() - real_as_offline_time.date()" in doc


def test_reference_doc_paths_exist():
    """reference 文档中引用的脚本/代码路径必须存在；`scripts/` 已删除，出现即失败。"""
    # CI 不携带生产文件。按登记与 ATP 原始导出契约核对，避免拼错路径被忽略。
    from apps.pricing.atp_price_report import PRICE_DATA_CSV
    from data.contracts.dataset_registry import DATASETS

    inputs = {spec.path for spec in DATASETS} | {PRICE_DATA_CSV}
    token_re = re.compile(r"`([^`]+)`")
    problems: list[str] = []
    for md in sorted(_DOCS.values()):
        for token in token_re.findall(md.read_text(encoding="utf-8")):
            token = token.strip().rstrip("。，,；;）)")
            token = token.split("::")[0].split("#")[0]
            if not re.match(r"^(scripts|workspace|shared|dataset|data|knowledge|operators|apps)/", token):
                continue
            if any(ch in token for ch in "*{}"):
                continue  # glob / 占位符不检查
            if token.startswith("scripts/"):
                problems.append(f"{md.name}: 已删除的 scripts/ 路径 {token}")
            elif token.startswith("data/production/"):
                if _PRJ / token not in inputs:
                    problems.append(f"{md.name}: 未登记的生产输入 {token}")
            elif token.startswith(("workspace/", "shared/", "data/", "knowledge/", "operators/", "apps/")):
                if not (_PRJ / token).exists():
                    problems.append(f"{md.name}: 路径不存在 {token}")
    assert not problems, "reference 文档路径检查失败:\n" + "\n".join(problems)


def test_reference_docs_indexed():
    readme = (_KNOWLEDGE / "README.md").read_text(encoding="utf-8")
    missing = [md.name for md in sorted(_DOCS.values()) if md.name not in readme]
    assert not missing, f"knowledge/README.md 未索引 reference 文档: {missing}"


@pytest.mark.parametrize("name", ["metric_definitions.md", "business_glossary.md",
                                  "time_window_rules.md", "vehicle_mapping.md"])
def test_reference_doc_not_empty(name):
    assert (_DOCS[name]).stat().st_size > 0


# ---------------------------------------------------------------------------
# vehicle_mapping.md ↔ business_definition.json 的逐项对齐（代际 / 时间窗 / 电池）
# ---------------------------------------------------------------------------

def _vehicle_doc_text() -> str:
    return _VEHICLE_DOC.read_text(encoding="utf-8")


def _markdown_rows(width: int, first_cells: set[str]) -> dict[str, list[str]]:
    """抽取列数为 width、且首列命中 first_cells 的表格行，便于按 key 逐字段比对。"""
    rows: dict[str, list[str]] = {}
    for raw in _vehicle_doc_text().splitlines():
        line = raw.strip()
        if not line.startswith("|"):
            continue
        cells = [cell.strip() for cell in line.strip("|").split("|")]
        if len(cells) == width and cells[0] in first_cells:
            rows[cells[0]] = cells
    return rows


def _documented_series_group_rules() -> dict[str, tuple[int, str]]:
    """解析文档 `GEN (precedence=N): condition` 代码块，保留条件字面文本。"""
    rules: dict[str, tuple[int, str]] = {}
    for raw in _vehicle_doc_text().splitlines():
        match = _RULE_LINE.match(raw.strip())
        if match:
            rules[match.group("gen")] = (
                int(match.group("priority")),
                match.group("condition"),
            )
    return rules


def test_series_group_logic_matches_doc():
    """文档规则块必须逐一等于 business_definition.series_group_logic（含 priority 与条件字面）。"""
    documented = _documented_series_group_rules()
    expected = _BUSINESS_DEF["series_group_logic"]

    missing = sorted(set(expected) - set(documented))
    extra = sorted(set(documented) - set(expected))
    assert not missing and not extra, (
        f"vehicle_mapping.md 系列分组规则与 JSON 代际不一致: 缺 {missing}，多 {extra}"
    )

    mismatched = []
    for gen, rule in expected.items():
        if isinstance(rule, dict):
            priority = int(rule.get("priority", 0))
            condition = str(rule.get("condition", ""))
        else:  # 旧字符串格式 ⇒ priority=0
            priority, condition = 0, str(rule)
        if documented[gen] != (priority, condition):
            mismatched.append(
                f"{gen}: doc={documented[gen]} json=({priority}, {condition})"
            )
    assert not mismatched, "规则文本与 JSON 不一致:\n" + "\n".join(mismatched)


def test_model_series_mapping_matches_doc():
    """车系-系列分组关系必须等于 business_definition.model_series_mapping（含顺序）。"""
    normalized = _norm(_vehicle_doc_text())
    expected = {
        series: _norm(f"{series} → [{', '.join(generations)}]")
        for series, generations in _BUSINESS_DEF["model_series_mapping"].items()
    }
    missing = [line for line in expected.values() if line not in normalized]
    assert not missing, "vehicle_mapping.md 车系-分组关系缺失或不一致:\n" + "\n".join(missing)


def test_time_periods_table_matches_doc():
    """上市时间窗表必须覆盖 time_periods 全部代际，且日期逐项一致。

    文档用「—」表示该代际无预售期、用「待确认」表示上市日未定；
    JSON 缺 `start` 时必须写「—」；缺 `end` / `finish` 时允许待确认类占位。
    """
    periods = _BUSINESS_DEF["time_periods"]
    rows = _markdown_rows(4, set(periods))

    missing = sorted(set(periods) - set(rows))
    assert not missing, f"vehicle_mapping.md 上市时间窗表缺代际: {missing}"

    problems = []
    for gen, period in periods.items():
        cells = rows[gen]  # [代际, 预售开始, 上市日, 预计成熟]
        if "start" in period:
            if cells[1] != period["start"]:
                problems.append(f"{gen} 预售开始: doc={cells[1]} json={period['start']}")
        elif cells[1] != "—":
            problems.append(f"{gen} 无预售开始，doc 应写「—」而非 {cells[1]}")
        if "end" in period and cells[2] != period["end"]:
            problems.append(f"{gen} 上市日: doc={cells[2]} json={period['end']}")
        if "finish" in period and cells[3] != period["finish"]:
            problems.append(f"{gen} 预计成熟: doc={cells[3]} json={period['finish']}")
    assert not problems, "上市时间窗与 JSON 不一致:\n" + "\n".join(problems)


def test_battery_capacity_logic_matches_doc():
    """电池容量表必须等于 business_definition.battery_capacity_logic（规则字面一致）。"""
    rules = _BUSINESS_DEF["battery_capacity_logic"]
    rows = _markdown_rows(2, set(rules))

    missing = sorted(set(rules) - set(rows))
    assert not missing, f"vehicle_mapping.md 电池容量表缺行: {missing}"

    mismatched = [
        f"{key}: doc={rows[key][1]} json={condition}"
        for key, condition in rules.items()
        if rows[key][1] != str(condition)
    ]
    assert not mismatched, "电池容量规则与 JSON 不一致:\n" + "\n".join(mismatched)


# ---------------------------------------------------------------------------
# generation_terminology_mapping（业务术语别名）的治理约束
# ---------------------------------------------------------------------------

def _terminology() -> dict[str, list[str]]:
    return _BUSINESS_DEF.get("generation_terminology_mapping") or {}


def test_terminology_keys_are_registered_generations():
    """术语映射的键必须是 series_group_logic 已登记的代际，且必须有 time_periods。"""
    expected = set(_BUSINESS_DEF["series_group_logic"])
    periods = set(_BUSINESS_DEF["time_periods"])
    bad = sorted(
        f"{gen}（series_group_logic 未登记）" if gen not in expected
        else f"{gen}（缺 time_periods）"
        for gen in _terminology()
        if gen not in expected or gen not in periods
    )
    assert not bad, "业务术语映射的键非法: " + "、".join(bad)


def test_terminology_no_conflict_after_normalization():
    """术语归一化（去空白 + 忽略大小写）后不得指向多个代际。"""
    seen: dict[str, str] = {}
    conflicts = []
    for gen, names in _terminology().items():
        for name in names:
            key = _norm(str(name)).upper()
            assert key, f"{gen} 存在空术语"
            if key in seen and seen[key] != gen:
                conflicts.append(f"{name}: {seen[key]} vs {gen}")
            seen[key] = gen
    assert not conflicts, "业务术语冲突:\n" + "\n".join(conflicts)


def test_terminology_matches_docs():
    """vehicle_mapping.md / business_glossary.md 必须登记 JSON 中的每个代际与主术语。"""
    vehicles = _norm(_vehicle_doc_text())
    glossary = _norm(_DOCS["business_glossary.md"].read_text(encoding="utf-8"))
    problems = []
    for gen, names in _terminology().items():
        primary = names[0]
        row = _norm(f"{gen} | {primary}")
        if row not in vehicles:
            problems.append(f"vehicle_mapping.md 缺「{row}」")
        if _norm(primary) not in glossary:
            problems.append(f"business_glossary.md 缺术语「{primary}」")
    assert not problems, "业务术语文档与 JSON 不一致:\n" + "\n".join(problems)


def test_product_route_terminology_matches_docs_and_registered_groups():
    """路线别名必须绑定合法车系/代际/动力，并与车辆映射表同步。"""
    routes = _BUSINESS_DEF.get("product_route_terminology_mapping") or {}
    rows = _markdown_rows(4, set(routes))
    missing = sorted(set(routes) - set(rows))
    assert not missing, f"vehicle_mapping.md 缺产品路线别名: {missing}"

    families = _BUSINESS_DEF["model_series_mapping"]
    generations = _BUSINESS_DEF["series_group_logic"]
    periods = _BUSINESS_DEF["time_periods"]
    generation_aliases = {
        _norm(str(name)).upper(): gen
        for gen, names in (_BUSINESS_DEF.get("generation_terminology_mapping") or {}).items()
        for name in (names if isinstance(names, list) else [names])
    }
    seen: dict[str, str] = {}
    problems = []
    for alias, selector in routes.items():
        series, generation, power_type = (
            selector.get("series"), selector.get("generation"), selector.get("power_type")
        )
        if series not in families or generation not in generations:
            problems.append(f"{alias}: series / generation 未登记")
        elif generation not in families[series]:
            problems.append(f"{alias}: {generation} 不属于 {series}")
        if generation not in periods:
            problems.append(f"{alias}: {generation} 缺 time_periods")
        if power_type not in {"纯电", "增程"}:
            problems.append(f"{alias}: 动力类型无效 {power_type}")
        normalized = _norm(alias).upper()
        mapped_generation = generation_aliases.get(normalized)
        if mapped_generation is not None and mapped_generation != generation:
            problems.append(
                f"{alias}: 代际别名映射到 {mapped_generation}，路线映射到 {generation}"
            )
        if series == "LS6" and mapped_generation is not None:
            problems.append(f"{alias}: LS6 路线别名必须保留动力条件，不能登记为纯代际别名")
        if normalized in seen:
            problems.append(f"{alias}: 与 {seen[normalized]} 归一化后冲突")
        seen[normalized] = alias

        cells = rows.get(alias, [])
        if cells and cells[1:] != [series, generation, power_type]:
            problems.append(
                f"{alias}: doc={cells[1:]} json={[series, generation, power_type]}"
            )

    glossary = _norm(_DOCS["business_glossary.md"].read_text(encoding="utf-8"))
    missing_glossary = [alias for alias in routes if _norm(alias) not in glossary]
    if missing_glossary:
        problems.append(f"business_glossary.md 缺路线术语: {missing_glossary}")
    assert not problems, "产品路线别名定义错误或文档未同步:\n" + "\n".join(problems)
