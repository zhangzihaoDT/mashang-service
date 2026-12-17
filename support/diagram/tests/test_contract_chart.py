"""Tests for the Result Contract -> Ranked Bar adapter CLI."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from support.diagram.contract_chart import (
    ContractAdapterError,
    build_chart_from_contract,
    main,
    unwrap_result_contract,
)


def _contract(rows=None) -> dict:
    rows = rows or [
        {"model": "A", "fuel_type": "纯电动", "sales": 10},
        {"model": "A", "fuel_type": "增程型电动", "sales": 0},
        {"model": "B", "fuel_type": "纯电动", "sales": 7},
        {"model": "B", "fuel_type": "增程型电动", "sales": 2},
        {"model": "C", "fuel_type": "纯电动", "sales": 0},
        {"model": "C", "fuel_type": "增程型电动", "sales": 1},
    ]
    return {
        "status": "success",
        "scope": {
            "data_source": {
                "dataset": "tp_and_mix_ways",
                "table": "model_monthly",
                "registry_build_timestamp": "2026-12-17T12:19:37.739632",
            },
            "time_window": {"start_month": "2026-11", "end_month": "2026-11"},
            "filters": {"brand": "样本品牌", "split_by": "fuel_type"},
            "metric_definition": "sales 为乘用车上险销量（辆）",
        },
        "result": {
            "tables": [
                {
                    "name": "brand_breakdown",
                    "columns": ["model", "fuel_type", "sales"],
                    "rows": rows,
                }
            ]
        },
        "errors": [],
    }


def test_unwrap_requires_both_status_layers():
    assert unwrap_result_contract(_contract())["status"] == "success"
    wrapped = {"status": "ok", "summary_json": _contract()}
    assert unwrap_result_contract(wrapped)["status"] == "success"
    with pytest.raises(ContractAdapterError) as bad_outer:
        unwrap_result_contract({"status": "failed", "summary_json": _contract()})
    assert bad_outer.value.code == "CONTRACT_NOT_SUCCESS"
    with pytest.raises(ContractAdapterError) as bad_inner:
        unwrap_result_contract({"status": "ok", "summary_json": {"status": "error"}})
    assert bad_inner.value.code == "CONTRACT_NOT_SUCCESS"


def test_adapter_pivots_stacked_series_with_explicit_zero_cells():
    chart, scope = build_chart_from_contract(
        _contract(), category_field="model", series_field="fuel_type",
    )
    assert chart.categories == ["A", "B", "C"]
    assert [s.name for s in chart.series] == ["纯电动", "增程型电动"]
    assert chart.category_totals() == [10.0, 9.0, 1.0]
    assert scope["zero_filled_cells"] == 0
    assert scope["explicit_zero_cells"] == 2
    assert scope["missing_series_policy"] == "error"
    assert "缺失组合" not in chart.source_note
    assert "按 0 计入" not in chart.source_note
    assert "TP&MIX-ways" in chart.source_note


def test_adapter_does_not_default_to_top_n():
    chart, scope = build_chart_from_contract(
        _contract(), category_field="model", series_field="fuel_type",
    )
    assert len(chart.categories) == 3
    assert scope["top_n"] is None
    assert scope["other_categories"] == 0


def test_adapter_explicit_top_n_aggregates_other_without_hiding_requested_scope():
    chart, scope = build_chart_from_contract(
        _contract(), category_field="model", series_field="fuel_type", top_n=2,
    )
    assert chart.categories == ["A", "B", "其他 1 款"]
    assert chart.series[0].values == [10.0, 7.0, 0.0]
    assert chart.series[1].values == [0.0, 2.0, 1.0]
    assert chart.category_totals() == [10.0, 9.0, 1.0]
    assert scope["other_categories"] == 1
    assert "用户指定 Top 2" in chart.source_note


def test_unknown_series_is_kept_as_its_own_label():
    rows = [
        {"model": "A", "fuel_type": "纯电动", "sales": 5},
        {"model": "A", "fuel_type": "燃料电池", "sales": 3},
    ]
    chart, scope = build_chart_from_contract(_contract(rows), category_field="model", series_field="fuel_type")
    assert [s.name for s in chart.series] == ["纯电动", "燃料电池"]
    assert chart.category_totals() == [8.0]
    assert scope["zero_filled_cells"] == 0


def test_missing_series_is_error_by_default_and_never_zero_filled():
    rows = [
        {"model": "A", "fuel_type": "纯电动", "sales": 10},
        {"model": "B", "fuel_type": "纯电动", "sales": 7},
        {"model": "B", "fuel_type": "增程型电动", "sales": 2},
    ]
    with pytest.raises(ContractAdapterError) as exc:
        build_chart_from_contract(
            _contract(rows), category_field="model", series_field="fuel_type",
        )
    assert exc.value.code == "MISSING_SERIES_VALUE"
    assert "does not zero-fill" in exc.value.message


def test_zero_with_note_is_a_deprecated_error():
    rows = _contract()["result"]["tables"][0]["rows"]
    with pytest.raises(ContractAdapterError) as exc:
        build_chart_from_contract(
            _contract(rows), category_field="model", series_field="fuel_type",
            missing_series="zero-with-note",
        )
    assert exc.value.code == "MISSING_SERIES_POLICY_REMOVED"
    assert "deprecated" in exc.value.message


def test_null_and_non_numeric_contract_values_are_rejected():
    row = {"model": "A", "fuel_type": "纯电动", "sales": None}
    with pytest.raises(ContractAdapterError) as missing:
        build_chart_from_contract(_contract([row]), category_field="model")
    assert missing.value.code == "MISSING_VALUE"

    for bad in (True, "10", "n/a"):
        row = {"model": "A", "fuel_type": "纯电动", "sales": bad}
        with pytest.raises(ContractAdapterError) as invalid:
            build_chart_from_contract(_contract([row]), category_field="model")
        assert invalid.value.code == "INVALID_VALUE"


def test_invalid_values_are_rejected():
    rows = _contract()["result"]["tables"][0]["rows"]
    row = dict(rows[0], sales="n/a")
    with pytest.raises(ContractAdapterError) as invalid:
        build_chart_from_contract(
            _contract([row]), category_field="model", series_field="fuel_type",
        )
    assert invalid.value.code == "INVALID_VALUE"


def test_missing_fields_and_non_success_status():
    with pytest.raises(ContractAdapterError) as exc:
        build_chart_from_contract(_contract(), category_field="no_such_field")
    assert exc.value.code == "CONTRACT_FIELDS_MISSING"
    broken = _contract()
    broken["status"] = "error"
    with pytest.raises(ContractAdapterError) as exc:
        build_chart_from_contract(broken, category_field="model")
    assert exc.value.code == "CONTRACT_NOT_SUCCESS"


def test_adapter_cli_writes_html_from_contract(tmp_path, capsys):
    source = tmp_path / "contract.json"
    source.write_text(json.dumps(_contract(), ensure_ascii=False), encoding="utf-8")
    target = tmp_path / "chart.html"
    rc = main([
        "--contract", str(source), "--category-field", "model", "--series-field", "fuel_type",
        "--format", "html", "--output", str(target),
    ])
    assert rc == 0
    assert target.is_file()
    page = target.read_text(encoding="utf-8")
    assert "<table>" in page
    assert "样本品牌 2026-11 销量构成" in page
    body = json.loads(capsys.readouterr().out)
    assert body["status"] == "success"
    assert body["chart_type"] == "ranked_bar"
    assert body["artifacts"]["output"] == str(target)


def test_adapter_cli_sparse_matrix_fails_without_creating_chart(tmp_path, capsys):
    sparse = [
        {"model": "A", "fuel_type": "纯电动", "sales": 10},
        {"model": "B", "fuel_type": "纯电动", "sales": 7},
        {"model": "B", "fuel_type": "增程型电动", "sales": 2},
    ]
    source = tmp_path / "contract.json"
    source.write_text(json.dumps(_contract(sparse), ensure_ascii=False), encoding="utf-8")
    target = tmp_path / "chart.html"
    rc = main([
        "--contract", str(source), "--category-field", "model",
        "--series-field", "fuel_type", "--missing-series", "error",
        "--format", "html", "--output", str(target),
    ])
    assert rc == 1
    assert not target.exists()
    body = json.loads(capsys.readouterr().out)
    assert body["errors"][0]["code"] == "MISSING_SERIES_VALUE"


def _table_contract(columns, rows):
    contract = _contract([])
    contract["result"]["tables"] = [{"name": "test", "columns": columns, "rows": rows}]
    return contract


def test_adapter_trend_line_sorts_periods_and_reports_missing_months():
    contract = _table_contract(
        ["date_month", "sales"],
        [
            {"date_month": "2025-02-01", "sales": 12},
            {"date_month": "2025-01-01", "sales": 10},
            {"date_month": "2025-04-01", "sales": 20},
        ],
    )
    chart, scope = build_chart_from_contract(
        contract, chart_type="trend_line", time_field="date_month",
        granularity="month", value_field="sales",
    )
    assert [point.period for point in chart.points] == ["2025-01", "2025-02", "2025-04"]
    assert scope["missing_periods"] == [
        {"after": "2025-02", "before": "2025-04", "count": 1}
    ]
    assert scope["missing_period_count"] == 1
    assert "不补零" in chart.missing_description()


def test_adapter_trend_line_rejects_duplicate_periods_and_requires_granularity():
    contract = _table_contract(
        ["date_month", "sales"],
        [
            {"date_month": "2025-01-01", "sales": 10},
            {"date_month": "2025-01", "sales": 12},
        ],
    )
    with pytest.raises(ContractAdapterError) as duplicate:
        build_chart_from_contract(
            contract, chart_type="trend_line", time_field="date_month",
            granularity="month",
        )
    assert duplicate.value.code == "DUPLICATE_TIME"
    with pytest.raises(ContractAdapterError) as no_granularity:
        build_chart_from_contract(
            contract, chart_type="trend_line", time_field="date_month",
        )
    assert no_granularity.value.code == "INVALID_PARAMETER"


def test_adapter_diverging_bar_preserves_signs_and_value_kind():
    contract = _table_contract(
        ["brand", "yoy_pct"],
        [
            {"brand": "A", "yoy_pct": 12.4},
            {"brand": "B", "yoy_pct": -4.2},
            {"brand": "C", "yoy_pct": 0},
        ],
    )
    chart, scope = build_chart_from_contract(
        contract, chart_type="diverging_bar", category_field="brand",
        value_field="yoy_pct", value_kind="percentage",
    )
    assert chart.categories == ["A", "C", "B"]
    assert chart.values == [12.4, 0.0, -4.2]
    assert scope["positive_count"] == 1
    assert scope["negative_count"] == 1
    assert scope["zero_count"] == 1
    assert scope["value_kind"] == "percentage"
    assert chart.sign_counts() == {"positive": 1, "negative": 1, "zero": 1}


def test_adapter_diverging_bar_requires_explicit_value_kind():
    contract = _table_contract(
        ["brand", "yoy_pct"],
        [{"brand": "A", "yoy_pct": 12.4}, {"brand": "B", "yoy_pct": -4.2}],
    )
    with pytest.raises(ContractAdapterError) as exc:
        build_chart_from_contract(
            contract, chart_type="diverging_bar", category_field="brand",
            value_field="yoy_pct",
        )
    assert exc.value.code == "INVALID_PARAMETER"
    assert "never converts" in exc.value.message


def test_adapter_cli_dispatches_trend_and_diverging(tmp_path, capsys):
    trend_rows = [
        {"date_month": "2025-01-01", "sales": 10},
        {"date_month": "2025-02-01", "sales": 12},
    ]
    trend = tmp_path / "trend_contract.json"
    trend.write_text(
        json.dumps(_table_contract(["date_month", "sales"], trend_rows)), encoding="utf-8"
    )
    html = tmp_path / "trend.html"
    assert main([
        "--chart-type", "trend_line", "--contract", str(trend),
        "--time-field", "date_month", "--granularity", "month",
        "--value-field", "sales", "--format", "html", "--output", str(html),
        "--missing-series", "error",
    ]) == 0
    assert json.loads(capsys.readouterr().out)["chart_type"] == "trend_line"
    assert html.is_file()

    div_rows = [
        {"brand": "A", "yoy_pct": 12.4},
        {"brand": "B", "yoy_pct": -4.2},
        {"brand": "C", "yoy_pct": 0},
    ]
    div = tmp_path / "div_contract.json"
    div.write_text(
        json.dumps(_table_contract(["brand", "yoy_pct"], div_rows)), encoding="utf-8"
    )
    html = tmp_path / "div.html"
    assert main([
        "--chart-type", "diverging_bar", "--contract", str(div),
        "--category-field", "brand", "--value-field", "yoy_pct",
        "--value-kind", "percentage", "--format", "html", "--output", str(html),
        "--missing-series", "error",
    ]) == 0
    assert json.loads(capsys.readouterr().out)["chart_type"] == "diverging_bar"
    assert html.is_file()
