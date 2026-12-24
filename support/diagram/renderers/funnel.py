"""Centered, per-stage index. Only the common maximum sets the scale."""

from html import escape
from textwrap import wrap

from ..spec import number
from ..theme import P2_COLORS as C, P2_LAYOUT as L, P2_TYPE as TYPE


def indices(spec):
    rows = []
    for base, value in spec.pair():
        ratio = value / base if base and value is not None else None
        rows.append((base, value, ratio))
    return rows


def funnel(c):
    s = c.s
    rows = indices(s)
    maximum = max([1] + [ratio for _, _, ratio in rows if ratio is not None])
    names = {r["role"]: r["key"] for r in s.series}
    b, a = names["baseline"], names["current"]
    pad, gap, height = L["padding"], L["row_gap"], L["bar_height"]
    width = c.width - 2 * pad
    center = c.width / 2
    small = width < 680
    left = pad if small else pad + width * 0.16
    plot = width if small else width * 0.44
    mid = left + plot / 2
    reference = plot / maximum
    right = c.width - pad
    columns = [pad + width * p for p in (0.74, 0.88, 1)]

    def text(x, y, label, kind, anchor="start", color="text.primary"):
        size, weight = TYPE[kind]
        c.parts.append(
            f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-size="{size}" '
            f'font-weight="{weight}" fill="{C[color]}">{escape(label)}</text>'
        )

    def paragraph(label, kind, color):
        for line in wrap(label, max(1, int(width / TYPE[kind][0]))):
            c.y += TYPE[kind][0] + (13 if kind == "title" else 8)
            text(pad, c.y, line, kind, color=color)

    def bar(role, w, y):
        c.parts.append(
            f'<rect data-bar="{role}" x="{mid - w / 2}" y="{y}" width="{w}" height="{height}" '
            f'fill="{C["series." + role]}"/>'
        )

    if s.mode == "standalone":
        c.y = pad // 2
        paragraph(s.title, "title", "text.primary")
        paragraph(s.subtitle, "subtitle", "text.secondary")
        c.y += L["title_gap"]
    c.y += 18
    if small:
        text(center, c.y, f"{a} / {b} · {b} = 100%", "legend", "middle", "text.secondary")
    else:
        text(pad, c.y, "业务环节", "legend", color="text.secondary")
        text(mid, c.y, f"{a} / {b}", "legend", "middle", "text.secondary")
        for x, label in zip(columns, [b, a, "变化"]):
            text(x, c.y, label, "legend", "end", "text.secondary")
    c.y += gap
    for name, (base, current, ratio) in zip(s.categories, rows):
        labels = wrap(name, max(1, int((width if small else width * 0.16 - 12) / 16)))
        if small:
            for label in labels:
                text(pad, c.y + 16, label, "stage")
                c.y += 23
        row_height = max(height, 22 * len(labels) if not small else 0)
        y = c.y + (row_height - height) / 2
        cy = y + height / 2
        if not small:
            for i, label in enumerate(labels):
                text(pad, cy + 6 + (i - (len(labels) - 1) / 2) * 22, label, "stage")
        bar("baseline_bg", reference, y)
        w = reference * ratio if ratio is not None else 0
        if ratio is not None:
            bar("current", w, y)
        label = s.metric.format(None if ratio is None else ratio * 100)
        inside = w >= len(label) * 12 + 12
        if inside:
            text(mid, cy + 7, label, "inverse_index", "middle", "text.inverse")
        elif not w:
            text(mid, cy + 6, label, "stage", "middle")
        else:
            text(mid + w / 2 + L["label_gap"], cy + 6, label, "stage")
        change = s.metric.format(None if ratio is None else (ratio - 1) * 100, change=True)
        raw = [number(base, "", 0), number(current, "", 0), change]
        if small:
            text(pad, y + height + 21, f"{b}  {raw[0]}　 · 　{a}  {raw[1]}", "value.default")
            text(right, y + height + 21, change, "value.default", "end")
            c.y += 32
        else:
            for x, v in zip(columns, raw):
                text(x, cy + 6, v, "raw", L["numeric_anchor"])
        c.y += row_height + gap
    if s.mode == "standalone":
        c.y += L["note_gap"] - gap
        paragraph(s.source_note, "note", "text.secondary")
