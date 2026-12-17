"""Turn a validated Result Contract into a project-owned data chart.

This adapter is the only bridge between business result contracts and the
diagram primitives. It consumes rows already present in the Result Contract
and never opens Parquet, CSV, or any other business data source.

Supported chart types are ``ranked_bar``, ``trend_line``, and
``diverging_bar``. The chart layer **never fills missing values to zero**:
the default and only supported missing-series policy is ``error``. A sparse
category × series matrix is rejected; an operator must emit explicit zero
rows only when its business semantics prove those rows are real zeroes.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any, Optional

from support.diagram.diverging_bar import (
    render as render_diverging_bar_html,
    render_svg as render_diverging_bar_svg,
)
from support.diagram.ranked_bar import (
    render as render_ranked_bar_html,
    render_svg as render_ranked_bar_svg,
)
from support.diagram.renderers.bar import bar_slug
from support.diagram.renderers.diverging import KIND_LABEL, diverging_slug
from support.diagram.renderers.trend import trend_slug
from support.diagram.raster import RasterError, rasterize_html
from support.diagram.schemas import (
    CHART_TYPE_DIVERGING_BAR,
    CHART_TYPE_RANKED_BAR,
    CHART_TYPE_TREND_LINE,
    DIVERGING_SORT_ORDERS,
    DIVERGING_VALUE_KINDS,
    TREND_GRANULARITIES,
    DivergingBarChart,
    DivergingBarValidationError,
    RankedBarChart,
    RankedBarSeries,
    RankedBarValidationError,
    TrendLineChart,
    TrendLinePoint,
    TrendLineValidationError,
    parse_trend_period,
)
from support.diagram.trend_line import (
    render as render_trend_line_html,
    render_svg as render_trend_line_svg,
)

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUTPUT_ROOT = ROOT / "workspace/outputs/charts"
CHART_TYPES = ("ranked_bar", "trend_line", "diverging_bar")
FIELD_LABELS = {
    "model": "车型",
    "brand": "品牌",
    "fuel_type": "动力类型",
    "region": "区域",
    "province": "省份",
    "city": "城市",
    "price_band": "价格带",
    "segment": "细分市场",
    "date_month": "月份",
    "yoy_pct": "同比变化",
    "mom_pct": "环比变化",
    "yoy_pp": "同比变化",
    "mom_pp": "环比变化",
}
VALUE_FIELD_TITLES = {
    "sales": "销量",
    "penetration": "渗透率",
    "orders": "订单",
    "price": "价格",
}
VALUE_FIELD_LABELS = {
    "sales": "销量（辆）",
    "penetration": "渗透率",
    "orders": "订单量",
    "price": "价格",
}
DATASET_DISPLAY = {"tp_and_mix_ways": "TP&MIX-ways"}


class ContractAdapterError(ValueError):
    """A client-facing contract error with a stable code."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def unwrap_result_contract(document: Any) -> dict:
    """Return the operator Result Contract and require both status layers."""
    if not isinstance(document, dict):
        raise ContractAdapterError("INVALID_CONTRACT", "contract must be a JSON object")
    if "summary_json" in document:
        outer = document.get("status")
        inner = document.get("summary_json")
        if outer not in {"ok", "success"} or not isinstance(inner, dict):
            raise ContractAdapterError("CONTRACT_NOT_SUCCESS", "job wrapper is not successful")
        if inner.get("status") != "success":
            raise ContractAdapterError("CONTRACT_NOT_SUCCESS", "inner Result Contract is not successful")
        contract = inner
    else:
        if document.get("status") != "success":
            raise ContractAdapterError("CONTRACT_NOT_SUCCESS", "Result Contract is not successful")
        contract = document
    if not isinstance(contract.get("scope"), dict) or not isinstance(contract.get("result"), dict):
        raise ContractAdapterError("INVALID_CONTRACT", "Result Contract needs scope and result objects")
    return contract


