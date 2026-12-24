"""Raccoon static charts. The report supplies captions and commentary only."""

from bisect import bisect_right
from hashlib import sha256
from html import escape
from math import ceil
from textwrap import wrap

from ..schemas import ComparisonLineChart
from ..spec import Metric, number, require
from ..theme import CANVAS, DEFAULT_THEME as T, SERIES, TYPE, delta_color
from .funnel import funnel as funnel
from ..theme import P2_FONT, P2_THEME, P2_SERIES, P2_STYLES, P2_LAYOUT
from .line import line_plot, nice_step, _rough_width


class Canvas:
    def __init__(self, spec, *, p2=False):
        self.p2 = p2
        self.theme = P2_THEME if p2 else T
        self.series = P2_SERIES if p2 else SERIES
        self.styles = P2_STYLES if p2 else TYPE
        self.radius = P2_LAYOUT["bar_radius"] if p2 else 2
        self.s = spec
        self.width, self.height = CANVAS[spec.layout]
        self.parts = []
        self.y = 0
        if spec.mode == "standalone" and spec.chart_type != "indexed_comparison_funnel":
            self.paragraph(spec.title, "title")
            self.paragraph(spec.subtitle, "subtitle")
            self.y += 10

    def text(self, x, y, value, style="category", anchor="start", color=None):
        size, weight = self.styles[style]
        color = color or (self.theme.muted if style in ("tick", "note") else self.theme.ink_strong)
        self.parts.append(
            f'<text x="{x:g}" y="{y:g}" text-anchor="{anchor}" fill="{color}" '
            f'font-size="{size}" font-weight="{weight}">{escape(str(value))}</text>'
        )

    def paragraph(self, value, style):
        for line in wrap(value, width=(self.width - 48) // self.styles[style][0]):
            self.y += self.styles[style][0] + 10
            self.text(18, self.y, line, style)

    def rect(self, x, y, w, h, color):
        self.parts.append(
            f'<rect x="{x:g}" y="{y:g}" width="{w:g}" height="{h:g}" rx="{self.radius}" fill="{color}"/>'
        )

    def rule(self, x1, y1, x2, y2, color=None, weight=1):
        color = color or self.theme.rule
        self.parts.append(
            f'<line x1="{x1:g}" y1="{y1:g}" x2="{x2:g}" y2="{y2:g}" stroke="{color}" stroke-width="{weight}"/>'
        )

    def legend(self):
        x = 16
        self.y += 23
        for r in self.s.series:
            w = _rough_width(r["key"], 13) + 58
            if x + w > self.width:
                x = 16
                self.y += 22
            self.rect(x, self.y - 10, 16, 10, self.series[r["role"]])
            self.text(x + 24, self.y, r["key"], "legend")
            x += w
        self.y += 14

    def finish(self, narrow=None, medium=None):
        s, m = self.s, self.s.metric
        notes = [s.source_note]
        if m.denominator:
            notes.append("分母为" + m.denominator)
        if m.base:
            notes.append("基准 " + number(m.base, m.unit, 0))
        if s.mode == "standalone" and s.chart_type != "indexed_comparison_funnel":
            self.paragraph(" · ".join(notes), "note")
        h = self.y + 16
        if s.layout in ("slide", "social"):
            require(h <= self.height, "content exceeds fixed canvas")
            h = self.height
        prefix = "rr-" + sha256(repr(s).encode()).hexdigest()[:12]
        description = "。".join(
            [note.rstrip("。") for note in notes]
            + [
                r["key"]
                + "："
                + "、".join(
                    f"{k} {m.format(v) if s.chart_type != 'indexed_comparison_funnel' else number(v, '', 0)}"
                    for k, v in zip(s.categories, r["values"])
                )
                for r in s.series
            ]
        )
        body = "".join(self.parts)
        viewport = f'viewBox="0 0 {self.width} {h}"'
        css = "font-variant-numeric:tabular-nums"
        if narrow:
            # Both layouts use CSS pixels. Container queries select a drawing,
            # without scaling text or requiring JavaScript.
            viewport = 'class="rr-responsive"'
            css += f";--narrow-h:{narrow.y + 16}px"
            body = (
                f'<g class="rr-full">{body}</g><g class="rr-small" display="none">{"".join(narrow.parts)}</g>'
            )
        if medium:
            css += f";--medium-h:{medium.y + 16}px"
            body += f'<g class="rr-medium" display="none">{"".join(medium.parts)}</g>'
        return (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.width}" height="{h}" '
            f'{viewport} role="img" aria-labelledby="{prefix}-title {prefix}-desc" '
            f'font-family="{escape(P2_FONT if s.chart_type == "indexed_comparison_funnel" else self.theme.font_sans)}" style="{css}">'
            f'<title id="{prefix}-title">{escape(s.title)}</title>'
            f'<desc id="{prefix}-desc">{escape(description)}</desc>'
            f'<rect width="100%" height="100%" fill="{T.paper}"/>' + body + "</svg>"
        )


