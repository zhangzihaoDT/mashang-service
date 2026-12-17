"""Static inline-SVG renderer for project-owned ranked bars.

This is deliberately a small numeric chart primitive: horizontal bars in a
ranked order, optionally one-level stacked series. It is not a general layout
framework and does not aggregate or hide categories; the Result Contract
adapter makes those decisions explicitly and writes them into its contract.
"""

from __future__ import annotations

import hashlib
import html
import math
import re
import textwrap
from typing import Optional

from support.diagram.renderers.line import OWN_STYLE, PEER_STYLES, nice_step
from support.diagram.schemas import RankedBarChart
from support.diagram.theme import DEFAULT_THEME, DumbbellTheme

VIEW_W = 1040
MARGIN_X = 48
LEFT = 200
RIGHT = 92
ROW_H = 42
BAR_H = 24

# Reuse the existing chart palette rather than introducing a third theme.
SERIES_COLORS = [OWN_STYLE["color"], *[item["color"] for item in PEER_STYLES]]


def _esc(value: object) -> str:
    return html.escape(str(value), quote=True)


def bar_slug(chart: RankedBarChart) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", (chart.title or "ranked-bar").lower()).strip("-")
    digest = hashlib.sha1(
        (
            chart.title
            + "|"
            + "|".join(chart.categories)
            + "|"
            + "|".join(item.name for item in chart.series)
        ).encode("utf-8")
    ).hexdigest()[:8]
    return f"{base[:40] or 'ranked-bar'}-{digest}"


def _format_value(chart: RankedBarChart, value: float) -> str:
    return f"{value:,.{chart.decimals}f}{chart.value_suffix}"


def _axis_domain(chart: RankedBarChart) -> tuple[float, float, float]:
    _, data_max = chart.value_bounds()
    if data_max <= 0:
        return 0.0, 1.0, 1.0
    step = nice_step(data_max, 5)
    if not math.isfinite(step) or step <= 0:
        step = 1.0
    high = math.ceil(data_max / step) * step
    return 0.0, high, step


def _ticks(high: float, step: float) -> list[float]:
    values: list[float] = []
    tick = 0.0
    while tick <= high + step * 1e-6 and len(values) <= 14:
        values.append(tick)
        tick += step
    return values


def _series_color(index: int) -> str:
    return SERIES_COLORS[index % len(SERIES_COLORS)]


def _header_lines(chart: RankedBarChart) -> list[str]:
    title = chart.title or "Ranked Bar"
    subtitle = chart.subtitle or ""
    return [line for line in [title, subtitle] if line]


def _svg_header(chart: RankedBarChart, prefix: str, height: int, theme: DumbbellTheme) -> list[str]:
    out: list[str] = [
        f'<svg viewBox="0 0 {VIEW_W} {height}" xmlns="http://www.w3.org/2000/svg" '
        f'role="img" aria-labelledby="{prefix}-title {prefix}-desc">',
        f'<title id="{prefix}-title">{_esc(chart.title or "Ranked Bar")}</title>',
        f'<desc id="{prefix}-desc">{_esc(ranked_bar_description(chart))}</desc>',
        f'<rect width="100%" height="100%" fill="{theme.paper}"/>',
    ]
    title = chart.title or "Ranked Bar"
    out.append(
        f'<text x="{MARGIN_X}" y="44" font-size="24" font-weight="600" '
        f'font-family="{theme.font_serif}" fill="{theme.ink}">{_esc(title)}</text>'
    )
    if chart.subtitle:
        out.append(
            f'<text x="{MARGIN_X}" y="72" font-size="13" fill="{theme.muted}">'
            f'{_esc(chart.subtitle)}</text>'
        )
    return out


def ranked_bar_description(chart: RankedBarChart) -> str:
    totals = chart.category_totals()
    series = "、".join(item.name for item in chart.series)
    return (
        f"排名条形图：{chart.title or 'Ranked Bar'}。"
        f"{len(chart.categories)} 个类别，{series}；"
        f"合计 {sum(totals):,.{chart.decimals}f}。"
    )


