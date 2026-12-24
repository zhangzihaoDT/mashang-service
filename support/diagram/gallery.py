"""Generate and verify the Diagram V2 synthetic component gallery."""

import argparse
from html import escape
import json
from pathlib import Path

from .registry import COMPONENTS, render_chart
from .quality import check_report
from .theme import p2_css, P2_TYPE
from support.reports.render_html_report import report_assets

HERE = Path(__file__).parent


def examples():
    quantity = dict(unit="单", precision=0)
    share = dict(unit="%", metric_type="composition", denominator="各组订单")

    def series(a, b):
        return [dict(key="基期", role="baseline", values=a), dict(key="本期", role="current", values=b)]

    common = dict(
        categories=["甲", "乙", "丙"],
        metric=quantity,
        series=series([62, 25, 13], [45, 35, 20]),
        source_note="演示数据",
    )

    def make(kind, title, **fields):
        return dict(common, chart_type=kind, title=title, **fields)

    yield make(
        "compare_line", "同窗口趋势", categories=["D1", "D2", "D3"], series=series([23, 56, 78], [17, 32, 68])
    )
    yield make("grouped_bar", "同类别数量")
    yield make(
        "grouped_ranked_bar",
        "独立选装率排名",
        metric=dict(share, metric_type="independent_rate", denominator="各维度已知样本"),
        series=series([83, 74, 62], [95, 78, 68]),
    )
    yield make(
        "comparison_histogram",
        "同分箱分布",
        categories=["0–1 天", "1–7 天", "≥7 天"],
        bins=[0, 1, 7],
        metric=share,
    )
    yield dict(
        common,
        chart_type="faceted_frequency_distribution",
        title="分面频率分布",
        categories=["0–1 天", "1–3 天", "3–7 天", "7–14 天", "14–30 天", "30–90 天", "≥90 天"],
        series=series(
            [22.4163, 13.5614, 18.8743, 31.6351, 4.9733, 6.0408, 2.4988],
            [13.9489, 7.3674, 23.7721, 27.1120, 7.6621, 12.5737, 7.5639],
        ),
        metric=share,
        bins=[0, 1, 3, 7, 14, 30, 90],
        medians=[6.451, 7.854],
        median_unit="天",
        sample_sizes=[4122, 1018],
        x_label="按 24 小时折算的等待天数（分箱）",
    )
    yield make(
        "diverging_bar",
        "占比差异",
        series=[dict(key="变化", role="current", values=[-2.8, 2.8, 0])],
        metric=dict(unit="pp", metric_type="percentage_point"),
    )
    yield make("dumbbell", "两组份额", metric=share)
    yield make("bullet", "主条形与参照", series=series([62, 25, 13], [45, 35, 20]))
    yield make("kpi_comparison", "单指标对比", categories=["锁单"], series=series([1250], [863]))
    yield make(
        "stacked_100",
        "类别内构成",
        series=series([62, 25, 13], [38, 75, 87]),
        metric=dict(share, denominator="各类别订单"),
    )
    yield json.loads((HERE / "examples/indexed_funnel.json").read_text(encoding="utf-8"))
    yield make(
        "matrix_table",
        "交叉矩阵",
        metric=dict(quantity, name="类别"),
        series=[dict(row, metric=quantity) for row in common["series"]],
    )
    yield make(
        "waterfall",
        "变化贡献",
        categories=["期初", "渠道甲", "渠道乙", "渠道丙"],
        series=[dict(key="贡献", role="current", values=[130, -25, 40, -10])],
    )
    yield make(
        "heatmap",
        "门店时段分布",
        categories=["上午", "下午", "晚间"],
        series=series([14, 48, 26], [22, None, 12]),
    )

    yield dict(
        chart_type="dual_ranked_bar",
        title="双列排名条形图",
        group="generation",
        facet="type",
        category="option",
        value="count",
        source_note="演示数据，独立排名。",
        data=[
            dict(generation=g, type="内饰", option=k, count=v)
            for g, k, v in [
                ("基期", "深灰", 55),
                ("基期", "浅灰", 45),
                ("本期", "象灰", 90),
                ("本期", "黑色", 10),
            ]
        ],
    )


GUIDE = {
    "compare_line": "横轴为同一观察窗口。虚线表示基期，实线表示本期。",
    "grouped_bar": "同一类目共用零点和刻度，直接比较两期数量。",
    "grouped_ranked_bar": "按本期选装率降序排列。各项独立计算，不能相加。",
    "comparison_histogram": "两期共用分箱边界，每期占比合计为 100%。",
    "faceted_frequency_distribution": "每期一个面板，共用分箱与纵轴刻度；虚线标出该期中位数所在的位置。",
    "diverging_bar": "本期减基期。向左为下降，向右为上升，单位为百分点。",
    "dumbbell": "连线表示同一类目两期份额之间的距离。数值按基期、本期排列。",
    "bullet": "以本期条形为主，条形长度决定排序；基期竖线仅作参照，缺失不补零。",
    "kpi_comparison": "变化量由两期原始值相减得到，箭头表示数值方向。",
    "stacked_100": "每行合计为 100%。数字从左到右依次对应基期和本期。",
    "matrix_table": "按行查找类目，按列对照两期数量。",
    "waterfall": "从期初出发，依次累加各渠道的增减量得到期末值。",
    "dual_ranked_bar": "适用于两期选项不同的配置偏好比较。",
}

