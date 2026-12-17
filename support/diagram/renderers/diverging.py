"""Static inline-SVG renderer for a single-series diverging bar chart.

Positive and negative values extend from one shared zero baseline. Positive
and negative fill semantics reuse the project report colours already exposed
by the theme; zero remains a real, explicitly labelled observation rather
than a missing bar. This renderer only draws values already present in the
validated contract.
"""

from __future__ import annotations

import hashlib
import html
import math
import re
import textwrap
from typing import Optional

from support.diagram.renderers.line import nice_step
from support.diagram.schemas import DivergingBarChart
from support.diagram.theme import DEFAULT_THEME, DumbbellTheme

VIEW_W = 1040
MARGIN_X = 48
LEFT = 214
RIGHT = 102
ROW_H = 40
BAR_H = 22

KIND_LABEL = {
    "percentage": "百分比（%）",
    "percentage_point": "百分点",
    "absolute": "绝对数值",
}


def _esc(value: object) -> str:
    return html.escape(str(value), quote=True)


def diverging_slug(chart: DivergingBarChart) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", (chart.title or "diverging-bar").lower()).strip("-")
    digest = hashlib.sha1(
        (
            chart.title
            + "|"
            + "|".join(chart.categories)
            + "|"
            + "|".join(str(value) for value in chart.values)
        ).encode("utf-8")
    ).hexdigest()[:8]
    return f"{base[:40] or 'diverging-bar'}-{digest}"


def format_value(chart: DivergingBarChart, value: float) -> str:
    suffix = chart.display_suffix()
    if value == 0:
        return f"0{suffix}"
    sign = "-" if value < 0 else "+"
    return f"{sign}{abs(value):,.{chart.decimals}f}{suffix}"


def _tick_value(chart: DivergingBarChart, value: float) -> str:
    if abs(value) < 1e-12:
        value = 0.0
    return f"{value:,.{chart.decimals}f}{chart.display_suffix()}"


def axis_domain(chart: DivergingBarChart) -> tuple[float, float, float]:
    low = min(0.0, *chart.values)
    high = max(0.0, *chart.values)
    if high == low:
        return -1.0, 1.0, 0.5
    step = nice_step(high - low)
    low = math.floor(low / step) * step
    high = math.ceil(high / step) * step
    if high <= low:
        high = low + step
    return low, high, step


def x_for(chart: DivergingBarChart, value: float, low: float, high: float) -> float:
    plot_width = VIEW_W - LEFT - RIGHT
    return LEFT + (value - low) / (high - low) * plot_width


def _description(chart: DivergingBarChart) -> str:
    counts = chart.sign_counts()
    return (
        f"正负变化条形图：{chart.title or 'Diverging Bar'}。"
        f"{len(chart.categories)} 个类别；{counts['positive']} 个正值、"
        f"{counts['negative']} 个负值、{counts['zero']} 个零值；"
        f"指标口径为{KIND_LABEL[chart.value_kind]}。"
    )