def comparison_line(c):
    s = c.s
    chart = ComparisonLineChart.from_dict(
        {
            "title": s.title,
            "categories": s.categories,
            "decimals": s.metric.precision,
            "value_suffix": s.metric.unit if s.metric.unit == "%" else "",
            "y_label": s.metric.unit,
            "series": [
                {
                    "name": r["key"],
                    "role": "own" if r["role"] == "current" else "peer",
                    "color": c.series[r["role"]],
                    "values": r["values"],
                }
                for r in s.series
            ],
        }
    ).validate()
    h = max(260, (c.height or 440) - c.y - (60 if s.mode == "standalone" else 16))
    plot = line_plot(
        chart,
        c.theme,
        c.width,
        h,
        top=84,
        right=72 if c.width < 500 else 100,
        bottom=42,
        formatter=lambda value: number(value, chart.value_suffix, s.metric.precision),
    )
    c.parts.append(f'<g transform="translate(0 {c.y})">{plot}</g>')
    c.y += h


def bar_rows(c):
    """One coordinate transform for grouped, ranked, binned, signed and paired data."""
    s, m = c.s, c.s.metric
    signed = s.chart_type == "diverging_bar"
    dots = s.chart_type == "dumbbell"
    if not signed:
        c.legend()
    vals = [abs(v) for r in s.series for v in r["values"] if v is not None]
    peak = max(vals, default=0) or 1
    step = max(10**-m.precision, nice_step(peak, 2 if signed else 4))
    count = ceil(peak / step)
    high = step * count
    label_w = max(_rough_width(label, 14) for label in s.categories) + 32
    left = max(84, label_w) + (76 if signed else 0)
    right = c.width - (186 if dots else 96)
    narrow = c.width < 500
    if narrow:
        left = 78 if signed else 14
        right = c.width - (78 if not dots else 42)
    require(right - left >= 150, "labels too wide, select a wider layout")
    zero = (left + right) / 2 if signed else left
    scale = (right - zero) / high
    bar_h = round(23 * P2_LAYOUT["bar_fill_ratio"]) if c.p2 else 14
    spacing = 44 if signed or dots else 23 * len(s.series) + 14
    if narrow:
        spacing += 32
    top = c.y + 16
    bottom = top + spacing * len(s.categories)
    for i in range(-count if signed else 0, count + 1):
        if narrow and i not in (-count, 0, count):
            continue
        x = zero + scale * i * step
        if not narrow:
            c.rule(x, top, x, bottom, c.theme.rule if i else c.theme.ink_strong)
        tick = number(i * step, "", m.precision).removesuffix(".0")
        c.text(x, bottom + 22, ("+" if signed and i > 0 else "") + tick, "tick", "middle")
    c.text(right + (24 if narrow else 30), bottom + 22, m.unit, "tick")
    for i, name in enumerate(s.categories):
        y = top + (i + 0.5) * spacing
        if narrow:
            c.text(12, y - spacing / 2 + 15, name)
            y += 12
            c.rule(left, y, right, y)
            c.rule(zero, y - 14, zero, y + 14, c.theme.rule_solid)
        else:
            c.text(12, y + 5, name)
        values = [r["values"][i] for r in s.series]
        if dots and None not in values:
            c.rule(zero + values[0] * scale, y, zero + values[1] * scale, y, c.theme.rule_solid, 3)
        for j, (r, v) in enumerate(zip(s.series, values)):
            cy = y if dots else y + (j - (len(values) - 1) / 2) * 23
            color = c.series[r["role"]]
            if signed and v is not None:
                color = (
                    c.series["current" if v > 0 else "baseline"]
                    if c.p2
                    else delta_color(v, s.color_mode, s.better, r["role"])
                )
            if dots:
                if v is not None:
                    c.parts.append(
                        f'<circle cx="{zero + v * scale:g}" cy="{cy:g}" r="{7 - j * 3}" fill="{color}"/>'
                    )
                color = c.theme.ink_strong if c.p2 else color
                if narrow:
                    c.text(c.width - 14 - 82 * (1 - j), y - spacing / 2 + 3, m.format(v), "value", "end", color)
                else:
                    c.text(right + 86 * (j + 1), cy + 5, m.format(v), "value", "end", color)
                continue
            x = zero + (v or 0) * scale
            if v:
                c.rect(min(x, zero), cy - bar_h / 2, abs(x - zero), bar_h, color)
            elif v == 0:
                c.rect(zero - 2, cy - 3, 4, 6, color)
            neg = x < zero
            c.text(
                x + (-8 if neg else 8), cy + 5, m.format(v, change=signed), "value", "end" if neg else "start"
            )
    c.y = bottom + 30


