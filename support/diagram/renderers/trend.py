"""Static inline-SVG renderer for a single-series time trend.

The x position is proportional to real calendar time. The renderer never fills
missing periods and never joins observations across a gap: a gap is shaded,
labelled, and the polyline is split into contiguous observation runs. Styling
and arithmetic helpers follow the Comparison Line renderer.
"""

from __future__ import annotations

import hashlib
import html
import math
import re
import textwrap
from typing import Optional

from support.diagram.renderers.line import OWN_STYLE, nice_step
from support.diagram.schemas import TrendLineChart, parse_trend_period
from support.diagram.theme import DEFAULT_THEME, DumbbellTheme

VIEW_W = 1040
LEFT = 78
RIGHT = 78
TOP = 118
PLOT_HEIGHT = 282
MAX_X_LABELS = 12
AUTO_MARKER_MAX_POINTS = 24


def _esc(value: object) -> str:
    return html.escape(str(value), quote=True)


def trend_slug(chart: TrendLineChart) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", (chart.title or "trend-line").lower()).strip("-")
    digest = hashlib.sha1(
        (
            chart.title
            + "|"
            + chart.granularity
            + "|"
            + "|".join(point.period for point in chart.points)
        ).encode("utf-8")
    ).hexdigest()[:8]
    return f"{base[:40] or 'trend-line'}-{digest}"


def format_value(chart: TrendLineChart, value: float) -> str:
    return f"{value:,.{chart.decimals}f}{chart.value_suffix}"


def _axis_domain(chart: TrendLineChart) -> tuple[float, float, float]:
    data_min, data_max = chart.value_bounds()
    low = chart.y_min if chart.y_min is not None else min(0.0, data_min)
    high = chart.y_max if chart.y_max is not None else data_max
    step = chart.y_step if chart.y_step is not None else nice_step(high - low)
    low = math.floor(low / step) * step
    high = math.ceil(high / step) * step
    if high <= low:
        high = low + step
    return low, high, step


def x_positions(chart: TrendLineChart) -> list[float]:
    """Return plot x positions proportional to calendar time."""
    keys = [parse_trend_period(point.period, chart.granularity)[1] for point in chart.points]
    start, end = keys[0], keys[-1]
    plot_width = VIEW_W - LEFT - RIGHT
    if end == start:
        return [LEFT + plot_width / 2 for _ in keys]
    return [LEFT + (key - start) / (end - start) * plot_width for key in keys]


def _label_indices(count: int, limit: int = MAX_X_LABELS) -> list[int]:
    if count <= limit:
        return list(range(count))
    picks = {round(i * (count - 1) / (limit - 1)) for i in range(limit)}
    return sorted(picks)


def _runs(chart: TrendLineChart) -> list[list[int]]:
    """Split point indices into runs of consecutive expected periods."""
    keys = [parse_trend_period(point.period, chart.granularity)[1] for point in chart.points]
    runs: list[list[int]] = [[0]]
    for index in range(1, len(keys)):
        if keys[index] - keys[index - 1] == 1:
            runs[-1].append(index)
        else:
            runs.append([index])
    return runs


def _value_label_indices(chart: TrendLineChart) -> list[int]:
    values = [point.value for point in chart.points]
    if len(values) <= 12:
        return list(range(len(values)))
    picks = {0, len(values) - 1, min(range(len(values)), key=values.__getitem__),
             max(range(len(values)), key=values.__getitem__)}
    return sorted(picks)


def source_note_text(chart: TrendLineChart) -> str:
    source = chart.source_note or "Source: 未标注"
    gap_note = chart.missing_description()
    return f"{source} ｜ {gap_note}" if gap_note else source


def trend_description(chart: TrendLineChart) -> str:
    start = chart.points[0].period
    end = chart.points[-1].period
    gaps = chart.missing_gaps()
    gap_text = f"，{len(gaps)} 段缺口（不补零、不插值、不连线）" if gaps else "，无缺期"
    return (
        f"单序列时间趋势图：{chart.title or 'Trend Line'}。"
        f"粒度 {chart.granularity}，{len(chart.points)} 个观测，{start} 至 {end}"
        f"{gap_text}。"
    )