def render_diverging_bar_svg(
    chart: DivergingBarChart,
    theme: Optional[DumbbellTheme] = None,
) -> str:
    chart.validate()
    theme = theme or DEFAULT_THEME
    prefix = diverging_slug(chart)
    low, high, step = axis_domain(chart)
    ticks: list[float] = []
    tick = low
    while tick <= high + step * 1e-6 and len(ticks) <= 14:
        ticks.append(tick)
        tick += step

    n = len(chart.categories)
    plot_top = 118
    baseline = plot_top + n * ROW_H
    source_lines = textwrap.wrap(
        chart.source_note or "Source: 未标注", width=108
    ) or ["Source: 未标注"]
    source_y = baseline + 62
    height = source_y + len(source_lines) * 16 + 12

    zero_x = x_for(chart, 0.0, low, high)
    out: list[str] = [
        f'<svg viewBox="0 0 {VIEW_W} {height}" xmlns="http://www.w3.org/2000/svg" '
        f'role="img" aria-labelledby="{prefix}-title {prefix}-desc">',
        f'<title id="{prefix}-title">{_esc(chart.title or "Diverging Bar")}</title>',
        f'<desc id="{prefix}-desc">{_esc(_description(chart))}</desc>',
        f'<rect width="100%" height="100%" fill="{theme.paper}"/>',
        f'<text x="{MARGIN_X}" y="42" font-size="24" font-weight="600" '
        f'font-family="{_esc(theme.font_serif)}" fill="{theme.ink}">'
        f'{_esc(chart.title or "Diverging Bar")}</text>',
    ]
    if chart.subtitle:
        out.append(
            f'<text x="{MARGIN_X}" y="68" font-size="13" fill="{theme.muted}">'
            f'{_esc(chart.subtitle)}</text>'
        )

    top_label = (
        f"{chart.value_label} · 口径：{KIND_LABEL[chart.value_kind]}"
        if chart.value_label
        else f"口径：{KIND_LABEL[chart.value_kind]}"
    )
    out.append(
        f'<text x="{MARGIN_X}" y="100" font-size="12" font-weight="600" '
        f'fill="{theme.ink_strong}">{_esc(top_label)}</text>'
    )

    # Shared grid and zero baseline. The baseline gets a stable marker for tests.
    for tick in ticks:
        x = x_for(chart, tick, low, high)
        out.append(
            f'<line x1="{x:.1f}" y1="{plot_top - 8}" x2="{x:.1f}" y2="{baseline}" '
            f'stroke="{theme.rule}" stroke-width="1"/>'
        )
        out.append(
            f'<text x="{x:.1f}" y="{baseline + 22:.1f}" text-anchor="middle" '
            f'font-size="11" fill="{theme.muted}">{_esc(_tick_value(chart, tick))}</text>'
        )
    out.append(
        f'<line data-role="zero-baseline" x1="{zero_x:.1f}" y1="{plot_top - 8}" '
        f'x2="{zero_x:.1f}" y2="{baseline}" stroke="{theme.ink_strong}" '
        f'stroke-width="1.5"/>'
    )

    legend_x = VIEW_W - RIGHT - 155
    for label, colour in (("正值", theme.positive), ("负值", theme.negative)):
        out.append(
            f'<rect x="{legend_x}" y="88" width="11" height="11" rx="2" '
            f'fill="{colour}"/>'
        )
        out.append(
            f'<text x="{legend_x + 16}" y="98" font-size="11" '
            f'fill="{theme.ink_strong}">{label}</text>'
        )
        legend_x += 70

    for index, category in enumerate(chart.categories):
        value = chart.values[index]
        cy = plot_top + index * ROW_H + ROW_H / 2
        top = cy - BAR_H / 2
        out.append(
            f'<text x="{LEFT - 12}" y="{cy + 4:.1f}" text-anchor="end" '
            f'font-size="12.5" font-weight="600" fill="{theme.ink_strong}">'
            f'{_esc(category)}</text>'
        )
        if value > 0:
            x = zero_x
            width = x_for(chart, value, low, high) - zero_x
            fill = theme.positive
            label_x = x + width + 8
            anchor = "start"
            label_fill = theme.positive
        elif value < 0:
            x = x_for(chart, value, low, high)
            width = zero_x - x
            fill = theme.negative
            label_x = x - 8
            anchor = "end"
            label_fill = theme.negative
        else:
            x, width, fill = zero_x, 0.0, theme.muted
            label_x, anchor, label_fill = zero_x + 8, "start", theme.ink_strong
            out.append(
                f'<circle data-role="zero-marker" cx="{zero_x:.1f}" cy="{cy:.1f}" '
                f'r="3.2" fill="{theme.muted}"/>'
            )
        if value != 0:
            out.append(
                f'<rect x="{min(x, x + width):.1f}" y="{top:.1f}" '
                f'width="{max(width, 0.0):.1f}" height="{BAR_H}" '
                f'fill="{fill}" data-value="{value}">'
                f'<title>{_esc(category)}: {_esc(format_value(chart, value))}</title>'
                f'</rect>'
            )
        out.append(
            f'<text x="{label_x:.1f}" y="{cy + 4:.1f}" text-anchor="{anchor}" '
            f'font-size="12.5" font-weight="600" fill="{label_fill}">'
            f'{_esc(format_value(chart, value))}</text>'
        )

    out.append(
        f'<line x1="{LEFT}" y1="{baseline}" x2="{VIEW_W - RIGHT}" y2="{baseline}" '
        f'stroke="{theme.rule_solid}" stroke-width="1"/>'
    )
    if chart.value_label:
        out.append(
            f'<text x="{(LEFT + VIEW_W - RIGHT) / 2:.1f}" y="{baseline + 44:.1f}" '
            f'text-anchor="middle" font-size="11" fill="{theme.muted}">'
            f'{_esc(chart.value_label)}</text>'
        )
    for index, line in enumerate(source_lines):
        out.append(
            f'<text x="{MARGIN_X}" y="{source_y + index * 16:.1f}" '
            f'font-size="10" fill="{theme.muted}">{_esc(line)}</text>'
        )
    out.append("</svg>")
    return "".join(out)