def bullet(c):
    """Bullet: current is the ranked bar, baseline is a reference marker.

    Sorting is deliberately owned by the chart: the main bars (current)
    determine category order. Baseline values are rendered as vertical
    reference marks, never as a second bar or as zero-filled values.
    """
    s, m = c.s, c.s.metric
    current = next(r for r in s.series if r["role"] == "current")
    baseline = next(r for r in s.series if r["role"] == "baseline")
    order = sorted(range(len(s.categories)), key=lambda i: (-current["values"][i], i))
    names = [s.categories[i] for i in order]
    values = [current["values"][i] for i in order]
    refs = [baseline["values"][i] for i in order]

    # A filled swatch means "bar"; a vertical mark means "reference only".
    c.y += 24
    x = 16
    c.rect(x, c.y - 10, 16, 10, c.series["current"])
    current_label = current["key"] + " · 条形"
    c.text(x + 24, c.y, current_label, "legend")
    x += 24 + _rough_width(current_label, 13) + 24
    c.rule(x, c.y - 13, x, c.y + 2, c.theme.ink_strong, 2)
    c.text(x + 10, c.y, baseline["key"] + " · 参照", "legend")
    c.y += 14

    peak = max((v for v in [*values, *refs] if v is not None), default=1) or 1
    step = nice_step(peak, 4)
    count = ceil(peak / step) or 1
    high = step * count
    narrow = c.width < 500
    label_w = max(_rough_width(name, 14) for name in names) + 32
    left = 14 if narrow else max(84, label_w)
    right = c.width - (78 if narrow else 116)
    require(right - left >= 150, "labels too wide, select a wider layout")
    zero = left
    scale = (right - zero) / high
    spacing = 68 if narrow else 44
    top = c.y + 16
    bottom = top + spacing * len(names)

    for i in range(count + 1):
        if narrow and i not in (0, count):
            continue
        tx = zero + scale * i * step
        c.rule(tx, top, tx, bottom, c.theme.rule if i else c.theme.ink_strong)
        c.text(tx, bottom + 22, number(i * step, "", m.precision).removesuffix(".0"), "tick", "middle")
    c.text(right + 30, bottom + 22, m.unit, "tick")

    bar_h = 18 if c.p2 else 14
    for i, name in enumerate(names):
        y = top + (i + 0.5) * spacing
        if narrow:
            c.text(12, y - spacing / 2 + 15, name)
            y += 12
        else:
            c.text(12, y + 5, name)
        value = values[i]
        c.rect(zero, y - bar_h / 2, value * scale, bar_h, c.series["current"])
        ref = refs[i]
        if ref is not None:
            rx = zero + ref * scale
            c.rule(rx, y - bar_h / 2 - 4, rx, y + bar_h / 2 + 4, c.theme.ink_strong, 2)
        c.text(zero + value * scale + 8, y + 5, m.format(value), "value", "start", c.theme.ink_strong)
    c.y = bottom + 30