def _table(contract: dict, category_field: str, value_field: str, series_field: Optional[str]) -> list[dict]:
    tables = contract["result"].get("tables") or []
    if not isinstance(tables, list):
        raise ContractAdapterError("INVALID_CONTRACT", "result.tables must be a list")
    required = {category_field, value_field} | ({series_field} if series_field else set())
    for table in tables:
        if not isinstance(table, dict):
            continue
        columns = set(table.get("columns") or [])
        rows = table.get("rows")
        if required <= columns and isinstance(rows, list):
            return rows
    raise ContractAdapterError(
        "CONTRACT_FIELDS_MISSING",
        f"no result table contains fields {sorted(required)}",
    )


def _scope_note(contract: dict, top_n: Optional[int] = None, other_count: int = 0) -> str:
    scope = contract.get("scope", {})
    source = scope.get("data_source") or {}
    dataset = source.get("dataset") or "unknown dataset"
    display = DATASET_DISPLAY.get(dataset, dataset)
    table = source.get("table") or ""
    built = source.get("registry_build_timestamp") or ""
    tw = scope.get("time_window") or {}
    start, end = tw.get("start_month"), tw.get("end_month")
    period = f"{start} 至 {end}" if end and start != end else (start or end or "未知期间")
    metric = scope.get("metric_definition") or "未提供指标定义"
    filters = scope.get("filters") or {}
    filter_text = "、".join(f"{key}={value}" for key, value in filters.items() if value not in (None, ""))
    pieces = [f"数据来源：{display}", metric, period]
    if filter_text:
        pieces.append(f"筛选：{filter_text}")
    if table:
        pieces.append(f"来源表：{table}")
    if built:
        pieces.append(f"构建：{built}")
    note = " ｜ ".join(pieces)
    if top_n is not None and other_count:
        note += f" ｜ 用户指定 Top {top_n}；其余 {other_count} 项合并为其他"
    return note


def _contract_number(raw: Any, where: str) -> float:
    if raw is None:
        raise ContractAdapterError("MISSING_VALUE", f"{where} is null or missing")
    if isinstance(raw, bool) or not isinstance(raw, (int, float)):
        raise ContractAdapterError("INVALID_VALUE", f"{where} must be a finite number, got {raw!r}")
    value = float(raw)
    if not math.isfinite(value):
        raise ContractAdapterError("INVALID_VALUE", f"{where} must be finite, got {raw!r}")
    return value


def _reject_removed_zero_fill(missing_series: str) -> None:
    if missing_series == "zero-with-note":
        raise ContractAdapterError(
            "MISSING_SERIES_POLICY_REMOVED",
            "missing_series='zero-with-note' is deprecated and no longer supported: "
            "the chart layer never fills absent category × series cells. Use "
            "missing_series='error' and have the Operator emit explicit zero rows "
            "only where zero is a proven business fact.",
        )
    if missing_series != "error":
        raise ContractAdapterError(
            "INVALID_PARAMETER",
            "missing_series must be 'error'; zero-with-note was removed and returns this error",
        )


def _value_label(value_field: str, supplied: Optional[str]) -> str:
    if supplied is not None:
        return supplied
    return VALUE_FIELD_LABELS.get(value_field, FIELD_LABELS.get(value_field, value_field))