def _table_html(chart: DivergingBarChart, theme: DumbbellTheme) -> str:
    rows = "".join(
        f'<tr><th scope="row">{_esc(category)}</th>'
        f'<td class="num">{_esc(format_value(chart, value))}</td></tr>'
        for category, value in zip(chart.categories, chart.values)
    )
    return (
        '<div class="table-wrap"><table>'
        f'<thead><tr><th>{_esc(chart.category_label)}</th>'
        f'<th>{_esc(chart.value_label or "变化")}</th></tr></thead>'
        f'<tbody>{rows}</tbody></table></div>'
    )


def render_diverging_bar_html(
    chart: DivergingBarChart,
    theme: Optional[DumbbellTheme] = None,
) -> str:
    theme = theme or DEFAULT_THEME
    chart.validate()
    svg = render_diverging_bar_svg(chart, theme)
    title = chart.title or "Diverging Bar"
    subtitle = chart.subtitle or "正负变化围绕零基准线展开"
    source = chart.source_note or "Source: 未标注"
    table = _table_html(chart, theme)
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{_esc(title)}</title>
  <style>
    *, *::before, *::after {{ box-sizing: border-box; margin: 0; padding: 0; }}
    body {{ background: {theme.paper}; color: {theme.ink_strong};
      font-family: {theme.font_sans}; min-height: 100vh; display: flex;
      justify-content: center; padding: 48px 32px; }}
    .frame {{ width: 100%; max-width: 1100px; }}
    .eyebrow {{ font-family: {theme.font_mono}; font-size: 11px; font-weight: 500;
      letter-spacing: 0.18em; text-transform: uppercase; color: {theme.muted};
      margin-bottom: 8px; }}
    h1 {{ font-family: {theme.font_serif}; font-size: 28px; font-weight: 400;
      letter-spacing: -0.02em; line-height: 1.2; color: {theme.ink};
      margin-bottom: 8px; }}
    .subtitle {{ font-size: 13px; color: {theme.muted}; margin-bottom: 24px; }}
    .chart {{ width: 100%; overflow-x: auto; }}
    .chart svg {{ width: 100%; min-width: 760px; display: block; }}
    .table-wrap {{ overflow-x: auto; margin-top: 24px; }}
    table {{ width: 100%; border-collapse: collapse; font-size: 12.5px; }}
    th, td {{ padding: 8px 10px; border-bottom: 1px solid {theme.rule};
      text-align: left; }}
    th {{ color: {theme.ink}; font-weight: 600; }}
    td.num {{ text-align: right; font-variant-numeric: tabular-nums; }}
    footer {{ margin-top: 24px; padding-top: 12px; border-top: 1px solid
      {theme.rule}; font-family: {theme.font_mono}; font-size: 10px;
      color: {theme.muted}; }}
  </style>
</head>
<body>
  <div class="frame">
    <p class="eyebrow">Diverging Bar · Diagram</p>
    <h1>{_esc(title)}</h1>
    <p class="subtitle">{_esc(subtitle)}</p>
    <div class="chart">
{svg}
    </div>
    {table}
    <footer>{_esc(source)}</footer>
  </div>
</body>
</html>
"""


__all__ = [
    "KIND_LABEL",
    "axis_domain",
    "diverging_slug",
    "format_value",
    "render_diverging_bar_html",
    "render_diverging_bar_svg",
    "x_for",
]
