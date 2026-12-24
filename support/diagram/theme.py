"""Visual tokens for the Diagram Base Capability.

The capability is domain-agnostic, so the theme is a plain, overridable
dataclass. Defaults follow the zihao raccoon visual identity
(cream ground, deep-blue ink, raccoon-gold accent) without importing any
project-specific business semantics.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class DumbbellTheme:
    paper: str = "#FFFFFF"
    ink: str = "#174A7C"
    ink_strong: str = "#06213D"
    muted: str = "#6B7C8F"
    rule: str = "rgba(23,74,124,0.14)"
    rule_solid: str = "rgba(23,74,124,0.28)"
    accent: str = "#D79A36"
    accent_tint: str = "rgba(215,154,54,0.16)"
    entity_a: str = "#174A7C"
    entity_a_tint: str = "rgba(23,74,124,0.10)"
    entity_b: str = "#D79A36"
    entity_b_tint: str = "rgba(215,154,54,0.16)"
    brown: str = "#7A4A24"
    # Existing report visual-system semantics for signed changes.
    positive: str = "#2A9D8F"
    negative: str = "#D95F59"
    # Local typography follows the diagram-design profile: one local family
    # for Chinese, Latin, numbers, labels and headings; no remote fonts.
    font_sans: str = '"Noto Sans CJK SC", sans-serif'
    font_mono: str = '"Noto Sans CJK SC", sans-serif'
    font_serif: str = '"Noto Sans CJK SC", sans-serif'


DEFAULT_THEME = DumbbellTheme()


# V2. Roles have separate namespaces even when their colours happen to match.
SERIES = {"current": DEFAULT_THEME.ink, "baseline": "#C06F45",
          "reference": DEFAULT_THEME.muted, "highlight": DEFAULT_THEME.accent}
DELTA = {1: DEFAULT_THEME.positive, -1: DEFAULT_THEME.negative, 0: "#6B7280"}
STATUS = {"PASS": DEFAULT_THEME.positive, "PARTIAL": DEFAULT_THEME.accent,
          "FAIL": DEFAULT_THEME.negative, "N/A": "#6B7280"}
CANVAS = {"compact": (560, 320), "standard": (1040, 440), "wide": (1200, 480),
          "tall": (1040, 0), "social": (1200, 1600), "slide": (1600, 900)}
TYPE = {"title": (18, 600), "subtitle": (14, 400), "value": (14, 600),
        "category": (13, 500), "tick": (12, 400), "legend": (12, 500), "note": (12, 400)}


def delta_color(value, mode="direction", better=None, role="current"):
    if mode == "series":
        return SERIES[role]
    if mode == "performance":
        if better not in ("higher", "lower"):
            raise ValueError("performance requires better=higher|lower")
        if better == "lower":
            value = -value
    elif mode != "direction":
        raise ValueError("invalid color_mode")
    return DELTA[(value > 0) - (value < 0)]


# Opt-in P2 visual tokens. Keep the existing V2 defaults for all other charts.
P2_COLORS = {
    "series.current": "#D27349", "series.baseline": "#B8B8B2", "series.baseline_bg": "#EDECE7",
    "text.primary": "#404040", "text.secondary": "#6B6B6B", "text.inverse": DEFAULT_THEME.paper,
    "grid.default": "#E8E8E5", "background.default": DEFAULT_THEME.paper, "brand.primary": DEFAULT_THEME.ink,
    "delta.positive": DELTA[1], "delta.negative": DELTA[-1], "delta.neutral": DELTA[0],
    **{"status."+key: color for key,color in STATUS.items()},
}
P2_TYPE = {"title": (22,600), "subtitle": (15,400), "value.primary": (18,600),
           "value.default": (14,500), "category": (14,500), "axis": (12,400),
           "legend": (12,400), "note": (12,400), "stage": (16,500), "raw": (16,400),
           "inverse_index": (19,700)}
P2_FONT = '"Noto Sans CJK SC","PingFang SC","Microsoft YaHei",sans-serif'
P2_LAYOUT = dict(bar_radius=0, line_primary_width=3, line_reference_width=2, grid_width=1,
                 point_radius=4, bar_fill_ratio=.72, padding=16, title_gap=24, label_gap=8,
                 legend_gap=16, note_gap=20, row_gap=16, bar_height=52, numeric_anchor="end",
                 border="none",shadow="none",gradient="none")


def p2_css():
    # CSS custom-property names use hyphens; the token table also carries
    # underscore aliases such as series.baseline_bg.
    variables = ";".join(
        f"--{key.replace('.', '-').replace('_', '-').lower()}:{color}" for key,color in P2_COLORS.items()
    )
    return f"{variables};font-family:{P2_FONT};font-variant-numeric:tabular-nums"


P2_THEME = DumbbellTheme(
    ink=P2_COLORS["series.current"], ink_strong=P2_COLORS["text.primary"],
    muted=P2_COLORS["text.secondary"], rule=P2_COLORS["grid.default"],
    rule_solid=P2_COLORS["series.baseline"], font_sans=P2_FONT,
)
P2_SERIES = {**SERIES, "current": P2_THEME.ink, "baseline": P2_THEME.rule_solid}
P2_STYLES = {**P2_TYPE, "tick": P2_TYPE["axis"], "value": P2_TYPE["value.default"]}