def render_ranked_bar_svg(
    chart: RankedBarChart,
    theme: Optional[DumbbellTheme] = None,
) -> str:
    chart.validate()
    theme = theme or DEFAULT_THEME
    prefix = bar_slug(chart)
    low, high, step = _axis_domain(chart)
    ticks = _ticks(high, step)
    totals = chart.category_totals()
    n = len(chart.categories)
    multi = len(chart.series) > 1
    plot_top = 120 if multi else 106
    baseline = plot_top + n * ROW_H
    source_lines = textwrap.wrap(chart.source_note or "Source: 未标注", width=108) or ["Source: 未标注"]
    height = int(baseline + 66 + len(source_lines) * 16 + 12)
    out = _svg_header(chart, prefix, height, theme)

    # Legend (series are the only stack colors; one series needs no legend).
    if multi:
        lx = MARGIN_X
        for index, item in enumerate(chart.series):
            color = _series_color(index)
            out.append(
                f'<rect x="{lx}" y="88" width="14" height="14" rx="2" fill="{color}"/>'
            )
            out.append(
                f'<text x="{lx + 20}" y="100" font-size="12" fill="{theme.ink_strong}">'
                f'{_esc(item.name)}</text>'
            )
            lx += 34 + max(36, len(item.name) * 13)

    x0, x1 = LEFT, VIEW_W - RIGHT
    plot_w = x1 - x0
    scale = plot_w / high if high else plot_w

    # Vertical grid and axis ticks.
    for tick in ticks:
        x = x0 + tick * scale
        out.append(
            f'<line x1="{x:.1f}" y1="{plot_top - 10}" x2="{x:.1f}" y2="{baseline}" '
            f'stroke="{theme.rule}" stroke-width="1"/>'
        )
        out.append(
            f'<text x="{x:.1f}" y="{baseline + 22}" text-anchor="middle" '
            f'font-size="11" fill="{theme.muted}">{tick:,.0f}</text>'
        )
    out.append(
        f'<line x1="{x0}" y1="{plot_top - 10}" x2="{x0}" y2="{baseline}" '
        f'stroke="{theme.rule_solid}" stroke-width="1"/>'
    )
    out.append(
        f'<line x1="{x0}" y1="{baseline}" x2="{x1}" y2="{baseline}" '
        f'stroke="{theme.rule_solid}" stroke-width="1"/>'
    )
    if chart.value_label:
        out.append(
            f'<text x="{(x0 + x1) / 2:.1f}" y="{baseline + 43}" text-anchor="middle" '
            f'font-size="11" fill="{theme.muted}">{_esc(chart.value_label)}</text>'
        )

    # Bars. Category labels are left; totals are at the end of each bar.
    for i, category in enumerate(chart.categories):
        cy = plot_top + i * ROW_H + ROW_H / 2
        by = cy - BAR_H / 2
        if chart.highlight_category == category:
            out.append(
                f'<rect x="{MARGIN_X}" y="{cy - ROW_H / 2:.1f}" width="{VIEW_W - 2 * MARGIN_X}" '
                f'height="{ROW_H}" fill="{theme.accent_tint}" opacity="0.55"/>'
            )
        out.append(
            f'<text x="{x0 - 12}" y="{cy + 4:.1f}" text-anchor="end" font-size="12.5" '
            f'font-weight="600" fill="{theme.ink_strong}">{_esc(category)}</text>'
        )
        start = 0.0
        for j, item in enumerate(chart.series):
            value = item.values[i]
            width = value * scale
            if width > 0:
                color = _series_color(j)
                if not multi and chart.highlight_category == category:
                    fill, opacity, stroke = theme.accent, "0.22", theme.accent
                elif not multi:
                    fill, opacity, stroke = theme.ink, "0.10", theme.ink
                else:
                    fill, opacity, stroke = color, "0.82", theme.paper
                out.append(
                    f'<rect x="{x0 + start:.1f}" y="{by:.1f}" width="{width:.1f}" height="{BAR_H}" '
                    f'fill="{fill}" fill-opacity="{opacity}" stroke="{stroke}" stroke-width="1">'
                    f'<title>{_esc(item.name)} · {_esc(category)}: {_esc(_format_value(chart, value))}</title>'
                    f'</rect>'
                )
            start += width
        total = totals[i]
        end_x = x0 + total * scale + 8
        out.append(
            f'<text x="{end_x:.1f}" y="{cy + 4:.1f}" font-size="12.5" font-weight="600" '
            f'fill="{theme.ink_strong}">{_esc(_format_value(chart, total))}</text>'
        )

    # Source and metric context stay inside the standalone SVG/PNG.
    line_y = baseline + 68
    for line in source_lines:
        out.append(
            f'<text x="{MARGIN_X}" y="{line_y}" font-size="10" fill="{theme.muted}">{_esc(line)}</text>'
        )
        line_y += 16
    out.append("</svg>")
    return "".join(out)


