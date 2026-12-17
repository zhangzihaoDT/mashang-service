"""Trend Line — Python API and CLI.

A single numeric series on a true calendar-time axis. Missing periods are
reported and the line is broken at gaps; the renderer never zero-fills or
interpolates. Usage::

    python -m support.diagram.trend_line --input points.json --format html
    python -m support.diagram.trend_line --input points.json --format svg|json
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Optional

from support.diagram.renderers.trend import (
    render_trend_html,
    render_trend_svg,
    trend_slug,
)
from support.diagram.schemas import (
    CHART_TYPE_TREND_LINE,
    TrendLineChart,
    TrendLineValidationError,
)
from support.diagram.theme import DumbbellTheme

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEFAULT_OUTPUT_ROOT = os.path.join(_REPO_ROOT, "outputs", "diagram")


def build_chart(payload: dict, title: Optional[str] = None) -> TrendLineChart:
    chart = TrendLineChart.from_dict(payload)
    if title:
        chart.title = title
    return chart.validate()


def load_chart(path: str | Path, title: Optional[str] = None) -> TrendLineChart:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise TrendLineValidationError("input JSON must be an object")
    return build_chart(data, title=title)


def render(chart: TrendLineChart, theme: Optional[DumbbellTheme] = None) -> str:
    return render_trend_html(chart, theme)


def render_svg(chart: TrendLineChart, theme: Optional[DumbbellTheme] = None) -> str:
    return render_trend_svg(chart, theme)


def _to_contract(chart: TrendLineChart, artifacts: Optional[dict] = None) -> dict:
    low, high = chart.value_bounds()
    gaps = chart.missing_gaps()
    return {
        "status": "success",
        "capability": "support.diagram",
        "chart_type": CHART_TYPE_TREND_LINE,
        "scope": {
            "granularity": chart.granularity,
            "point_count": len(chart.points),
            "start": chart.points[0].period,
            "end": chart.points[-1].period,
            "gap_spans": len(gaps),
            "missing_period_count": sum(gap["count"] for gap in gaps),
            "missing_periods": gaps,
            "value_range": {"min": low, "max": high},
            "value_suffix": chart.value_suffix,
        },
        "result": chart.to_dict(),
        "artifacts": artifacts or {},
        "errors": [],
    }


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Trend Line — one series on a true calendar-time axis"
    )
    parser.add_argument("--input", required=True, help="Path to the chart JSON payload")
    parser.add_argument(
        "--format", default="html", choices=["html", "svg", "json"], help="Output format"
    )
    parser.add_argument("--title", default=None, help="Override the chart title")
    parser.add_argument("--output", default=None, help="Explicit output file path")
    parser.add_argument(
        "--output-root", default=DEFAULT_OUTPUT_ROOT, help="Output root directory"
    )
    return parser


def main(argv: Optional[list[str]] = None) -> int:
    args = _build_parser().parse_args(argv)
    try:
        chart = load_chart(args.input, title=args.title)
    except (TrendLineValidationError, json.JSONDecodeError, OSError) as exc:
        print(json.dumps({"status": "error", "errors": [str(exc)]}, ensure_ascii=False))
        return 1

    artifacts: dict[str, str] = {}
    if args.format == "json":
        print(json.dumps(_to_contract(chart, artifacts), ensure_ascii=False, indent=2))
        return 0

    slug = trend_slug(chart)
    if args.format == "html":
        content, extension = render(chart), ".html"
    else:
        content, extension = render_svg(chart), ".svg"

    if args.output:
        output_path = Path(args.output)
    else:
        output_path = Path(args.output_root) / "charts" / f"{slug}{extension}"
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(content, encoding="utf-8")
    artifacts["output"] = str(output_path)
    print(json.dumps(_to_contract(chart, artifacts), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