def kpi(c):
    s = c.s
    b, a = next(s.pair())
    delta = a - b if None not in (a, b) else None
    unit = "pp" if s.metric.unit == "%" else s.metric.unit
    for j, r in enumerate(s.series):
        x = 18 + j * c.width / 3
        c.text(x, c.y + 28, r["key"], "legend")
        if c.p2:
            c.rect(x, c.y + 5, 34, 3, c.series[r["role"]])
        c.text(
            x,
            c.y + 58,
            s.metric.format(r["values"][0]),
            "value.primary" if c.p2 else "title",
            color=None if c.p2 else c.series[r["role"]],
        )
    x = 18 + 2 * c.width / 3
    c.text(x, c.y + 28, "较基期", "legend")
    c.text(
        x,
        c.y + 58,
        number(delta, unit, s.metric.precision, change=True),
        "value.primary" if c.p2 else "title",
        color=None if c.p2 else delta_color(delta or 0, s.color_mode, s.better),
    )
    c.y += 74


def faceted_frequency_distribution(c):
    """Two equal-scale frequency panels, with an optional median marker in each."""
    s, m = c.s, c.s.metric
    peak = max((v for r in s.series for v in r["values"] if v is not None), default=0) or 1
    step = nice_step(peak, 4)
    count = max(1, ceil(peak / step))
    high = step * count
    wide = c.width >= 900
    margin = 16
    gap = 24 if wide else 16
    panel_w = (c.width - 2 * margin - gap) / 2 if wide else c.width - 2 * margin
    top = c.y + 10
    plot_h = 150 if wide else 128
    header = 64
    footer = 52
    panel_h = header + plot_h + footer
    for i, r in enumerate(s.series):
        x0 = margin if wide else margin
        panel_top = top if wide else top + i * (panel_h + gap)
        if wide:
            x0 = margin + i * (panel_w + gap)
        c.text(x0, panel_top + 20, r["key"], "title")
        if s.sample_sizes is not None:
            c.text(
                x0 + panel_w,
                panel_top + 20,
                f'有效样本 n = {number(s.sample_sizes[i], "", 0)}',
                "note",
                "end",
            )
        c.text(x0, panel_top + 44, f"各箱占比（{m.unit}）", "note")
        plot_top = panel_top + header
        plot_left = x0 + 38
        plot_right = x0 + panel_w - 4
        slot = (plot_right - plot_left) / len(s.categories)
        bottom = plot_top + plot_h
        for j in range(count + 1):
            value = j * step
            y = bottom - value / high * plot_h
            c.rule(plot_left, y, plot_right, y, c.theme.rule if j else c.theme.rule_solid, 1)
            tick = number(value, "", m.precision).removesuffix(".0")
            c.text(plot_left - 8, y + 4, tick + m.unit, "tick", "end")
        for j, value in enumerate(r["values"]):
            center = plot_left + (j + 0.5) * slot
            bar_w = min(slot * (0.72 if c.p2 else 0.80), 44 if wide else 30)
            height = value / high * plot_h
            c.rect(center - bar_w / 2, bottom - height, bar_w, height, c.series[r["role"]])
            c.text(center, bottom - height - 6, m.format(value), "tick", "middle")
            label = s.categories[j]
            if c.width < 500 and label.endswith(" 天"):
                label = label[:-2]
            c.text(center, bottom + 21, label, "tick", "middle")
        if s.x_label:
            c.text((plot_left + plot_right) / 2, bottom + 43, s.x_label, "note", "middle")
        median = s.medians[i]
        if median is not None:
            idx = min(max(bisect_right(s.bins, median) - 1, 0), len(s.categories) - 1)
            low = s.bins[idx]
            upper = s.bins[idx + 1] if idx + 1 < len(s.bins) else None
            frac = (median - low) / (upper - low) if upper is not None and upper > low else 0.5
            frac = min(max(frac, 0), 1)
            x = plot_left + (idx + frac) * slot
            c.parts.append(
                f'<line x1="{x:g}" y1="{plot_top - 2:g}" x2="{x:g}" y2="{bottom:g}" '
                f'stroke="{c.series[r["role"]]}" stroke-width="1.5" stroke-dasharray="5 4"/>'
            )
            label = f"中位数 {number(median, s.median_unit, 2)}"
            text_w = _rough_width(label, 12)
            label_x = min(max(x, x0 + text_w / 2 + 4), x0 + panel_w - text_w / 2 - 4)
            c.text(label_x, plot_top - 8, label, "note", "middle")
    c.y = top + (panel_h if wide else 2 * panel_h + gap) + 10