def _build_ranked_bar_from_contract(
    document: Any,
    *,
    category_field: Optional[str],
    value_field: str,
    series_field: Optional[str],
    top_n: Optional[int],
    title: Optional[str],
    subtitle: Optional[str],
    source_note: Optional[str],
    value_label: Optional[str],
    value_suffix: str,
    category_label: Optional[str],
    highlight: str,
    other_label: Optional[str],
    decimals: Optional[int],
) -> tuple[RankedBarChart, dict]:
    if not category_field:
        raise ContractAdapterError("INVALID_PARAMETER", "ranked_bar requires category_field")
    if top_n is not None and top_n < 1:
        raise ContractAdapterError("INVALID_PARAMETER", "top_n must be a positive integer")
    if highlight not in {"first", "none"}:
        raise ContractAdapterError("INVALID_PARAMETER", "highlight must be first or none")
    contract = unwrap_result_contract(document)
    if series_field in {category_field, value_field}:
        raise ContractAdapterError("INVALID_PARAMETER", "series_field must differ from category/value fields")
    rows = _table(contract, category_field, value_field, series_field)
    if not rows:
        raise ContractAdapterError("INVALID_CONTRACT", "result table has no rows")

    grouped: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    category_order: list[str] = []
    series_order: list[str] = []
    for i, row in enumerate(rows):
        if not isinstance(row, dict):
            raise ContractAdapterError("INVALID_ROW", f"table row {i} is not an object")
        if category_field not in row or value_field not in row or (series_field and series_field not in row):
            raise ContractAdapterError("CONTRACT_FIELDS_MISSING", f"table row {i} lacks a requested field")
        category = row.get(category_field)
        series_name = row.get(series_field) if series_field else ""
        raw_value = row.get(value_field)
        if category is None or str(category).strip() == "":
            raise ContractAdapterError("MISSING_VALUE", f"table row {i} has no {category_field}")
        if series_field and (series_name is None or str(series_name).strip() == ""):
            raise ContractAdapterError("MISSING_VALUE", f"table row {i} has no {series_field}")
        value = _contract_number(raw_value, f"table row {i} {value_field}")
        if value < 0:
            raise ContractAdapterError("INVALID_VALUE", f"table row {i} has negative {value_field}")
        category = str(category).strip()
        series_name = str(series_name).strip() if series_field else value_field
        if category not in category_order:
            category_order.append(category)
        if series_name not in series_order:
            series_order.append(series_name)
        grouped[category][series_name] += value

    # The series universe is deliberately observed, never a hard-coded list;
    # unknown labels remain their own series.
    if not series_order:
        series_order = [value_field]

    # Missing cells are always rejected. A real zero row is a different fact:
    # it was observed, included in `grouped`, and never synthesized here.
    missing_cells = [
        (category, series_name)
        for category in category_order
        for series_name in series_order
        if series_name not in grouped[category]
    ]
    if missing_cells:
        sample = "、".join(f"{c}×{s}" for c, s in missing_cells[:5])
        raise ContractAdapterError(
            "MISSING_SERIES_VALUE",
            f"{len(missing_cells)} category×series cells are absent ({sample}). "
            "Chart layer does not zero-fill; use missing_series='error' and have "
            "the Operator emit explicit zero records only if zero is proven.",
        )

    totals = {category: sum(grouped[category].values()) for category in category_order}
    first_seen = {category: i for i, category in enumerate(category_order)}
    ranked = sorted(category_order, key=lambda c: (-totals[c], first_seen[c]))
    other_count = 0
    if top_n is not None and top_n < len(ranked):
        kept = ranked[:top_n]
        rest = ranked[top_n:]
        other_count = len(rest)
        other_name = other_label or f"其他 {other_count}{' 款' if category_field == 'model' else ' 项'}"
        packed = {name: sum(grouped[c][name] for c in rest) for name in series_order}
        totals[other_name] = sum(packed.values())
        grouped[other_name] = packed
        ranked = kept + [other_name]

    categories = ranked
    series = [RankedBarSeries(name=name, values=[grouped[c][name] for c in categories]) for name in series_order]
    explicit_zero_cells = sum(
        value == 0 for item in series for value in item.values
    )
    scope = contract["scope"]
    time_window = scope.get("time_window") or {}
    month = time_window.get("start_month") or time_window.get("end_month") or ""
    filters = scope.get("filters") or {}
    subject = filters.get("brand") or filters.get("model") or filters.get("region") or ""
    default_title = f"{subject} {month} 销量构成".strip() if (subject or month) else "销量构成"
    label_from_field = FIELD_LABELS.get(category_field, category_field.replace("_", " "))
    series_label = FIELD_LABELS.get(series_field, series_field.replace("_", " ")) if series_field else ""
    default_subtitle = f"按 {label_from_field} 合计降序"
    if series_field:
        default_subtitle += f"；按 {series_label} 堆叠"
    computed_note = source_note if source_note else _scope_note(contract, top_n, other_count)
    chart = RankedBarChart(
        categories=categories,
        series=series,
        title=title or default_title,
        subtitle=subtitle or default_subtitle,
        source_note=computed_note,
        value_suffix=value_suffix,
        value_label=_value_label(value_field, value_label),
        category_label=category_label or FIELD_LABELS.get(category_field, category_field),
        decimals=0 if decimals is None else int(decimals),
        highlight_category=(categories[0] if categories and highlight == "first" else ""),
    ).validate()
    adapter_scope = {
        "adapter": "support.diagram.contract_chart",
        "chart_type": chart.chart_type,
        "source_contract": "summary_json" in document if isinstance(document, dict) else False,
        "source_scope": scope,
        "input_rows": len(rows),
        "output_categories": len(categories),
        "series": series_order,
        "top_n": top_n,
        "other_categories": other_count,
        "missing_series_policy": "error",
        "zero_filled_cells": 0,
        "explicit_zero_cells": explicit_zero_cells,
        "value_field": value_field,
        "category_field": category_field,
        "series_field": series_field,
        "totals_by_series": {item.name: sum(item.values) for item in series},
        "category_totals": {category: totals[category] for category in categories},
        "grand_total": sum(totals[category] for category in categories),
        "top_category": categories[0] if categories else None,
        "artifact_columns": [category_field, *series_order, "合计"],
    }
    return chart, adapter_scope