def render_trend_svg(
    chart: TrendLineChart,
    theme: Optional[DumbbellTheme] = None,
) -> str:
    chart.validate()
    theme = theme or DEFAULT_THEME
    prefix = trend_slug(chart)
    xs = x_positions(chart)
    low, high, step = _axis_domain(chart)
    ticks: list[float] = []
    value = low
    while value <= high + step * 1e-6 and len(ticks) <= 12:
        ticks.append(value)
        value += step

    source = source_note_text(chart)
    source_lines = textwrap.wrap(source, width=108) or ["Source: 未标注"]
    base_y = TOP + PLOT_HEIGHT
    source_y = base_y + (68 if chart.x_label else 44)
    height = source_y + len(source_lines) * 16 + 10

    def y_of(number: float) -> float:
        return TOP + PLOT_HEIGHT - (number - low) / (high - low) * PLOT_HEIGHT

    out: list[str] = [
        f'<svg viewBox="0 0 {VIEW_W} {height}" xmlns="http://www.w3.org/2000/svg" '
        f'role="img" aria-labelledby="{prefix}-title {prefix}-desc">',
        f'<title id="{prefix}-title">{_esc(chart.title or "Trend Line")}</title>',
        f'<desc id="{prefix}-desc">{_esc(trend_description(chart))}</desc>',
        f'<rect width="100%" height="100%" fill="{theme.paper}"/>',
        f'<text x="48" y="42" font-size="24" font-weight="600" '
        f'font-family="{_esc(theme.font_serif)}" fill="{theme.ink}">'
        f'{_esc(chart.title or "Trend Line")}</text>',
    ]
    if chart.subtitle:
        out.append(
            f'<text x="48" y="68" font-size="13" fill="{theme.muted}">'
            f'{_esc(chart.subtitle)}</text>'
        )
    grain = "月份" if chart.granularity == "month" else "日期"
    out.append(
        f'<text x="{VIEW_W - 48}" y="42" text-anchor="end" font-size="11" '
        f'fill="{theme.muted}">时间粒度：{grain}</text>'
    )

    # Gap bands are behind grid/data. Their presence is never a zero value.
    for left_index, right_index in zip(range(len(xs) - 1), range(1, len(xs))):
        missing = (
            parse_trend_period(chart.points[right_index].period, chart.granularity)[1]
            - parse_trend_period(chart.points[left_index].period, chart.granularity)[1]
            - 1
        )
        if missing <= 0:
            continue
        x0, x1 = xs[left_index], xs[right_index]
        out.append(
            f'<rect data-role="gap-band" x="{x0:.1f}" y="{TOP}" '
            f'width="{max(1.0, x1 - x0):.1f}" height="{PLOT_HEIGHT}" '
            f'fill="{theme.accent_tint}" opacity="0.55"/>'
        )
        unit = "个月" if chart.granularity == "month" else "天"
        out.append(
            f'<text x="{(x0 + x1) / 2:.1f}" y="{TOP + 16}" text-anchor="middle" '
            f'font-size="11" fill="{theme.muted}">缺 {missing} {unit}</text>'
        )

    # Y grid + ticks.
    for tick in ticks:
        y = y_of(tick)
        out.append(
            f'<line x1="{LEFT}" y1="{y:.1f}" x2="{VIEW_W - RIGHT}" y2="{y:.1f}" '
            f'stroke="{theme.rule}" stroke-width="1"/>'
        )
        out.append(
            f'<text x="{LEFT - 10}" y="{y + 4:.1f}" text-anchor="end" font-size="11" '
            f'fill="{theme.muted}">{_esc(format_value(chart, tick))}</text>'
        )
    out.append(
        f'<line x1="{LEFT}" y1="{base_y}" x2="{VIEW_W - RIGHT}" y2="{base_y}" '
        f'stroke="{theme.rule_solid}" stroke-width="1"/>'
    )

    # X labels use sparse real observations, not synthesized equal categories.
    for index in _label_indices(len(xs)):
        x = xs[index]
        anchor = "start" if index == 0 else "end" if index == len(xs) - 1 else "middle"
        out.append(
            f'<text data-period="{_esc(chart.points[index].period)}" '
            f'x="{x:.1f}" y="{base_y + 24:.1f}" text-anchor="{anchor}" '
            f'font-size="11.5" fill="{theme.muted}">{_esc(chart.points[index].period)}</text>'
        )
    if chart.x_label:
        out.append(
            f'<text x="{VIEW_W - RIGHT}" y="{base_y + 46:.1f}" text-anchor="end" '
            f'font-size="11" fill="{theme.muted}">{_esc(chart.x_label)}</text>'
        )
    if chart.y_label:
        out.append(
            f'<text x="{LEFT}" y="{TOP - 14}" text-anchor="start" font-size="11" '
            f'fill="{theme.muted}">{_esc(chart.y_label)}</text>'
        )

    value = OWN_STYLE["color"]
    # A line is drawn only inside a contiguous run; gaps stay visibly broken.
    for run in _runs(chart):
        if len(run) < 2:
            continue
        points = " ".join(
            f"{xs[index]:.1f},{y_of(chart.points[index].value):.1f}" for index in run
        )
        out.append(
            f'<polyline data-role="trend-segment" points="{points}" fill="none" '
            f'stroke="{value}" stroke-width="2.6" stroke-linejoin="round" '
            f'stroke-linecap="butt"/>'
        )

    show_markers = chart.markers if chart.markers is not None else (
        len(xs) <= AUTO_MARKER_MAX_POINTS or bool(chart.missing_gaps())
    )
    for index, point in enumerate(chart.points):
        if not show_markers:
            continue
        out.append(
            f'<circle cx="{xs[index]:.1f}" cy="{y_of(point.value):.1f}" r="3.8" '
            f'fill="{value}" stroke="{theme.paper}" stroke-width="1.4" '
            f'data-period="{_esc(point.period)}" data-value="{point.value}"/>'
        )

    for index in _value_label_indices(chart):
        point = chart.points[index]
        x = xs[index]
        anchor = "start" if index == 0 else "end" if index == len(xs) - 1 else "middle"
        out.append(
            f'<text x="{x:.1f}" y="{y_of(point.value) - 10:.1f}" text-anchor="{anchor}" '
            f'font-size="11" font-weight="600" fill="{theme.ink}">'
            f'{_esc(format_value(chart, point.value))}</text>'
        )

    for index, line in enumerate(source_lines):
        out.append(
            f'<text x="48" y="{source_y + index * 16:.1f}" font-size="10" '
            f'fill="{theme.muted}">{_esc(line)}</text>'
        )
    out.append("</svg>")
    return "".join(out)


