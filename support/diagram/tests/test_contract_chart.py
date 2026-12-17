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
        {"model": "B", "fuel_type": "纯电动", "sales": 7},
        {"model": "B", "fuel_type": "增程型电动", "sales": 2},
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


def test_adapter_pivots_stacked_series_and_makes_zero_explicit():
    chart, scope = build_chart_from_contract(
        _contract(), category_field="model", series_field="fuel_type",
    )
    assert chart.categories == ["A", "B", "C"]
    assert [s.name for s in chart.series] == ["纯电动", "增程型电动"]
    assert chart.category_totals() == [10.0, 9.0, 1.0]
    assert scope["zero_filled_cells"] == 2
    assert "缺失组合：2" in chart.source_note
    assert "按 0 计入" in chart.source_note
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


def test_missing_policy_error_and_invalid_values():
    rows = [
        {"model": "A", "fuel_type": "纯电动", "sales": 10},
        {"model": "B", "fuel_type": "纯电动", "sales": 7},
        {"model": "B", "fuel_type": "增程型电动", "sales": 2},
    ]
    with pytest.raises(ContractAdapterError) as exc:
        build_chart_from_contract(
            _contract(rows), category_field="model", series_field="fuel_type",
            missing_series="error",
        )
    assert exc.value.code == "MISSING_SERIES_VALUE"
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