def _build_trend_line_from_contract(
    document: Any,
    *,
    time_field: Optional[str],
    value_field: str,
    granularity: Optional[str],
    title: Optional[str],
    subtitle: Optional[str],
    source_note: Optional[str],
    value_label: Optional[str],
    value_suffix: str,
    category_label: Optional[str] = None,
    decimals: Optional[int],
) -> tuple[TrendLineChart, dict]:
    if not time_field:
        raise ContractAdapterError(
            "INVALID_PARAMETER", "trend_line requires --time-field (for example date_month)"
        )
    if not granularity:
        raise ContractAdapterError(
            "INVALID_PARAMETER", "trend_line requires --granularity (date or month)"
        )
    if granularity not in TREND_GRANULARITIES:
        raise ContractAdapterError(
            "INVALID_PARAMETER", f"granularity must be one of {TREND_GRANULARITIES}"
        )
    contract = unwrap_result_contract(document)
    rows = _table(contract, time_field, value_field, None)
    if not rows:
        raise ContractAdapterError("INVALID_CONTRACT", "result table has no rows")

    entries: list[tuple[int, str, float]] = []
    for i, row in enumerate(rows):
        if not isinstance(row, dict):
            raise ContractAdapterError("INVALID_ROW", f"table row {i} is not an object")
        if time_field not in row or value_field not in row:
            raise ContractAdapterError("CONTRACT_FIELDS_MISSING", f"table row {i} lacks a requested field")
        raw_period = row.get(time_field)
        try:
            period, key = parse_trend_period(raw_period, granularity)
        except TrendLineValidationError as exc:
            raise ContractAdapterError("INVALID_TIME", f"table row {i}: {exc}") from exc
        value = _contract_number(row.get(value_field), f"table row {i} {value_field}")
        entries.append((key, period, value))

    entries.sort(key=lambda item: item[0])
    for left, right in zip(entries, entries[1:]):
        if left[0] == right[0]:
            raise ContractAdapterError(
                "DUPLICATE_TIME",
                f"time point {right[1]!r} appears more than once; trend_line is a "
                "single-series chart and will not sum duplicate periods",
            )

    scope = contract["scope"]
    time_window = scope.get("time_window") or {}
    start_month, end_month = time_window.get("start_month"), time_window.get("end_month")
    filters = scope.get("filters") or {}
    subject = filters.get("brand") or filters.get("model") or filters.get("region") or ""
    metric_word = VALUE_FIELD_TITLES.get(value_field, value_field.replace("_", " "))
    default_title = " ".join(part for part in [subject, f"{metric_word}趋势"] if part)
    default_subtitle = (
        f"按真实时间轴（{'月份' if granularity == 'month' else '日期'}）；"
        "缺期断开，不补零、不插值"
    )
    if not (start_month or end_month):
        start_month, end_month = entries[0][1], entries[-1][1]
    time_label = category_label or ("月份" if granularity == "month" else "日期")
    y_label = value_label if value_label is not None else metric_word
    chart = TrendLineChart(
        points=[TrendLinePoint(period=period, value=value) for _, period, value in entries],
        granularity=granularity,
        title=title or default_title,
        subtitle=subtitle or default_subtitle,
        x_label=time_label,
        y_label=y_label,
        source_note=source_note if source_note else _scope_note(contract),
        value_suffix=value_suffix,
        decimals=0 if decimals is None else int(decimals),
    ).validate()
    gaps = chart.missing_gaps()
    adapter_scope = {
        "adapter": "support.diagram.contract_chart",
        "chart_type": chart.chart_type,
        "source_contract": "summary_json" in document if isinstance(document, dict) else False,
        "source_scope": scope,
        "input_rows": len(rows),
        "time_field": time_field,
        "value_field": value_field,
        "granularity": chart.granularity,
        "point_count": len(chart.points),
        "start": chart.points[0].period,
        "end": chart.points[-1].period,
        "gap_spans": len(gaps),
        "missing_period_count": sum(gap["count"] for gap in gaps),
        "missing_periods": gaps,
        "value_range": {
            "min": chart.value_bounds()[0],
            "max": chart.value_bounds()[1],
        },
    }
    return chart, adapter_scope


