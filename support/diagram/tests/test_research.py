"""Diagram V2 contract, data semantics and report delivery regression."""

import json
from pathlib import Path
from xml.etree import ElementTree as ET

import pytest

from support.diagram.registry import main, render_chart
from support.diagram.spec import Metric, number
from support.diagram.theme import SERIES, DELTA, STATUS, delta_color
from support.reports.launch_comparison import check_contract, metric_names
from support.reports.render_html_report import render_report


def chart(kind="grouped_bar", **fields):
    return dict(
        dict(
            chart_type=kind,
            title="A & B",
            source_note="<数据>",
            categories=["A", "B"],
            metric=dict(metric_type="composition", unit="%", denominator="组内样本"),
            series=[
                dict(key="M0", role="baseline", values=[65, 35]),
                dict(key="M1", role="current", values=[47.6, 52.4]),
            ],
        ),
        **fields,
    )


def test_defaults_and_shared_scale():
    spec = chart()
    svg = render_chart(**spec)
    root = ET.fromstring(svg)
    assert root.get("viewBox").startswith("0 0 1040 ")
    assert "A &amp; B" in svg and "&lt;数据&gt;" in svg and "组内样本" in svg
    bars = [e for e in root.findall("{*}rect") if e.get("height") == "14"]
    assert [r.get("fill") for r in bars[:2]] == [SERIES["baseline"], SERIES["current"]]
    assert float(bars[0].get("width")) / float(bars[1].get("width")) == pytest.approx(65 / 47.6, rel=1e-5)
    assert not any(
        e.text == spec["title"] for e in ET.fromstring(render_chart(**spec, mode="embedded")).findall("{*}text")
    )
    assert 'width="560"' in render_chart(**spec, layout="compact")


@pytest.mark.parametrize("flag", ["shared_scale", "shared_bins", "shared_categories", "zero_baseline"])
def test_inconsistent_comparisons_rejected(flag):
    with pytest.raises(ValueError):
        render_chart(**chart(**{flag: False}))


def test_no_cross_dimension_sum():
    spec = chart("grouped_ranked_bar")
    spec["series"][0]["values"] = [100, 100]
    with pytest.raises(ValueError, match="100%"):
        render_chart(**spec)
    spec["metric"]["metric_type"] = "independent_rate"
    spec["series"][1]["values"] = [None, 0]
    svg = render_chart(**spec)
    assert "200" not in ET.fromstring(svg).find("{*}desc").text
    assert "—" in svg and ">0%</text>" in svg


def test_semantics_and_formatting():
    assert number(-6.35, "pp", change=True) == "↓6.4pp"
    assert number(5.87, "%", change=True) == "↑5.9%"
    assert number(4124, "", 0) == "4,124"
    assert number(None) == "—" and number(0) == "0"
    assert STATUS["FAIL"] == DELTA[-1] == delta_color(1, "performance", "lower")
    assert delta_color(-5, "series") == SERIES["current"]
    with pytest.raises(ValueError):
        delta_color(2, "performance")
    with pytest.raises(ValueError):
        Metric("%", "percentage_point").validate()
    m = Metric("%", "conversion_rate", denominator="支付").validate()
    counts = dict(numerator=[2, 0], denominator=[5, 0])
    m.check_values(counts, [40, None])
    for bad in ([40, 0], [41, None], [True, None], [float("nan"), None]):
        with pytest.raises(ValueError):
            m.check_values(counts, bad)


def test_stack_is_composition_per_category():
    s = chart("stacked_100")
    with pytest.raises(ValueError):
        render_chart(**s)
    s["series"][1]["values"] = [35, 65]
    assert "65.0%" in render_chart(**s)


def test_bins_are_shared():
    s = chart("comparison_histogram", bins=[0, 2])
    assert "47.6%" in render_chart(**s)
    s["bins"] = [2, 0]
    with pytest.raises(ValueError):
        render_chart(**s)


@pytest.mark.parametrize(
    "kind", ["compare_line", "diverging_bar", "dumbbell", "kpi_comparison", "matrix_table"]
)
def test_embedded_components(kind):
    spec = chart(kind, mode="embedded")
    if kind == "diverging_bar":
        spec.update(
            series=[dict(key="差值", role="current", values=[-2.3, 4.9])],
            metric=dict(metric_type="percentage_point", unit="pp"),
        )
    if kind == "kpi_comparison":
        spec["categories"] = ["复购"]
        spec["metric"]["metric_type"] = "independent_rate"
        for r in spec["series"]:
            r["values"] = r["values"][:1]
    if kind == "matrix_table":
        for r in spec["series"]:
            r["metric"] = spec["metric"]
    out = render_chart(**spec, responsive=True)
    assert out == render_chart(**spec, responsive=True)
    assert "A &amp; B" in out and "<script" not in out
    if kind == "kpi_comparison":
        assert "↓17.4pp" in out
    if kind == "diverging_bar":
        assert DELTA[-1] in out and DELTA[1] in out


