"""Optional offline ECharts delivery. No browser, network or package installation at build time."""

from hashlib import sha256
from html import escape
import json

from ..spec import require
from ..theme import SERIES, DEFAULT_THEME

# echarts@6.0.0/dist/echarts.min.js, Apache-2.0. Retain the upstream license header.
BUNDLE_SHA256 = "baa8dfe7e1d9336b98e8986ba7e20ea15e7cdbea1ef42a59d59478632fa45a1d"


def options(s):
    require(
        s.chart_type in ("compare_line", "grouped_bar", "grouped_ranked_bar", "stacked_100"),
        "unsupported interactive chart_type",
    )
    require(s.mode == "standalone", "interactive output requires standalone mode")
    line = s.chart_type == "compare_line"
    rows = []
    for r in s.series:
        item = dict(
            name=r["key"],
            type="line" if line else "bar",
            data=r["values"],
            itemStyle=dict(color=SERIES[r["role"]]),
        )
        if line:
            item["lineStyle"] = dict(type="solid" if r["role"] == "current" else "dashed")
        if s.chart_type == "stacked_100":
            item["stack"] = "composition"
        rows.append(item)
    category = dict(type="category", data=s.categories)
    numeric = dict(type="value", min=0, name=s.metric.unit)
    return dict(
        animation=False,
        aria=dict(enabled=True),
        legend=dict(top=5),
        tooltip=dict(trigger="axis", renderMode="richText", confine=True),
        grid=dict(left=30, right=42, top=78, bottom=58, containLabel=True),
        xAxis=category if line else numeric,
        yAxis=numeric if line else dict(category, inverse=True),
        dataZoom=[dict(type="slider", **({"xAxisIndex": 0} if line else {"yAxisIndex": 0}))],
        series=rows,
    )


def render_dashboard(s, bundle):
    opt = options(s)
    library = bundle.read_bytes()
    require(
        sha256(library).hexdigest() == BUNDLE_SHA256, "expected unmodified echarts@6.0.0 dist/echarts.min.js"
    )
    data = json.dumps(opt, ensure_ascii=False, allow_nan=False).replace("<", r"\u003c")
    title = escape(s.title)
    unit = json.dumps(s.metric.unit).replace("<", r"\u003c")
    return f"""<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title><style>body{{font:14px {DEFAULT_THEME.font_sans};color:{DEFAULT_THEME.ink_strong};
max-width:1040px;margin:auto;padding:20px}}#plot{{height:70vh;min-height:400px}}</style>
<h1>{title}</h1><p>{escape(s.subtitle)}</p><div id="plot"></div>
<p>{escape(s.source_note)} {escape(s.metric.denominator)}</p>
<script>{library.decode("utf-8")}</script>
<script>const plot=echarts.init(document.getElementById("plot"),null,{{renderer:"svg"}});
const option={data};
option.tooltip.valueFormatter=v=>v==null?"—":v.toLocaleString("en-US",{{maximumFractionDigits:{s.metric.precision}}})+
{unit};
plot.setOption(option); window.addEventListener("resize",()=>plot.resize());</script></html>"""