def _table_html(chart: TrendLineChart, theme: DumbbellTheme) -> str:
    rows = "".join(
        f'<tr><th scope="row">{_esc(point.period)}</th>'
        f'<td class="num">{_esc(format_value(chart, point.value))}</td></tr>'
        for point in chart.points
    )
    return (
        '<div class="table-wrap"><table>'
        f'<thead><tr><th>{_esc(chart.x_label or "时间")}</th>'
        f'<th>{_esc(chart.y_label or "数值")}</th></tr></thead>'
        f'<tbody>{rows}</tbody></table></div>'
    )


def render_trend_html(
    chart: TrendLineChart,
    theme: Optional[DumbbellTheme] = None,
) -> str:
    """Render a complete single-file HTML document with chart and data table."""
    theme = theme or DEFAULT_THEME
    chart.validate()
    svg = render_trend_svg(chart, theme)
    title = chart.title or "Trend Line"
    subtitle = chart.subtitle or "单序列在不同时间点上的趋势"
    source = source_note_text(chart)
    gap = chart.missing_description()
    gap_html = f'<p class="gap-note">{_esc(gap)}</p>' if gap else ""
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
    .gap-note {{ margin-top: 14px; padding: 8px 12px; border-left: 3px solid
      {theme.accent}; background: {theme.accent_tint}; font-size: 12px;
      color: {theme.ink_strong}; }}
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
    <p class="eyebrow">Trend Line · Diagram</p>
    <h1>{_esc(title)}</h1>
    <p class="subtitle">{_esc(subtitle)}</p>
    <div class="chart">
{svg}
    </div>
    {gap_html}
    {table}
    <footer>{_esc(source)}</footer>
  </div>
</body>
</html>
"""


__all__ = [
    "AUTO_MARKER_MAX_POINTS",
    "format_value",
    "render_trend_html",
    "render_trend_svg",
    "source_note_text",
    "trend_description",
    "trend_slug",
    "x_positions",
]