def _build_diverging_bar_from_contract(
    document: Any,
    *,
    category_field: Optional[str],
    value_field: str,
    value_kind: Optional[str],
    sort_order: str,
    title: Optional[str],
    subtitle: Optional[str],
    source_note: Optional[str],
    value_label: Optional[str],
    value_suffix: str,
    category_label: Optional[str],
    decimals: Optional[int],
) -> tuple[DivergingBarChart, dict]:
    if not category_field:
        raise ContractAdapterError("INVALID_PARAMETER", "diverging_bar requires category_field")
    if value_kind not in DIVERGING_VALUE_KINDS:
        raise ContractAdapterError(
            "INVALID_PARAMETER",
            "diverging_bar requires an explicit --value-kind of "
            f"{DIVERGING_VALUE_KINDS}; the adapter never converts a metric's unit",
        )
    if sort_order not in DIVERGING_SORT_ORDERS:
        raise ContractAdapterError(
            "INVALID_PARAMETER", f"sort_order must be one of {DIVERGING_SORT_ORDERS}"
        )
    contract = unwrap_result_contract(document)
    rows = _table(contract, category_field, value_field, None)
    if not rows:
        raise ContractAdapterError("INVALID_CONTRACT", "result table has no rows")

    seen: set[str] = set()
    categories: list[str] = []
    values: list[float] = []
    for i, row in enumerate(rows):
        if not isinstance(row, dict):
            raise ContractAdapterError("INVALID_ROW", f"table row {i} is not an object")
        if category_field not in row or value_field not in row:
            raise ContractAdapterError("CONTRACT_FIELDS_MISSING", f"table row {i} lacks a requested field")
        category = row.get(category_field)
        if category is None or str(category).strip() == "":
            raise ContractAdapterError("MISSING_VALUE", f"table row {i} has no {category_field}")
        category = str(category).strip()
        if category in seen:
            raise ContractAdapterError(
                "DUPLICATE_CATEGORY", f"category {category!r} appears more than once"
            )
        seen.add(category)
        categories.append(category)
        values.append(_contract_number(row.get(value_field), f"table row {i} {value_field}"))

    scope = contract["scope"]
    filters = scope.get("filters") or {}
    subject = filters.get("brand") or filters.get("model") or filters.get("region") or ""
    default_label = VALUE_FIELD_TITLES.get(value_field, value_field)
    default_title = " ".join(part for part in [subject, f"{default_label}变化"] if part)
    chart_label = value_label if value_label is not None else FIELD_LABELS.get(
        value_field, default_label
    )
    default_subtitle = f"{KIND_LABEL[value_kind]}；按数值排序，所有柱共用零基准线"
    chart = DivergingBarChart(
        categories=categories,
        values=values,
        value_kind=value_kind,
        title=title or default_title,
        subtitle=subtitle or default_subtitle,
        source_note=source_note if source_note else _scope_note(contract),
        value_suffix=value_suffix,
        value_label=chart_label,
        category_label=category_label or FIELD_LABELS.get(category_field, category_field),
        sort_order=sort_order,
        decimals=1 if decimals is None else int(decimals),
    ).validate()
    counts = chart.sign_counts()
    adapter_scope = {
        "adapter": "support.diagram.contract_chart",
        "chart_type": chart.chart_type,
        "source_contract": "summary_json" in document if isinstance(document, dict) else False,
        "source_scope": scope,
        "input_rows": len(rows),
        "category_field": category_field,
        "value_field": value_field,
        "value_kind": chart.value_kind,
        "value_suffix": chart.display_suffix(),
        "sort_order": chart.sort_order,
        "category_count": len(chart.categories),
        "positive_count": counts["positive"],
        "negative_count": counts["negative"],
        "zero_count": counts["zero"],
        "value_range": {
            "min": min(chart.values),
            "max": max(chart.values),
        },
        "categories": list(chart.categories),
    }
    return chart, adapter_scope


