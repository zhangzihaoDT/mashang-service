"""Ranked Bar — Python API and CLI.

This is a narrow project-owned numeric chart primitive: horizontal bars in a
ranked order, optionally one-level stacked series. It renders only a validated
contract and never reads business data directly.

Usage::
    python -m support.diagram.ranked_bar --input chart.json --format html
    python -m support.diagram.ranked_bar --input chart.json --format svg|json
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Optional

from support.diagram.renderers.bar import (
    bar_slug,
    render_ranked_bar_html,
    render_ranked_bar_svg,
)
from support.diagram.schemas import (
    CHART_TYPE_RANKED_BAR,
    RankedBarChart,
    RankedBarValidationError,
)
from support.diagram.theme import DEFAULT_THEME, DumbbellTheme

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEFAULT_OUTPUT_ROOT = os.path.join(_REPO_ROOT, "outputs", "diagram")


def build_chart(payload: dict, title: Optional[str] = None) -> RankedBarChart:
    chart = RankedBarChart.from_dict(payload)
    if title:
        chart.title = title
    return chart.validate()


def load_chart(path: str | Path, title: Optional[str] = None) -> RankedBarChart:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise RankedBarValidationError("input JSON must be an object")
    return build_chart(data, title=title)


def render(chart: RankedBarChart, theme: Optional[DumbbellTheme] = None) -> str:
    return render_ranked_bar_html(chart, theme)


def render_svg(chart: RankedBarChart, theme: Optional[DumbbellTheme] = None) -> str:
    return render_ranked_bar_svg(chart, theme)


def _to_contract(chart: RankedBarChart, artifacts: Optional[dict] = None) -> dict:
    totals = chart.category_totals()
    low, high = chart.value_bounds()
    return {
        "status": "success",
        "capability": "support.diagram",
        "chart_type": CHART_TYPE_RANKED_BAR,
        "scope": {
            "category_count": len(chart.categories),
            "series_count": len(chart.series),
            "series": [item.name for item in chart.series],
            "value_range": {"min": low, "max": high},
            "total": sum(totals),
            "value_suffix": chart.value_suffix,
            "highlight_category": chart.highlight_category or None,
        },
        "result": chart.to_dict(),
        "artifacts": artifacts or {},
        "errors": [],
    }


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Ranked Bar — ordered horizontal bars with optional stacked series"
    )
    parser.add_argument("--input", required=True, help="Path to the chart JSON payload")
    parser.add_argument("--format", default="html", choices=["html", "svg", "json"], help="Output format")
    parser.add_argument("--title", default=None, help="Override the chart title")
    parser.add_argument("--output", default=None, help="Explicit output file path")
    parser.add_argument("--output-root", default=DEFAULT_OUTPUT_ROOT, help="Output root directory")
    return parser


def main(argv: Optional[list[str]] = None) -> int:
    args = _build_parser().parse_args(argv)
    try:
        chart = load_chart(args.input, title=args.title)
    except (RankedBarValidationError, json.JSONDecodeError, OSError) as exc:
        print(json.dumps({"status": "error", "errors": [str(exc)]}, ensure_ascii=False))
        return 1

    artifacts: dict[str, str] = {}
    if args.format == "json":
        print(json.dumps(_to_contract(chart, artifacts), ensure_ascii=False, indent=2))
        return 0

    slug = bar_slug(chart)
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
