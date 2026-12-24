"""JSON Chart Spec. Rates use percentage units (32.1 means 32.1%)."""

from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
from math import isclose, isfinite

from .theme import CANVAS, SERIES, delta_color


def number(value, unit="", precision=1, *, change=False):
    if value is None:
        return "—"
    rounded = Decimal(str(value)).quantize(Decimal(1).scaleb(-precision), rounding=ROUND_HALF_UP)
    sign = ("↑" if rounded > 0 else "↓") if change and rounded else ""
    digits = f"{abs(rounded) if change else rounded:,.{precision}f}" if rounded else "0"
    return sign + digits + (unit if unit in ("%", "pp", "") else " " + unit)


def numeric(v):
    return type(v) in (int, float) and isfinite(v)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def labels(items):
    return (
        isinstance(items, list)
        and items
        and all(isinstance(x, str) and x.strip() for x in items)
        and len(set(items)) == len(items)
    )


@dataclass(frozen=True)
class Metric:
    unit: str
    metric_type: str = "absolute"
    precision: int = 1
    denominator: str = ""
    name: str = ""
    base: float | None = None

    def validate(self):
        kind = self.metric_type
        require(isinstance(self.unit, str) and self.unit.strip(), "missing unit")
        require(type(self.precision) is int and 0 <= self.precision <= 6, "invalid precision")
        if kind in ("composition", "conversion_rate", "independent_rate"):
            require(
                self.unit == "%" and isinstance(self.denominator, str) and self.denominator.strip(),
                "rate requires % and denominator",
            )
        elif kind == "percentage_point":
            require(self.unit == "pp", "percentage_point requires pp")
        elif kind == "index":
            require(numeric(self.base) and self.base > 0, "index requires positive base")
        else:
            require(kind == "absolute" and self.unit not in ("%", "pp"), "invalid metric_type or unit")
        return self

    def format(self, v, *, change=False):
        return number(v, self.unit, self.precision, change=change)

    def check_values(self, row, values):
        kind = self.metric_type
        for v in values:
            if v is None:
                continue
            require(numeric(v), "non-finite value")
            if kind in ("composition", "independent_rate", "conversion_rate"):
                require(0 <= v <= 100, "percentage out of range")
            if kind == "percentage_point":
                require(abs(v) <= 100, "invalid pp")
        if kind == "composition":
            # A missing segment cannot be inferred from the residual.
            require(
                None not in values and abs(sum(values) - 100) <= 0.1 + 1e-9,
                "composition must total 100% per series",
            )
        if kind == "conversion_rate":
            a, b = row["numerator"], row["denominator"]
            require(len(a) == len(b) == len(values), "conversion length mismatch")
            for n, d, v in zip(a, b, values):
                require(numeric(n) and numeric(d) and 0 <= n <= d, "invalid numerator/denominator")
                require(
                    (v is None if not d else v is not None and isclose(v, n / d * 100)),
                    "conversion inconsistent with counts",
                )


