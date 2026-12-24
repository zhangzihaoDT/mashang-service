"""Render a validated Chart Spec as SVG or an accessible HTML matrix."""

import argparse
import json
import tempfile
from pathlib import Path
from xml.etree import ElementTree

from .dual_ranked_bar import dual_ranked_bar
from .renderers import research
from .spec import ChartSpec, require

COMPONENTS = {
    "dual_ranked_bar": dual_ranked_bar,
    "compare_line": research.comparison_line,
    "grouped_bar": research.bar_rows,
    "grouped_ranked_bar": research.bar_rows,
    "comparison_histogram": research.bar_rows,
    "faceted_frequency_distribution": research.faceted_frequency_distribution,
    "diverging_bar": research.bar_rows,
    "dumbbell": research.bar_rows,
    "bullet": research.bullet,
    "kpi_comparison": research.kpi,
    "stacked_100": research.stacked,
    "indexed_comparison_funnel": research.funnel,
    "matrix_table": research.matrix,
    "waterfall": research.waterfall,
    "heatmap": research.heatmap,
}


def render_chart(*, responsive=False, p2=False, **payload):
    if payload.get("chart_type") == "dual_ranked_bar":
        return COMPONENTS[payload.pop("chart_type")](**payload)
    s = ChartSpec.parse(payload)
    require(s.chart_type in COMPONENTS, "unknown chart_type")
    renderer = COMPONENTS[s.chart_type]
    if s.chart_type == "matrix_table":
        return renderer(s, p2=p2)
    canvas = research.Canvas(s, p2=p2)
    renderer(canvas)
    narrow = None
    if responsive:
        require(s.mode == "embedded", "responsive requires embedded mode")
        narrow = research.Canvas(s, p2=p2)
        narrow.width, narrow.height = 332, 292
        renderer(narrow)
    medium = None
    if responsive and p2 and canvas.width == 1040:
        medium = research.Canvas(s, p2=True)
        medium.width, medium.height = 704, 360
        renderer(medium)
    result = canvas.finish(narrow, medium)
    ElementTree.fromstring(result)
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--png", type=Path, help="optional standalone 2x export")
    parser.add_argument(
        "--echarts-js", type=Path, help="opt in to offline interactive HTML using echarts@6.0.0"
    )
    args = parser.parse_args(argv)
    from .raster import RasterError, rasterize_html

    try:
        require(args.input.resolve() != args.output.resolve(), "input and output must differ")
        payload = json.loads(args.input.read_text(encoding="utf-8"))
        body = render_chart(**payload)
        if args.echarts_js:
            from .renderers.interactive import render_dashboard

            require(
                not args.png and args.output.suffix == ".html", "interactive output requires .html without PNG"
            )
            document = render_dashboard(ChartSpec.parse(payload), args.echarts_js)
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(document, encoding="utf-8")
            print(json.dumps({"status": "success", "renderer": "echarts@6.0.0", "output": str(args.output)}))
            return 0
        matrix = payload["chart_type"] in ("matrix_table","dual_ranked_bar")
        require(args.output.suffix == (".html" if matrix else ".svg"), "incorrect output extension")
        require(
            args.png is None
            or (not matrix and args.png.suffix == ".png" and payload.get("mode", "standalone") == "standalone"),
            "PNG requires standalone SVG",
        )
        args.output.parent.mkdir(parents=True, exist_ok=True)
        header = '<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><body>'
        html = header + body + "</body></html>"
        receipt = {"status": "success", "chart_type": payload["chart_type"], "output": str(args.output)}
        if args.png:
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "chart.html"
                path.write_text(html, encoding="utf-8")
                receipt["png"] = rasterize_html(path, args.png)
        args.output.write_text(html if matrix else body, encoding="utf-8")
        print(json.dumps(receipt, ensure_ascii=False))
        return 0
    except (
        ValueError,
        TypeError,
        AttributeError,
        ArithmeticError,
        KeyError,
        OSError,
        ElementTree.ParseError,
        RasterError,
    ) as e:
        print(
            json.dumps(
                {
                    "status": "error",
                    "errors": [{"code": getattr(e, "code", "INVALID_CHART"), "message": str(e)}],
                },
                ensure_ascii=False,
            )
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
