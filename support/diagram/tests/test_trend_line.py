"""Tests for the single-series Trend Line primitive: contract, time, gaps, CLI."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

from support.diagram.schemas import CHART_TYPE_TREND_LINE, TrendLineChart, TrendLineValidationError
from support.diagram.trend_line import build_chart, main, render, render_svg
from support.diagram.renderers.trend import x_positions

REPO_ROOT = Path(__file__).resolve().parents[3]
EXAMPLE = REPO_ROOT / "support/diagram/examples/trend_line_xpeng_monthly_sales.json"
SELF_CHECK = (
    REPO_ROOT / ".opencode" / "skills" / "diagram-design" / "scripts" / "self_check.py"
)


def _payload() -> dict:
    return {
        "title": "月度销量趋势",
        "subtitle": "按月份，真实时间轴",
        "granularity": "month",
        "points": [
            {"period": "2025-01", "value": 10},
            {"period": "2025-02", "value": 12},
            {"period": "2025-04", "value": 20},
            {"period": "2025-05", "value": 18},
        ],
        "x_label": "月份",
        "y_label": "销量（辆）",
        "source_note": "示例数据",
    }


class TestTrendContract:
    def test_monthly_trend_validates_and_detects_gap_without_filling(self):
        chart = build_chart(_payload())
        assert chart.chart_type == CHART_TYPE_TREND_LINE
        assert chart.granularity == "month"
        assert [(point.period, point.value) for point in chart.points] == [
            ("2025-01", 10.0), ("2025-02", 12.0), ("2025-04", 20.0), ("2025-05", 18.0)
        ]
        assert chart.missing_gaps() == [
            {"after": "2025-02", "before": "2025-04", "count": 1}
        ]
        assert "缺期" in chart.missing_description()
        assert "不补零" in chart.missing_description()
        assert "不插值" in chart.missing_description()
        assert "不连线" in chart.missing_description()

    def test_month_start_date_is_normalized_to_month(self):
        payload = _payload()
        payload["points"][0]["period"] = "2025-01-01"
        chart = build_chart(payload)
        assert chart.points[0].period == "2025-01"

    def test_non_first_day_is_rejected_for_month_granularity(self):
        payload = _payload()
        payload["points"][0]["period"] = "2025-01-15"
        with pytest.raises(TrendLineValidationError, match="YYYY-MM"):
            build_chart(payload)

    def test_granularity_is_explicit(self):
        payload = _payload()
        del payload["granularity"]
        with pytest.raises(TrendLineValidationError, match="granularity is required"):
            build_chart(payload)

    def test_duplicate_time_point_is_rejected(self):
        payload = _payload()
        payload["points"].append({"period": "2025-01", "value": 99})
        with pytest.raises(TrendLineValidationError, match="duplicate time point"):
            build_chart(payload)

    def test_duplicate_date_point_is_rejected(self):
        payload = {
            "granularity": "date",
            "points": [
                {"period": "2025-01-01", "value": 1},
                {"period": "2025-01-01", "value": 2},
            ],
        }
        with pytest.raises(TrendLineValidationError, match="duplicate time point"):
            build_chart(payload)

    def test_time_order_is_checked(self):
        payload = _payload()
        payload["points"] = list(reversed(payload["points"]))
        with pytest.raises(TrendLineValidationError, match="sorted ascending"):
            build_chart(payload)

    @pytest.mark.parametrize("bad", ["2025-13", "2025/01", "January", ""])
    def test_bad_month_format_is_rejected(self, bad):
        payload = _payload()
        payload["points"][0]["period"] = bad
        with pytest.raises(TrendLineValidationError):
            build_chart(payload)

    def test_date_granularity_accepts_calendar_date(self):
        payload = {
            "title": "按日趋势",
            "granularity": "date",
            "points": [
                {"period": "2025-01-01", "value": 1},
                {"period": "2025-01-02", "value": 2},
                {"period": "2025-01-05", "value": 4},
            ],
        }
        chart = build_chart(payload)
        assert chart.points[-1].period == "2025-01-05"
        assert chart.missing_gaps() == [
            {"after": "2025-01-02", "before": "2025-01-05", "count": 2}
        ]

    def test_null_and_bool_values_are_rejected(self):
        for bad in (None, True, "n/a"):
            payload = _payload()
            payload["points"][0]["value"] = bad
            with pytest.raises(TrendLineValidationError):
                build_chart(payload)

    def test_roundtrip_keeps_points_and_gaps(self):
        chart = build_chart(_payload())
        again = TrendLineChart.from_dict(chart.to_dict()).validate()
        assert again.to_dict() == chart.to_dict()

    def test_example_file_loads(self):
        chart = build_chart(json.loads(EXAMPLE.read_text(encoding="utf-8")))
        assert chart.granularity == "month"
        assert len(chart.points) == 23
        assert chart.missing_gaps() == []


class TestTrendRendering:
    def test_date_axis_is_proportional_to_calendar_time_not_index(self):
        chart = build_chart({
            "granularity": "date",
            "points": [
                {"period": "2025-01-01", "value": 1},
                {"period": "2025-01-02", "value": 2},
                {"period": "2025-01-05", "value": 4},
            ],
        })
        xs = x_positions(chart)
        assert xs[1] - xs[0] == pytest.approx((xs[2] - xs[0]) / 4)

    def test_line_is_split_at_gap_and_gap_is_visible(self):
        svg = render_svg(build_chart(_payload()))
        assert svg.count('data-role="trend-segment"') == 2
        assert svg.count('data-role="gap-band"') == 1
        assert "缺 1 个月" in svg
        assert 'data-role="trend-segment"' in svg

    def test_gap_does_not_create_a_continuous_polyline(self):
        svg = render_svg(build_chart(_payload()))
        points = [part for part in svg.split("<polyline ") if 'data-role="trend-segment"' in part]
        assert len(points) == 2
        # The first span covers Jan-Feb only; Apr-May is a separate span.
        assert "2025-04" not in points[0].split("/>")[0]
        assert "2025-01" not in points[1].split("/>")[0]

    def test_accessible_svg_contract(self):
        svg = render_svg(build_chart(_payload()))
        assert 'role="img"' in svg
        assert "aria-labelledby=" in svg
        assert svg.index("<title") < svg.index("<desc")
        body = svg.split(">", 1)[1]
        assert body.lstrip().startswith("<title")
        assert "<script" not in render(build_chart(_payload()))

    def test_html_has_table_and_gap_disclosure(self):
        page = render(build_chart(_payload()))
        assert "<table>" in page
        assert "2025-04" in page
        assert "缺期" in page
        assert "TREND LINE" in page.upper()

    def test_generated_html_passes_diagram_design_self_check(self, tmp_path):
        if not SELF_CHECK.exists():
            pytest.skip("diagram-design skill self_check.py not available")
        spec = importlib.util.spec_from_file_location("diagram_self_check", SELF_CHECK)
        assert spec and spec.loader
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        html_path = tmp_path / "trend.html"
        html_path.write_text(render(build_chart(_payload())), encoding="utf-8")
        assert module.verify(html_path) == []


class TestTrendCli:
    def test_html_svg_json(self, tmp_path, capsys):
        source = tmp_path / "trend.json"
        source.write_text(json.dumps(_payload(), ensure_ascii=False), encoding="utf-8")
        html = tmp_path / "trend.html"
        assert main(["--input", str(source), "--format", "html", "--output", str(html)]) == 0
        assert html.is_file() and "<svg" in html.read_text(encoding="utf-8")
        body = json.loads(capsys.readouterr().out)
        assert body["status"] == "success"
        assert body["chart_type"] == CHART_TYPE_TREND_LINE
        assert body["scope"]["missing_period_count"] == 1

        svg = tmp_path / "trend.svg"
        assert main(["--input", str(source), "--format", "svg", "--output", str(svg)]) == 0
        assert svg.read_text(encoding="utf-8").startswith("<svg")
        capsys.readouterr()

        assert main(["--input", str(source), "--format", "json"]) == 0
        body = json.loads(capsys.readouterr().out)
        assert body["result"]["points"][2]["period"] == "2025-04"
        assert body["scope"]["missing_periods"] == [
            {"after": "2025-02", "before": "2025-04", "count": 1}
        ]

    def test_invalid_input_returns_error(self, tmp_path, capsys):
        source = tmp_path / "bad.json"
        source.write_text(json.dumps(_payload() | {"granularity": "week"}), encoding="utf-8")
        assert main(["--input", str(source), "--format", "json"]) == 1
        assert json.loads(capsys.readouterr().out)["status"] == "error"