def build_chart_from_contract(
    document: Any,
    *,
    chart_type: str = "ranked_bar",
    category_field: Optional[str] = None,
    value_field: str = "sales",
    series_field: Optional[str] = None,
    top_n: Optional[int] = None,
    missing_series: str = "error",
    title: Optional[str] = None,
    subtitle: Optional[str] = None,
    source_note: Optional[str] = None,
    value_label: Optional[str] = None,
    value_suffix: str = "",
    category_label: Optional[str] = None,
    highlight: str = "first",
    other_label: Optional[str] = None,
    time_field: Optional[str] = None,
    granularity: Optional[str] = None,
    value_kind: Optional[str] = None,
    sort_order: str = "descending",
    decimals: Optional[int] = None,
) -> tuple[Any, dict]:
    """Build and validate a chart from a Result Contract.

    Returns ``(chart, adapter_scope)``. No fact is read outside ``document``.
    ``ranked_bar`` remains the default for compatibility. ``trend_line`` and
    ``diverging_bar`` require their explicit parameters. Missing values are
    always rejected as ``MISSING_SERIES_VALUE``.
    """
    if chart_type not in CHART_TYPES:
        raise ContractAdapterError(
            "INVALID_PARAMETER", f"chart_type must be one of {CHART_TYPES}"
        )
    _reject_removed_zero_fill(missing_series)

    if chart_type == "ranked_bar":
        if time_field is not None or granularity is not None or value_kind is not None:
            raise ContractAdapterError(
                "INVALID_PARAMETER", "time_field/granularity/value_kind are not valid for ranked_bar"
            )
        return _build_ranked_bar_from_contract(
            document,
            category_field=category_field,
            value_field=value_field,
            series_field=series_field,
            top_n=top_n,
            title=title,
            subtitle=subtitle,
            source_note=source_note,
            value_label=value_label,
            value_suffix=value_suffix,
            category_label=category_label,
            highlight=highlight,
            other_label=other_label,
            decimals=decimals,
        )
    if chart_type == "trend_line":
        if series_field is not None or top_n is not None or other_label is not None or value_kind is not None:
            raise ContractAdapterError(
                "INVALID_PARAMETER",
                "trend_line is single-series: series_field/top_n/other_label/value_kind are not valid",
            )
        return _build_trend_line_from_contract(
            document,
            time_field=time_field or category_field,
            value_field=value_field,
            granularity=granularity,
            title=title,
            subtitle=subtitle,
            source_note=source_note,
            value_label=value_label,
            value_suffix=value_suffix,
            category_label=category_label,
            decimals=decimals,
        )
    if series_field is not None or top_n is not None or other_label is not None:
        raise ContractAdapterError(
            "INVALID_PARAMETER", "diverging_bar is single-series: series_field/top_n/other_label are not valid"
        )
    if time_field is not None or granularity is not None:
        raise ContractAdapterError(
            "INVALID_PARAMETER", "time_field/granularity are not valid for diverging_bar"
        )
    return _build_diverging_bar_from_contract(
        document,
        category_field=category_field,
        value_field=value_field,
        value_kind=value_kind,
        sort_order=sort_order,
        title=title,
        subtitle=subtitle,
        source_note=source_note,
        value_label=value_label,
        value_suffix=value_suffix,
        category_label=category_label,
        decimals=decimals,
    )