GALLERY_CSS = """
@container (704px <= width < 1040px) {
  .gallery .rr-responsive[width="1040"] {width:704px;height:var(--medium-h)}
  .gallery .rr-responsive .rr-small {display:none}
  .gallery .rr-responsive .rr-medium {display:inline}
}
body.gallery {color:var(--text-primary);line-height:1.6}
.gallery main {max-width:1088px}
.gallery h1 {color:var(--brand-primary);font-size:30px;margin:48px 0 4px}
.gallery .intro {color:var(--text-secondary);font-size:15px;margin-bottom:36px}
.gallery figure {margin:0;padding:32px 0;border-top:1px solid var(--grid-default)}
.gallery figcaption {display:flex;align-items:baseline;flex-wrap:wrap;gap:6px 18px;
  color:var(--text-primary);font-size:var(--title-size);font-weight:600;margin-bottom:24px}
.gallery figcaption span {order:2;color:var(--text-secondary);font-size:12px;font-weight:400}
.gallery .rr-note {font-size:12px;color:var(--text-secondary);margin-top:20px}
.gallery .rr-matrix :is(th,td) {font-size:14px;color:var(--text-primary);border-color:var(--grid-default);background:white}
.gallery .rr-matrix thead th {font-weight:500;letter-spacing:0}
.gallery .dual-rank {font-family:inherit;color:inherit}
.gallery .dual-rank h4 {font-size:14px;border-color:var(--grid-default)}
.gallery .dual-cell {background:none;box-shadow:none;isolation:isolate;position:relative}
.gallery .dual-cell::before {content:"";position:absolute;inset:0 auto 0 0;width:var(--share);z-index:-1;
  background:var(--series-baseline-bg)}
.gallery .dual-cell:nth-child(2)::before {background:var(--series-current);opacity:.24}
.gallery .dual-head {border-bottom:3px solid var(--series-baseline)}
.gallery .dual-head:nth-child(2) {border-color:var(--series-current)}
.gallery .dual-cell small {color:var(--text-primary)}
.gallery :is(.dual-head span,.dual-note) {color:var(--text-secondary)}
@media(max-width:600px){
.gallery main {padding:0 12px}
.gallery h1 {font-size:24px;margin-top:26px}
.gallery figcaption span {width:100%}
.gallery .rr-matrix :is(th,td) {padding:8px 5px}
}
"""


def gallery_html():
    samples = list(examples())
    if {s["chart_type"] for s in samples} != set(COMPONENTS):
        raise ValueError("gallery is incomplete")
    css = report_assets(None)["report_css"]
    css += GALLERY_CSS
    style = p2_css() + f";--title-size:{P2_TYPE['title'][0]}px"
    body = []
    for s in samples:
        graphic = render_chart(**s, mode="embedded", responsive=True, p2=True)
        body.append(
            f"<figure><figcaption><span>{escape(s['chart_type'])}</span>{escape(s['title'])}</figcaption>"
            f'<div class="rr-plot">{graphic}</div><p class="rr-note">{escape(GUIDE.get(s["chart_type"], s["source_note"]))}</p></figure>'
        )
    return (
        '<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>Mashang Diagram V2</title>'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f'<style>{css}</style><body class="gallery" style="{escape(style)}"><main class="container"><article class="rr">'
        "<h1>Raccoon Research · Diagram V2</h1><p class=intro>图表组件库　 /　 15 种图表　 ·　 两期对比以灰色标记基期，橙色突出本期。全部使用演示数据。</p>"
        + "".join(body)
        + "</article></main></body></html>"
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--baseline", type=Path, help="compare to a previously reviewed gallery receipt")
    args = parser.parse_args()
    try:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(gallery_html(), encoding="utf-8")
        receipt = check_report(args.output, len(COMPONENTS), capture=True)
        if args.baseline:
            previous = json.loads(args.baseline.read_text(encoding="utf-8"))
            receipt["changed"] = [
                key for key, value in receipt["pixels"].items() if previous["pixels"].get(key) != value
            ]
        receipt["status"] = "error" if receipt.get("changed") else "success"
        print(json.dumps(receipt))
        return int(receipt["status"] != "success")
    except (ValueError, KeyError, OSError, RuntimeError) as e:
        print(json.dumps({"status": "error", "errors": [str(e)]}))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