def test_funnel_cli(tmp_path, capsys):
    example = Path(__file__).resolve().parents[1] / "examples/indexed_funnel.json"
    target = tmp_path / "chart.svg"
    assert main(["--input", str(example), "--output", str(target)]) == 0
    assert json.loads(capsys.readouterr().out)["status"] == "success"
    assert "↓75.0%" in target.read_text() and not list(tmp_path.glob("*.png"))
    spec = json.loads(example.read_text())
    spec["series"][0]["values"][0] = 0
    assert "—" in render_chart(**spec)


def test_report_assets_and_status():
    html = render_report({})
    assert html.count("data:image/png;base64,") == 2 and "<style>" in html and "<link " not in html
    dev = render_report({}, build="development")
    assert "report_style.css" in dev and "data:image" not in dev
    assert len(metric_names()) == 21
    with pytest.raises(ValueError):
        check_contract({"status": "error", "summary_json": {}})
    with pytest.raises(ValueError):
        check_contract({"status": "error"})


def test_gallery_coverage_and_waterfall():
    from support.diagram.gallery import examples, gallery_html
    from support.diagram.registry import COMPONENTS

    samples = {x["chart_type"]: x for x in examples()}
    assert samples.keys() == COMPONENTS.keys()
    html = gallery_html()
    assert html.count("<figure>") == len(samples) and "<script" not in html
    bridge = samples["waterfall"]
    assert "135 单" in render_chart(**bridge)
    bridge["series"][0]["values"][0] = None
    with pytest.raises(ValueError):
        render_chart(**bridge)
    assert "—" in render_chart(**samples["heatmap"])


def test_echarts_is_explicit_and_bundle_is_pinned(tmp_path):
    from support.diagram.renderers.interactive import options, render_dashboard
    from support.diagram.spec import ChartSpec

    s = ChartSpec.parse(chart("compare_line"))
    option = options(s)
    assert option["xAxis"]["data"] == s.categories
    assert option["series"][1]["itemStyle"]["color"] == SERIES["current"]
    assert option["series"][0]["data"] == [65, 35]
    script = tmp_path / "echarts.min.js"
    script.write_text("unverified script", encoding="utf-8")
    with pytest.raises(ValueError, match="echarts@6.0.0"):
        render_dashboard(s, script)


def test_dual_ranking_modes():
    import pandas as pd
    from support.diagram.dual_ranked_bar import dual_ranked_bar

    frame = pd.DataFrame(
        [
            ("M0", "外饰", "黑", 43),
            ("M0", "外饰", "灰", 57),
            ("M1", "外饰", "黑", 30),
            ("M1", "外饰", "蓝", 20),
            ("M1", "内饰", "<白>", 4),
        ],
        columns=["g", "f", "k", "n"],
    )
    args = dict(data=frame, group="g", facet="f", category="k", value="n")
    out = dual_ranked_bar(**args)
    assert out.index(">灰<") < out.index(">黑<") < out.index(">蓝<")
    assert "--share:60.0000000000%" in out and "&lt;白&gt;" in out
    assert "样本 100" in out and "样本 50" in out and "样本 —" in out
    with pytest.raises(ValueError):
        dual_ranked_bar(**args, show_delta=True)
    aligned = dual_ranked_bar(**args, rank_mode="aligned", show_delta=True)
    assert "↑17.0pp" in aligned and aligned.count("pp</div>") == 1
    with pytest.raises(ValueError):
        dual_ranked_bar(**args, scale_domain=(0, 0.6))
    with pytest.raises(ValueError):
        dual_ranked_bar(**dict(args, data=pd.concat([frame, frame])))


def test_gallery_p2_is_scoped():
    from support.diagram.gallery import gallery_html
    from support.diagram.theme import P2_COLORS

    legacy = render_chart(**chart())
    html = gallery_html()
    assert html.count("<figure>") == 13
    assert 'class="rr-medium"' in html and '--medium-h:' in html
    assert 'border-bottom:3px solid ' + P2_COLORS["series.current"] in html
    for role in ("current", "baseline"):
        assert f'fill="{P2_COLORS["series."+role]}"' in html
        assert f'fill="{SERIES[role]}"' in legacy
    assert render_chart(**chart()) == legacy