def stacked(c):
    s = c.s
    c.legend()
    for i, category in enumerate(s.categories):
        c.text(16, c.y + 22, category)
        vals = [r["values"][i] for r in s.series]
        x = 16
        for r, v in zip(s.series, vals):
            w = (c.width - 32) * v / sum(vals)
            c.rect(x, c.y + 34, w, 22, c.series[r["role"]])
            x += w
        c.text(c.width - 16, c.y + 22, "  /  ".join(map(s.metric.format, vals)), "value", "end")
        c.y += 72


def matrix(s, *, p2=False):
    def heading(r):
        color = (P2_SERIES if p2 else SERIES)[r["role"]]
        style = f"border-bottom:3px solid {color}" if p2 else f"color:{color}"
        return f'<th scope="col" style="{style}">{escape(r["key"])}</th>'

    heads = "".join(heading(r) for r in s.series)
    rows = []
    for i, name in enumerate(s.categories):
        cells = "".join(f"<td>{escape(Metric(**r['metric']).format(r['values'][i]))}</td>" for r in s.series)
        rows.append(f'<tr><th scope="row">{escape(name)}</th>{cells}</tr>')
    caption = (
        f"<caption>{escape(s.title)} · {escape(s.source_note)}</caption>" if s.mode == "standalone" else ""
    )
    return (
        f'<table class="data-table rr-matrix" aria-label="{escape(s.title)}">{caption}'
        f'<thead><tr><th scope="col">{escape(s.metric.name)}</th>{heads}</tr></thead>'
        f"<tbody>{''.join(rows)}</tbody></table>"
    )


def waterfall(c):
    """First value opens the bridge. Derive the closing amount, including any zero crossings."""
    from itertools import accumulate

    s = c.s
    row = s.series[0]
    levels = list(accumulate(row["values"], initial=0))
    low, high = min(levels), max(levels)
    left, right = 100, c.width - 88
    scale = (right - left) / (high - low or 1)

    def x(v):
        return left + (v - low) * scale

    c.y += 12
    c.rule(x(0), c.y, x(0), c.y + 46 * len(levels), c.theme.rule_solid)
    for i, name in enumerate([*s.categories, "期末"]):
        is_change = 0 < i < len(levels) - 1
        a, b = (levels[i], levels[i + 1]) if i < len(levels) - 1 else (0, levels[-1])
        color = (
            delta_color(b - a, s.color_mode, s.better)
            if is_change
            else c.series["baseline" if i == 0 else "current"]
        )
        if c.p2 and is_change:
            color = c.series["current" if b > a else "baseline"]
        y = c.y + 23
        c.text(10, y + 5, name)
        c.rect(x(min(a, b)), y - 10, abs(b - a) * scale, 20, color)
        if i < len(levels) - 1:
            c.rule(x(b), y + 10, x(b), y + 36, c.theme.rule_solid)
        c.text(right + 8, y + 5, s.metric.format(b - a, change=is_change), "value")
        c.y += 46


def heatmap(c):
    s = c.s
    peak = max((v for r in s.series for v in r["values"] if v is not None), default=0) or 1
    left = max(72, max(_rough_width(r["key"], 13) for r in s.series) + 28)
    capacity = int((c.width - left) // 84)
    require(capacity > 0, "heatmap label too wide")
    for start in range(0, len(s.categories), capacity):
        group = s.categories[start : start + capacity]
        width = (c.width - left) / len(group)
        c.y += 28
        for i, label in enumerate(group):
            c.text(left + (i + 0.5) * width, c.y, label, "category", "middle")
        c.y += 10
        for r in s.series:
            c.text(10, c.y + 26, r["key"])
            for i, value in enumerate(r["values"][start : start + capacity]):
                strength = (value or 0) / peak
                if value is not None:
                    c.rect(
                        left + i * width,
                        c.y,
                        width - 4,
                        38,
                        c.theme.ink + f"{round(255 * (0.06 + (0.5 if c.p2 else 0.94) * strength)):02x}",
                    )
                c.text(
                    left + (i + 0.5) * width - 2,
                    c.y + 24,
                    s.metric.format(value),
                    "value",
                    "middle",
                    T.paper if not c.p2 and strength > 0.6 else c.theme.ink_strong,
                )
            c.y += 42
    c.paragraph("颜色越深，数值越大。空白为缺失。", "note")