@dataclass(frozen=True)
class ChartSpec:
    chart_type: str
    title: str
    categories: list
    series: list
    metric: Metric
    source_note: str
    subtitle: str = ""
    layout: str = "standard"
    mode: str = "standalone"
    theme: str = "raccoon"
    color_mode: str = "direction"
    better: str | None = None
    shared_scale: bool = True
    shared_categories: bool = True
    shared_bins: bool = True
    zero_baseline: bool = True
    bins: list | None = None
    medians: list | None = None
    median_unit: str = ""
    sample_sizes: list | None = None
    x_label: str = ""
    output: str = "svg"

    @classmethod
    def parse(cls, data):
        raw = dict(data)
        if raw.get("chart_type") == "matrix_table":
            raw.setdefault("output", "html")
        metric = Metric(**raw.pop("metric")).validate()
        s = cls(metric=metric, **raw)
        require(
            s.theme == "raccoon" and s.layout in CANVAS and s.mode in ("embedded", "standalone"),
            "invalid theme, layout or mode",
        )
        require(s.output == ("html" if s.chart_type == "matrix_table" else "svg"), "invalid output")
        require(
            all(x is True for x in (s.shared_scale, s.shared_categories, s.shared_bins, s.zero_baseline)),
            "independent scales, categories or bins are unsupported",
        )
        require(
            s.title.strip() and s.source_note.strip() and labels(s.categories),
            "missing title/source or invalid categories",
        )
        require(isinstance(s.series, list) and labels([r["key"] for r in s.series]), "invalid series keys")
        delta_color(1, s.color_mode, s.better)
        roles = [r["role"] for r in s.series]
        k = s.chart_type
        if k not in ("matrix_table", "heatmap"):
            require(labels(roles) and set(roles) <= SERIES.keys(), "invalid or duplicate roles")
        if k in (
            "indexed_comparison_funnel",
            "kpi_comparison",
            "dumbbell",
            "bullet",
            "comparison_histogram",
            "faceted_frequency_distribution",
        ):
            require(sorted(roles) == ["baseline", "current"], "requires current and baseline")
        if k in ("grouped_bar", "grouped_ranked_bar", "stacked_100"):
            require(len(roles) >= 2, "multiple series required")
        if k == "kpi_comparison":
            require(len(s.categories) == 1, "KPI needs one category")
        if k == "diverging_bar":
            require(len(roles) == 1, "one delta series required")
        if k in ("stacked_100", "comparison_histogram", "faceted_frequency_distribution"):
            require(metric.metric_type == "composition", "requires composition")
        if k in ("comparison_histogram", "faceted_frequency_distribution"):
            require(
                isinstance(s.bins, list)
                and len(s.bins) == len(s.categories)
                and all(numeric(b) for b in s.bins)
                and sorted(set(s.bins)) == s.bins,
                "expected increasing bin lower bounds",
            )
        if k == "faceted_frequency_distribution":
            require(len(s.series) == 2, "faceted frequency distribution requires exactly two panels")
            require(
                isinstance(s.medians, list)
                and len(s.medians) == len(s.series)
                and all(v is None or numeric(v) for v in s.medians),
                "expected one numeric median (or null) per panel",
            )
            require(
                all(v is None or v >= s.bins[0] for v in s.medians),
                "median below first bin",
            )
            require(isinstance(s.median_unit, str), "invalid median_unit")
            require(
                s.sample_sizes is None
                or (
                    isinstance(s.sample_sizes, list)
                    and len(s.sample_sizes) == len(s.series)
                    and all(type(v) is int and v >= 0 for v in s.sample_sizes)
                ),
                "expected one non-negative integer sample size per panel",
            )
            require(isinstance(s.x_label, str), "invalid x_label")
        if k == "indexed_comparison_funnel":
            require(
                metric.metric_type == "index" and metric.base == 100 and metric.unit == "%",
                "funnel requires index with base 100%",
            )
        for r in s.series:
            require(
                set(r) <= {"key", "role", "values", "numerator", "denominator", "metric"},
                "unexpected series field, use chart-level categories, scale and bins",
            )
            values = r["values"]
            require(isinstance(values, list) and len(values) == len(s.categories), "category length mismatch")
            if k == "matrix_table":
                require(r["role"] in SERIES, "invalid role")
                column = Metric(**r["metric"]).validate()
            else:
                require("metric" not in r, "series cannot override metric")
                column = metric
            if k != "stacked_100":
                column.check_values(r, values)
            if k == "heatmap":
                require(r["role"] in SERIES, "invalid role")
            if k == "waterfall":
                require(
                    len(roles) == 1 and metric.metric_type == "absolute" and None not in values,
                    "waterfall needs one complete absolute series",
                )
            if k not in ("matrix_table", "diverging_bar", "waterfall"):
                require(all(v is None or v >= 0 for v in values), "negative magnitude")
        if k == "stacked_100":
            for group in zip(*(r["values"] for r in s.series)):
                metric.check_values({}, group)
        if k == "bullet":
            current = next(r for r in s.series if r["role"] == "current")
            require(None not in current["values"], "bullet current values must be complete")
        return s

    def pair(self):
        by_role = {r["role"]: r["values"] for r in self.series}
        return zip(by_role["baseline"], by_role["current"])
