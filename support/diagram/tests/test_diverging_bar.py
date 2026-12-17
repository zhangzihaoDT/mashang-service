"""Tests for the signed Diverging Bar primitive: contract, zero, colours, CLI."""

from __future__ import annotations

import importlib.util
import json
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from support.diagram.diverging_bar import build_chart, main, render, render_svg
from support.diagram.renderers.diverging import axis_domain, format_value
from support.diagram.schemas import (
    CHART_TYPE_DIVERGING_BAR,
    DivergingBarChart,
    DivergingBarValidationError,
)
from support.diagram.theme import DEFAULT_THEME

REPO_ROOT = Path(__file__).resolve().parents[3]
SELF_CHECK = (
    REPO_ROOT / ".opencode" / "skills" / "diagram-design" / "scripts" / "self_check.py"
)


def _payload() -> dict:
    return {
        "title": "品牌同比变化",
        "subtitle": "同比变化，百分比口径",
        "value_kind": "percentage",
        "categories": ["B", "D", "A", "C", "E"],
        "values": [-4.2, 3.1, 12.4, 0, -7.3],
        "value_label": "同比变化（%）",
        "category_label": "品牌",
        "source_note": "示例数据",
    }


class TestDivergingContract:
    def test_positive_negative_zero_validate_and_sort_deterministically(self):
        chart = build_chart(_payload())
        assert chart.chart_type == CHART_TYPE_DIVERGING_BAR
        assert chart.categories == ["A", "D", "C", "B", "E"]
        assert chart.values == [12.4, 3.1, 0.0, -4.2, -7.3]
        assert chart.sign_counts() == {"positive": 2, "negative": 2, "zero": 1}
        assert chart.sort_order == "descending"

    def test_input_sort_order_is_available(self):
        chart = build_chart(_payload() | {"sort_order": "input"})
        assert chart.categories == ["B", "D", "A", "C", "E"]

    def test_value_kind_is_required_and_never_inferred(self):
        payload = _payload()
        del payload["value_kind"]
        with pytest.raises(DivergingBarValidationError, match="value_kind is required"):
            build_chart(payload)

    def test_rejects_duplicate_category_and_length_mismatch(self):
        payload = _payload()
        payload["categories"] = ["A", "A", "C", "D", "E"]
        with pytest.raises(DivergingBarValidationError, match="categories must be unique"):
            build_chart(payload)
        payload = _payload()
        payload["values"] = [1, 2]
        with pytest.raises(DivergingBarValidationError, match="values but"):
            build_chart(payload)

    @pytest.mark.parametrize("bad", [None, True, "n/a", float("nan"), float("inf")])
    def test_rejects_null_boolean_and_nonfinite_values(self, bad):
        payload = _payload()
        payload["values"][0] = bad
        with pytest.raises(DivergingBarValidationError):
            build_chart(payload)

    def test_roundtrip_keeps_sorted_contract(self):
        chart = build_chart(_payload())
        again = DivergingBarChart.from_dict(chart.to_dict()).validate()
        assert again.to_dict() == chart.to_dict()

    def test_percent_pp_absolute_display_does_not_convert_values(self):
        values = {"percentage": 12.3, "percentage_point": 12.3, "absolute": 12.3}
        for kind, expected_suffix in {
            "percentage": "%", "percentage_point": "个百分点", "absolute": "",
        }.items():
            payload = _payload()
            payload["value_kind"] = kind
            payload["values"] = [values[kind], -4.2, 0]
            payload["categories"] = ["A", "B", "C"]
            payload["value_suffix"] = "辆" if kind == "absolute" else ""
            chart = build_chart(payload)
            assert chart.values[0] == values[kind]  # no unit conversion
            formatted = format_value(chart, chart.values[0])
            assert formatted.startswith("+")
            assert formatted.endswith(expected_suffix or "辆")
            assert format_value(chart, 0.0).startswith("0")