def _to_contract(chart: Any, adapter_scope: dict, artifacts: Optional[dict] = None) -> dict:
    return {
        "schema_version": "mashang.diagram.contract-chart.v1",
        "status": "success",
        "capability": "support.diagram",
        "chart_type": chart.chart_type,
        "scope": adapter_scope,
        "result": chart.to_dict(),
        "artifacts": artifacts or {},
        "errors": [],
    }


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="Result Contract → Ranked Bar / Trend Line / Diverging Bar (no business data reads)"
    )
    p.add_argument("--chart-type", choices=list(CHART_TYPES), default="ranked_bar")
    p.add_argument("--contract", required=True, help="Result Contract JSON or jobs.cli JSON wrapper")
    p.add_argument("--category-field", default=None, help="column for bar categories (ranked/diverging)")
    p.add_argument("--value-field", default="sales", help="numeric field (default sales)")
    p.add_argument("--series-field", default=None, help="optional series column for stacked ranked bars")
    p.add_argument("--top-n", type=int, default=None,
                   help="ranked_bar only, explicit: aggregate the tail into an 'other' category")
    p.add_argument("--other-label", default=None)
    p.add_argument("--missing-series", choices=["error", "zero-with-note"], default="error",
                   help="error is the only supported policy; zero-with-note is deprecated and fails")
    p.add_argument("--time-field", default=None, help="trend_line: column with period/date values")
    p.add_argument("--granularity", choices=list(TREND_GRANULARITIES), default=None,
                   help="trend_line: required explicit date/month granularity")
    p.add_argument("--value-kind", choices=list(DIVERGING_VALUE_KINDS), default=None,
                   help="diverging_bar: required explicit metric kind; never inferred or converted")
    p.add_argument("--sort-order", choices=list(DIVERGING_SORT_ORDERS), default="descending")
    p.add_argument("--decimals", type=int, default=None)
    p.add_argument("--title", default=None)
    p.add_argument("--subtitle", default=None)
    p.add_argument("--source-note", default=None)
    p.add_argument("--value-label", default=None)
    p.add_argument("--value-suffix", default="")
    p.add_argument("--category-label", default=None)
    p.add_argument("--highlight", choices=["first", "none"], default="first")
    p.add_argument("--format", choices=["html", "svg", "json"], default="html")
    p.add_argument("--output", default=None)
    p.add_argument("--png", default=None, help="also rasterize the HTML to this PNG path with the fixed runtime")
    p.add_argument("--png-scale", type=int, default=2)
    p.add_argument("--output-root", type=Path, default=DEFAULT_OUTPUT_ROOT)
    return p


