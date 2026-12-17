"""Tests for the project-owned Ranked Bar contract, renderer, and CLI."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

from support.diagram.ranked_bar import build_chart, main, render, render_svg
from support.diagram.renderers.bar import bar_slug
from support.diagram.schemas import (
    CHART_TYPE_RANKED_BAR,
    RankedBarChart,
    RankedBarSeries,
    RankedBarValidationError,
)

REPO_ROOT = Path(__file__).resolve().parents[3]
SELF_CHECK = (
    REPO_ROOT / ".opencode" / "skills" / "diagram-design" / "scripts" / "self_check.py"
)


def _payload() -> dict:
    return {
        "title": "品牌销量排行",
        "subtitle": "按车型合计降序",
        "source_note": "示例数据",
        "category_label": "车型",
        "value_label": "销量（辆）",
        "value_suffix": " 辆",
        "categories": ["A", "B", "C"],
        "series": [
            {"name": "纯电", "values": [10, 7, 0]},
            {"name": "增程", "values": [0, 2, 1]},
        ],
        "highlight_category": "A",
    }


class TestContract:
    def test_stack_totals_are_derived_not_supplied(self):
        chart = build_chart(_payload())
        assert chart.chart_type == CHART_TYPE_RANKED_BAR
        assert chart.category_totals() == [10.0, 9.0, 1.0]
        assert chart.value_bounds() == (1.0, 10.0)

    def test_explicit_zero_is_kept_but_null_is_not_zero(self):
        payload = _payload()
        assert build_chart(payload).series[0].values[2] == 0
        payload["series"][0]["values"][2] = None
        with pytest.raises(RankedBarValidationError, match="missing"):
            build_chart(payload)

    def test_rejects_negative_duplicate_and_short_values(self):
        payload = _payload()
        payload["series"][0]["values"][0] = -1
        with pytest.raises(RankedBarValidationError, match="non-negative"):
            build_chart(payload)
        payload = _payload()
        payload["categories"] = ["A", "A"]
        with pytest.raises(RankedBarValidationError, match="unique"):
            build_chart(payload)
        payload = _payload()
        payload["series"][0]["values"] = [1, 2]
        with pytest.raises(RankedBarValidationError, match="categories"):
            build_chart(payload)

    def test_rejects_too_many_series_without_merging(self):
        payload = _payload()
        payload["series"] = [
            {"name": f"类别 {i}", "values": [1, 1, 1]} for i in range(7)
        ]
        with pytest.raises(RankedBarValidationError, match="at most 6"):
            build_chart(payload)

    def test_rejects_unknown_highlight(self):
        payload = _payload()
        payload["highlight_category"] = "Z"
        with pytest.raises(RankedBarValidationError, match="highlight"):
            build_chart(payload)

    def test_roundtrip(self):
        chart = build_chart(_payload())
        again = RankedBarChart.from_dict(chart.to_dict()).validate()
        assert again.to_dict() == chart.to_dict()


class TestRenderer:
    def test_accessible_svg_and_values(self):
        chart = build_chart(_payload())
        svg = render_svg(chart)
        prefix = bar_slug(chart)
        assert 'role="img"' in svg
        assert f'aria-labelledby="{prefix}-title {prefix}-desc"' in svg
        assert svg.index("<title") < svg.index("<desc")
        assert svg.lstrip().startswith("<svg")
        assert "纯电 · A" in svg
        assert "10 辆" in svg
        assert "增程 · C: 1 辆" in svg

    def test_html_has_complete_data_table_and_css(self):
        chart = build_chart(_payload())
        page = render(chart)
        assert page.startswith("<!DOCTYPE html>")
        assert "<table>" in page
        assert "A" in page and "10 辆" in page and "9 辆" in page
        assert "<script" not in page
        assert "fonts.googleapis.com" not in page
        assert "Noto Sans CJK SC" in page

    def test_self_check_passes(self, tmp_path):
        if not SELF_CHECK.exists():
            pytest.skip("diagram-design skill self_check.py not available")
        spec = importlib.util.spec_from_file_location("diagram_self_check", SELF_CHECK)
        assert spec and spec.loader
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        target = tmp_path / "ranked_bar.html"
        target.write_text(render(build_chart(_payload())), encoding="utf-8")
        assert module.verify(target) == []


class TestCli:
    def test_html_and_json_outputs(self, tmp_path, capsys):
        source = tmp_path / "chart.json"
        source.write_text(json.dumps(_payload(), ensure_ascii=False), encoding="utf-8")
        target = tmp_path / "out.html"
        assert main(["--input", str(source), "--format", "html", "--output", str(target)]) == 0
        assert "<table>" in target.read_text(encoding="utf-8")
        capsys.readouterr()
        assert main(["--input", str(source), "--format", "json"]) == 0
        body = json.loads(capsys.readouterr().out)
        assert body["status"] == "success"
        assert body["chart_type"] == CHART_TYPE_RANKED_BAR
        assert body["scope"]["total"] == 20

    def test_invalid_input_returns_error(self, tmp_path, capsys):
        source = tmp_path / "bad.json"
        source.write_text(json.dumps({"categories": ["A"], "series": []}), encoding="utf-8")
        assert main(["--input", str(source)]) == 1
        assert json.loads(capsys.readouterr().out)["status"] == "error"