def _table_html(chart: RankedBarChart, theme: DumbbellTheme) -> str:
    multi = len(chart.series) > 1
    headers = [chart.category_label, *[item.name for item in chart.series]]
    if multi:
        headers.append("合计")
    head = "".join(f"<th>{_esc(h)}</th>" for h in headers)
    rows = []
    for i, category in enumerate(chart.categories):
        cells = [f'<th scope="row">{_esc(category)}</th>']
        cells += [f'<td class="num">{_esc(_format_value(chart, item.values[i]))}</td>' for item in chart.series]
        if multi:
            cells.append(f'<td class="num total">{_esc(_format_value(chart, sum(x.values[i] for x in chart.series)))}</td>')
        rows.append("<tr>" + "".join(cells) + "</tr>")
    totals = [sum(item.values) for item in chart.series]
    foot = ['<th scope="row">合计</th>']
    foot += [f'<td class="num">{_esc(_format_value(chart, value))}</td>' for value in totals]
    if multi:
        foot.append(f'<td class="num total">{_esc(_format_value(chart, sum(totals)))}</td>')
    rows.append('<tr class="grand-total">' + "".join(foot) + "</tr>")
    return (
        '<div class="table-wrap"><table>'
        f'<thead><tr>{head}</tr></thead>'
        f'<tbody>{"".join(rows)}</tbody>'
        "</table></div>"
    )


def render_ranked_bar_html(
    chart: RankedBarChart,
    theme: Optional[DumbbellTheme] = None,
) -> str:
    """Render a complete single-file HTML document with chart and data table."""
    theme = theme or DEFAULT_THEME
    chart.validate()
    svg = render_ranked_bar_svg(chart, theme)
    title = chart.title or "Ranked Bar"
    subtitle = chart.subtitle or "按数值排序的横向条形图"
    source_note = chart.source_note or "Source: 未标注"
    table = _table_html(chart, theme)
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{_esc(title)}</title>
  <style>
    *, *::before, *::after {{ box-sizing: border-box; margin: 0; padding: 0; }}
    body {{
      background: {theme.paper}; color: {theme.ink_strong};
      font-family: {theme.font_sans}; min-height: 100vh;
      display: flex; justify-content: center; padding: 48px 32px;
    }}
    .frame {{ width: 100%; max-width: 1100px; }}
    .eyebrow {{
      font-family: {theme.font_mono}; font-size: 11px; font-weight: 500;
      letter-spacing: 0.18em; text-transform: uppercase; color: {theme.muted};
      margin-bottom: 8px;
    }}
    h1 {{ font-family: {theme.font_serif}; font-size: 28px; font-weight: 400;
      letter-spacing: -0.02em; line-height: 1.2; color: {theme.ink}; margin-bottom: 8px; }}
    .subtitle {{ font-size: 13px; color: {theme.muted}; margin-bottom: 24px; }}
    .chart {{ width: 100%; overflow-x: auto; }}
    .chart svg {{ width: 100%; min-width: 760px; display: block; }}
    .table-wrap {{ overflow-x: auto; margin-top: 24px; }}
    table {{ width: 100%; border-collapse: collapse; font-size: 12.5px; }}
    th, td {{ padding: 8px 10px; border-bottom: 1px solid {theme.rule}; text-align: left; }}
    th {{ color: {theme.ink}; font-weight: 600; }}
    td.num {{ text-align: right; font-variant-numeric: tabular-nums; }}
    td.total, tr.grand-total {{ font-weight: 600; }}
    tr.grand-total {{ border-top: 2px solid {theme.rule_solid}; }}
    footer {{ margin-top: 24px; padding-top: 12px; border-top: 1px solid {theme.rule};
      font-family: {theme.font_mono}; font-size: 10px; color: {theme.muted}; }}
  </style>
</head>
<body>
  <div class="frame">
    <p class="eyebrow">Ranked Bar · Diagram</p>
    <h1>{_esc(title)}</h1>
    <p class="subtitle">{_esc(subtitle)}</p>
    <div class="chart">
{svg}
    </div>
    {table}
    <footer>{_esc(source_note)}</footer>
  </div>
</body>
</html>
"""


__all__ = [
    "SERIES_COLORS",
    "bar_slug",
    "ranked_bar_description",
    "render_ranked_bar_html",
    "render_ranked_bar_svg",
]