class TestDivergingRendering:
    def test_bars_share_one_zero_baseline_and_extend_both_directions(self):
        chart = build_chart(_payload())
        svg = render_svg(chart)
        root = ET.fromstring(svg)
        baseline = next(e for e in root.iter() if e.get("data-role") == "zero-baseline")
        zero_x = float(baseline.attrib["x1"])
        bars = [e for e in root.iter() if e.get("data-value") is not None]
        assert len(bars) == 4  # the explicit zero has no fake non-zero bar
        for bar in bars:
            value = float(bar.attrib["data-value"])
            x, width = float(bar.attrib["x"]), float(bar.attrib["width"])
            if value > 0:
                assert x == pytest.approx(zero_x, abs=0.15)
                assert bar.attrib["fill"] == DEFAULT_THEME.positive
            else:
                assert x + width == pytest.approx(zero_x, abs=0.15)
                assert bar.attrib["fill"] == DEFAULT_THEME.negative

    def test_zero_value_is_explicit_and_labelled(self):
        svg = render_svg(build_chart(_payload()))
        root = ET.fromstring(svg)
        assert any(e.get("data-role") == "zero-marker" for e in root.iter())
        texts = ["".join(e.itertext()) for e in root.iter() if e.tag.endswith("text")]
        assert "0%" in texts
        assert any("C" == text for text in texts)

    def test_axis_domain_always_contains_zero(self):
        chart = build_chart(_payload())
        low, high, step = axis_domain(chart)
        assert low < 0 < high
        assert step > 0

    def test_value_kind_visible_in_svg(self):
        svg = render_svg(build_chart(_payload()))
        assert "口径：百分比（%）" in svg

    def test_accessible_svg_contract(self):
        svg = render_svg(build_chart(_payload()))
        assert 'role="img"' in svg
        assert "aria-labelledby=" in svg
        assert svg.index("<title") < svg.index("<desc")
        body = svg.split(">", 1)[1]
        assert body.lstrip().startswith("<title")
        assert "<script" not in render(build_chart(_payload()))

    def test_html_has_table_and_labels(self):
        page = render(build_chart(_payload()))
        assert "<table>" in page
        assert "品牌同比变化" in page
        assert "DIVERGING BAR" in page.upper()
        assert "12.4" in page

    def test_generated_html_passes_diagram_design_self_check(self, tmp_path):
        if not SELF_CHECK.exists():
            pytest.skip("diagram-design skill self_check.py not available")
        spec = importlib.util.spec_from_file_location("diagram_self_check", SELF_CHECK)
        assert spec and spec.loader
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        html_path = tmp_path / "diverging.html"
        html_path.write_text(render(build_chart(_payload())), encoding="utf-8")
        assert module.verify(html_path) == []


class TestDivergingCli:
    def test_html_svg_json(self, tmp_path, capsys):
        source = tmp_path / "div.json"
        source.write_text(json.dumps(_payload(), ensure_ascii=False), encoding="utf-8")
        html = tmp_path / "div.html"
        assert main(["--input", str(source), "--format", "html", "--output", str(html)]) == 0
        assert html.is_file()
        body = json.loads(capsys.readouterr().out)
        assert body["chart_type"] == CHART_TYPE_DIVERGING_BAR
        assert body["scope"]["positive_count"] == 2
        assert body["scope"]["negative_count"] == 2
        assert body["scope"]["zero_count"] == 1

        svg = tmp_path / "div.svg"
        assert main(["--input", str(source), "--format", "svg", "--output", str(svg)]) == 0
        assert svg.read_text(encoding="utf-8").startswith("<svg")
        capsys.readouterr()
        assert main(["--input", str(source), "--format", "json"]) == 0
        body = json.loads(capsys.readouterr().out)
        assert body["result"]["sort_order"] == "descending"

    def test_invalid_input_returns_error(self, tmp_path, capsys):
        source = tmp_path / "bad.json"
        source.write_text(json.dumps(_payload() | {"value_kind": "unknown"}), encoding="utf-8")
        assert main(["--input", str(source), "--format", "json"]) == 1
        assert json.loads(capsys.readouterr().out)["status"] == "error"
