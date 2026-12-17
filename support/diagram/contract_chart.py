"""Turn a validated Result Contract into a project-owned ranked bar.

The adapter is the only bridge between business data contracts and the
diagram primitive. It consumes rows already present in the Result Contract;
it never opens Parquet, CSV, or any other business data source.

Missing category x series cells deserve a deliberate rule.  With the default
``missing_series="zero-with-note"`` the adapter makes a zero explicit in the
source note after taking the series universe from the same contracted table;
it never merges an unknown category into an "other" slice.  Callers can set
``missing_series="error"`` to reject sparse tables instead.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any, Optional

from support.diagram.ranked_bar import render, render_svg
from support.diagram.renderers.bar import bar_slug
from support.diagram.raster import RasterError, rasterize_html
from support.diagram.schemas import RankedBarChart, RankedBarSeries, RankedBarValidationError

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUTPUT_ROOT = ROOT / "workspace/outputs/charts"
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


def _scope_note(contract: dict, series_zero_count: int, top_n: Optional[int], other_count: int) -> str:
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
    if series_zero_count:
        note += f" ｜ 缺失组合：{series_zero_count} 个类别×系列未返回，按 0 计入（动力类别取自同一 Result Contract，未知类别未合并）"
    if top_n is not None and other_count:
        note += f" ｜ 用户指定 Top {top_n}；其余 {other_count} 项合并为其他"
    return note


def build_chart_from_contract(
    document: Any,
    *,
    category_field: str,
    value_field: str = "sales",
    series_field: Optional[str] = None,
    top_n: Optional[int] = None,
    missing_series: str = "zero-with-note",
    title: Optional[str] = None,
    subtitle: Optional[str] = None,
    source_note: Optional[str] = None,
    value_label: Optional[str] = None,
    value_suffix: str = "",
    category_label: Optional[str] = None,
    highlight: str = "first",
    other_label: Optional[str] = None,
) -> tuple[RankedBarChart, dict]:
    """Build and validate a RankedBarChart from a Result Contract.

    Returns ``(chart, adapter_scope)``. No fact is read outside ``document``.
    """
    if missing_series not in {"zero-with-note", "error"}:
        raise ContractAdapterError("INVALID_PARAMETER", "missing_series must be zero-with-note or error")
    if top_n is not None and top_n < 1:
        raise ContractAdapterError("INVALID_PARAMETER", "top_n must be a positive integer")
    if highlight not in {"first", "none"}:
        raise ContractAdapterError("INVALID_PARAMETER", "highlight must be first or none")
    contract = unwrap_result_contract(document)
    if series_field in {category_field, value_field}:
        raise ContractAdapterError("INVALID_PARAMETER", "series_field must differ from category/value fields")
    rows = _table(contract, category_field, value_field, series_field)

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
        try:
            value = float(raw_value)
        except (TypeError, ValueError) as exc:
            raise ContractAdapterError("INVALID_VALUE", f"table row {i} has non-numeric {value_field}") from exc
        if value != value or value in (float("inf"), float("-inf")) or value < 0:
            raise ContractAdapterError("INVALID_VALUE", f"table row {i} has invalid {value_field}")
        category = str(category).strip()
        series_name = str(series_name).strip() if series_field else value_field
        if category not in category_order:
            category_order.append(category)
        if series_name not in series_order:
            series_order.append(series_name)
        grouped[category][series_name] += value

    # The series universe is deliberately observed, never an externally
    # hard-coded fuel list; unknown labels remain their own series.
    if not series_order:
        series_order = [value_field]

    # Missing cells: explicit policy, never a silent zero.
    zero_count = 0
    for category in category_order:
        for series_name in series_order:
            if series_name not in grouped[category]:
                if missing_series == "error":
                    raise ContractAdapterError(
                        "MISSING_SERIES_VALUE",
                        f"{category!r} has no {series_field!r} value for {series_name!r}; "
                        "pass missing_series=zero-with-note to make the zero explicit",
                    )
                grouped[category][series_name] = 0.0
                zero_count += 1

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
    scope = contract["scope"]
    source = scope.get("data_source") or {}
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
    computed_note = _scope_note(contract, zero_count, top_n, other_count)
    if source_note:
        computed_note = source_note + (f" ｜ 注：{zero_count} 个缺失的类别×系列组合按 0 计入" if zero_count else "")
    chart = RankedBarChart(
        categories=categories,
        series=series,
        title=title or default_title,
        subtitle=subtitle or default_subtitle,
        source_note=computed_note,
        value_suffix=value_suffix,
        value_label=value_label or "销量（辆）" if value_field == "sales" else value_label or value_field,
        category_label=category_label or FIELD_LABELS.get(category_field, category_field),
        decimals=0,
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
        "missing_series_policy": missing_series,
        "zero_filled_cells": zero_count,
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


def _to_contract(chart: RankedBarChart, adapter_scope: dict, artifacts: Optional[dict] = None) -> dict:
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
    p = argparse.ArgumentParser(description="Result Contract → Ranked Bar (no business data reads)")
    p.add_argument("--contract", required=True, help="Result Contract JSON or jobs.cli JSON wrapper")
    p.add_argument("--category-field", required=True, help="Result table column for bar categories")
    p.add_argument("--value-field", default="sales", help="numeric field (default sales)")
    p.add_argument("--series-field", default=None, help="optional series column for stacked bars")
    p.add_argument("--top-n", type=int, default=None,
                   help="explicit only: aggregate the tail into an 'other' category; omitted means show every category")
    p.add_argument("--other-label", default=None)
    p.add_argument("--missing-series", choices=["zero-with-note", "error"], default="zero-with-note")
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


def main(argv: Optional[list[str]] = None) -> int:
    args = _parser().parse_args(argv)
    try:
        document = json.loads(Path(args.contract).read_text(encoding="utf-8"))
        chart, adapter_scope = build_chart_from_contract(
            document,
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
        )
    except (ContractAdapterError, RankedBarValidationError, json.JSONDecodeError, OSError) as exc:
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
    if args.format == "html":
        content, extension = render(chart), ".html"
    else:
        content, extension = render_svg(chart), ".svg"
    output = Path(args.output) if args.output else args.output_root / "charts" / f"{bar_slug(chart)}{extension}"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(content, encoding="utf-8")
    artifacts["output"] = str(output)
    if args.png:
        try:
            raster = rasterize_html(output, args.png, scale=args.png_scale)
        except RasterError as exc:
            print(json.dumps({"status": "error", "errors": [{"code": exc.code, "message": exc.message}]}, ensure_ascii=False))
            return 1
        artifacts["png"] = str(Path(args.png))
    print(json.dumps(_to_contract(chart, adapter_scope, artifacts), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