def _render_chart(chart: Any, output_format: str) -> tuple[str, str]:
    if isinstance(chart, RankedBarChart):
        if output_format == "html":
            return render_ranked_bar_html(chart), ".html"
        return render_ranked_bar_svg(chart), ".svg"
    if isinstance(chart, TrendLineChart):
        if output_format == "html":
            return render_trend_line_html(chart), ".html"
        return render_trend_line_svg(chart), ".svg"
    if isinstance(chart, DivergingBarChart):
        if output_format == "html":
            return render_diverging_bar_html(chart), ".html"
        return render_diverging_bar_svg(chart), ".svg"
    raise ContractAdapterError("INVALID_CHART", f"unsupported chart class {type(chart).__name__}")


def _chart_slug(chart: Any) -> str:
    if isinstance(chart, RankedBarChart):
        return bar_slug(chart)
    if isinstance(chart, TrendLineChart):
        return trend_slug(chart)
    if isinstance(chart, DivergingBarChart):
        return diverging_slug(chart)
    raise ContractAdapterError("INVALID_CHART", f"unsupported chart class {type(chart).__name__}")


def main(argv: Optional[list[str]] = None) -> int:
    args = _parser().parse_args(argv)
    try:
        document = json.loads(Path(args.contract).read_text(encoding="utf-8"))
        chart, adapter_scope = build_chart_from_contract(
            document,
            chart_type=args.chart_type,
            category_field=args.category_field,
            value_field=args.value_field,
            series_field=args.series_field,
            top_n=args.top_n,
            missing_series=args.missing_series,
            title=args.title,
            subtitle=args.subtitle,
            source_note=args.source_note,
            value_label=args.value_label,
            value_suffix=args.value_suffix,
            category_label=args.category_label,
            highlight=args.highlight,
            other_label=args.other_label,
            time_field=args.time_field,
            granularity=args.granularity,
            value_kind=args.value_kind,
            sort_order=args.sort_order,
            decimals=args.decimals,
        )
    except (
        ContractAdapterError,
        RankedBarValidationError,
        TrendLineValidationError,
        DivergingBarValidationError,
        json.JSONDecodeError,
        OSError,
    ) as exc:
        code = getattr(exc, "code", "INVALID_CHART")
        message = getattr(exc, "message", str(exc))
        print(json.dumps({"status": "error", "errors": [{"code": code, "message": message}]}, ensure_ascii=False))
        return 1

    artifacts: dict[str, str] = {}
    if args.format == "json":
        print(json.dumps(_to_contract(chart, adapter_scope, artifacts), ensure_ascii=False, indent=2))
        return 0
    if args.png and args.format != "html":
        print(json.dumps({"status": "error", "errors": [{"code": "INVALID_PARAMETER", "message": "--png requires --format html"}]}, ensure_ascii=False))
        return 1
    try:
        content, extension = _render_chart(chart, args.format)
    except ContractAdapterError as exc:
        print(json.dumps({"status": "error", "errors": [{"code": exc.code, "message": exc.message}]}, ensure_ascii=False))
        return 1
    output = Path(args.output) if args.output else args.output_root / "charts" / f"{_chart_slug(chart)}{extension}"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(content, encoding="utf-8")
    artifacts["output"] = str(output)
    if args.png:
        try:
            rasterize_html(output, args.png, scale=args.png_scale)
        except RasterError as exc:
            print(json.dumps({"status": "error", "errors": [{"code": exc.code, "message": exc.message}]}, ensure_ascii=False))
            return 1
        artifacts["png"] = str(Path(args.png))
    print(json.dumps(_to_contract(chart, adapter_scope, artifacts), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
