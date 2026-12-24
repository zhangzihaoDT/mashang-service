"""Two cohort rankings, normalized separately within each facet."""

from html import escape
from numbers import Integral
import re

from .spec import number, require

CSS = """
.dual-rank {font:14px/1.55 "Noto Sans CJK SC",sans-serif;color:#06213D;font-variant-numeric:tabular-nums;container-type:inline-size}
.dual-rank h4 {margin:20px 0 6px;padding:6px 0;border-bottom:1px solid #C7CDD4;font-size:15px}
.dual-pair {display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:24px;margin:5px 0}
.dual-cell {display:flex;align-items:center;gap:10px;padding:8px 10px;min-width:0;background:linear-gradient(to right,var(--tone) var(--share),transparent var(--share));box-shadow:inset 0 -1px #EEF2F6}
.dual-name {flex:1;overflow-wrap:anywhere}
.dual-cell b {min-width:54px;text-align:right}
.dual-cell small {min-width:20px;color:#526272}
.dual-head {font-weight:600;display:flex;justify-content:space-between;padding:4px 10px}
.dual-head span,.dual-note {color:#526272;font-size:12px;font-weight:400}
.dual-mobile {display:none}
.dual-delta {text-align:right;font-size:13px}
@container (width < 720px) {
.dual-pair {grid-template-columns:1fr;gap:2px;margin-bottom:12px}
.dual-mobile {display:block;font-size:12px}
.dual-cell {gap:6px;font-size:13px;padding:7px 4px}
.dual-cell small {min-width:14px}
}
"""


def dual_ranked_bar(
    data,
    group,
    facet,
    category,
    value,
    *,
    metric="share",
    rank_mode="independent",
    scale_domain=(0, 1),
    show_rank=True,
    show_value=True,
    show_share=True,
    precision=1,
    colors=("#EDEAE4", "#F4D9CC"),
    output="html",
    show_delta=False,
    groups=None,
    title="双列排名条形图",
    source_note="",
    mode="standalone",
):
    """Rows are complete, mutually exclusive counts. Ties preserve source order."""
    require(
        metric == "share" and tuple(scale_domain) == (0, 1) and output == "html",
        "expected share on [0,1] in HTML",
    )
    require(
        rank_mode in ("independent", "aligned") and (not show_delta or rank_mode == "aligned"),
        "pp requires aligned categories",
    )
    require(
        mode in ("standalone", "embedded") and type(precision) is int and 0 <= precision <= 6,
        "invalid mode or precision",
    )
    require(
        len(colors) == 2 and all(re.fullmatch(r"#[0-9a-fA-F]{6}", c) for c in colors), "expected two hex colors"
    )
    rows = data.to_dict("records") if hasattr(data, "to_dict") else list(data)
    groups = list(dict.fromkeys(r[group] for r in rows)) if groups is None else list(groups)
    require(len(groups) == 2 and len(set(groups)) == 2 and rows, "expected two distinct groups")
    facets = {}
    for r in rows:
        g, f, k, n = (r[field] for field in (group, facet, category, value))
        require(g in groups and all(isinstance(x, str) and x.strip() for x in (g, f, k)), "invalid label")
        require(
            isinstance(n, Integral) and not isinstance(n, bool) and n >= 0,
            "expected non-negative integer count",
        )
        values = facets.setdefault(f, {}).setdefault(g, {})
        require(k not in values, "duplicate category within facet")
        values[k] = int(n)

    independent = rank_mode == "independent"
    note = (
        "两列独立排名，同行仅表示名次相同，配置可能不同。"
        if independent
        else "按基期数量降序对齐同名类目，基期未列项排在末尾。"
    )
    out = ['<div class="dual-rank" role="group" aria-label="' + escape(title) + '">']
    if mode == "standalone":
        out.append(f"<h3>{escape(title)}</h3>")
    out.append(
        f'<p class="dual-note">{note}条宽按各列本组样本计算，满宽为 100%。— 表示未返回或无有效样本。</p>'
    )
    for label, columns in facets.items():
        out.append(f"<h4>{escape(label)}</h4>")
        counts = [columns.get(g, {}) for g in groups]
        totals = [sum(v.values()) for v in counts]
        order = [sorted(v, key=v.get, reverse=True) for v in counts]
        ranks = [{k: i for i, k in enumerate(keys, 1)} for keys in order]
        if not independent:
            order = [list(dict.fromkeys(order[0] + order[1]))] * 2
        out.append('<div class="dual-pair">')
        for g, v, total in zip(groups, counts, totals):
            sample = f"{total:,}" if v else "—"
            out.append(f'<div class="dual-head">{escape(g)}<span>样本 {sample}</span></div>')
        out.append("</div>")
        for i in range(max(map(len, order))):
            out.append('<div class="dual-pair">')
            shares = []
            for j, keys in enumerate(order):
                key = keys[i] if i < len(keys) else None
                n = counts[j].get(key)
                pct = n * 100 / totals[j] if totals[j] and n is not None else None
                shares.append(pct)
                out.append(
                    f'<div class="dual-cell" style="--tone:{colors[j]};--share:{pct or 0:.10f}%">'
                    f'<span class="dual-mobile">{escape(groups[j])}</span>'
                )
                if show_rank:
                    out.append(f"<small>{ranks[j].get(key, '—')}</small>")
                out.append(f'<span class="dual-name">{escape(key or "—")}</span>')
                if show_value:
                    out.append(f"<span>{number(n, '', 0)}</span>")
                if show_share:
                    out.append(f"<b>{number(pct, '%', precision)}</b>")
                out.append("</div>")
            out.append("</div>")
            if show_delta:
                delta = shares[1] - shares[0] if None not in shares else None
                out.append(
                    f'<div class="dual-delta">较基期 {number(delta, "pp", precision, change=True)}</div>'
                )
    if mode == "standalone":
        out.append(f'<p class="dual-note">{escape(source_note)}</p>')
    return "<style>" + CSS + "</style>" + "".join(out) + "</div>"
