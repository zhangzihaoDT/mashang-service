"""Data contracts for the Diagram Base Capability.

Currently defines one reusable chart primitive:

    Milestone Temporal Dumbbell — compare two entities' time positions
    across a set of corresponding milestones, plus the time delta.

The contract is intentionally flat: one row per milestone, mirroring the
standard tabular shape used in business analysis work.

    milestone, entity_a, date_a, event_a, entity_b, date_b, event_b

`delta_days` is always derived (date_b - date_a) and never supplied by the
caller, so the rendered figure and the JSON contract can never disagree.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field, asdict
from datetime import date, datetime
from typing import Any, Optional

CHART_TYPE_MILESTONE_DUMBBELL = "milestone_temporal_dumbbell"

_DATE_FORMATS = ("%Y-%m-%d", "%Y/%m/%d", "%Y.%m.%d")


class DumbbellValidationError(ValueError):
    """Raised when a milestone dumbbell chart's input is not renderable."""


def parse_date(value: Any) -> date:
    """Parse a date-like value into a ``datetime.date``.

    Accepts ``date``, ``datetime``, and the string formats
    ``YYYY-MM-DD`` / ``YYYY/MM/DD`` / ``YYYY.MM.DD``.
    """
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        text = value.strip()
        for fmt in _DATE_FORMATS:
            try:
                return datetime.strptime(text, fmt).date()
            except ValueError:
                continue
    raise DumbbellValidationError(
        f"Invalid date {value!r}; expected YYYY-MM-DD"
    )


@dataclass
class MilestoneDumbbellRow:
    """One milestone and the two entities' event dates for it."""

    milestone: str
    date_a: Any
    date_b: Any
    entity_a: str = ""
    event_a: str = ""
    entity_b: str = ""
    event_b: str = ""

    @property
    def parsed_date_a(self) -> date:
        return parse_date(self.date_a)

    @property
    def parsed_date_b(self) -> date:
        return parse_date(self.date_b)

    @property
    def delta_days(self) -> int:
        """Signed gap in days, computed as ``date_b - date_a``."""
        return (self.parsed_date_b - self.parsed_date_a).days

    @property
    def anchor_date(self) -> date:
        """Earlier of the two dates — used for stable row ordering."""
        return min(self.parsed_date_a, self.parsed_date_b)

    def to_dict(self) -> dict:
        return {
            "milestone": self.milestone,
            "entity_a": self.entity_a,
            "date_a": self.parsed_date_a.isoformat(),
            "event_a": self.event_a,
            "entity_b": self.entity_b,
            "date_b": self.parsed_date_b.isoformat(),
            "event_b": self.event_b,
            "delta_days": self.delta_days,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "MilestoneDumbbellRow":
        return cls(
            milestone=str(data.get("milestone", "")),
            date_a=data.get("date_a", ""),
            date_b=data.get("date_b", ""),
            entity_a=str(data.get("entity_a", "") or ""),
            event_a=str(data.get("event_a", "") or ""),
            entity_b=str(data.get("entity_b", "") or ""),
            event_b=str(data.get("event_b", "") or ""),
        )


@dataclass
class MilestoneDumbbellChart:
    """A milestone temporal dumbbell chart definition."""

    rows: list[MilestoneDumbbellRow] = field(default_factory=list)
    title: str = ""
    subtitle: str = ""
    entity_a: str = ""
    entity_b: str = ""
    source_note: str = ""
    chart_type: str = CHART_TYPE_MILESTONE_DUMBBELL

    def validate(self) -> "MilestoneDumbbellChart":
        """Validate the chart and resolve the two entity names in place.

        Raises :class:`DumbbellValidationError` with an actionable message.
        """
        if not self.rows:
            raise DumbbellValidationError("chart needs at least one milestone row")

        seen: set[str] = set()
        for index, row in enumerate(self.rows):
            milestone = row.milestone.strip()
            if not milestone:
                raise DumbbellValidationError(f"row[{index}] has an empty milestone")
            if milestone in seen:
                raise DumbbellValidationError(
                    f"duplicate milestone {milestone!r}; each milestone must appear once"
                )
            seen.add(milestone)
            try:
                row.parsed_date_a
                row.parsed_date_b
            except DumbbellValidationError as exc:
                raise DumbbellValidationError(
                    f"row[{index}] milestone {milestone!r}: {exc}"
                ) from exc

        self.entity_a = self._resolve_entity("a")
        self.entity_b = self._resolve_entity("b")
        return self

    def _resolve_entity(self, side: str) -> str:
        chart_name = str(getattr(self, f"entity_{side}") or "").strip()
        row_names = {
            str(getattr(row, f"entity_{side}") or "").strip()
            for row in self.rows
        }
        row_names.discard("")

        if chart_name:
            conflicting = sorted(name for name in row_names if name != chart_name)
            if conflicting:
                raise DumbbellValidationError(
                    f"entity_{side} {chart_name!r} conflicts with row value(s) {conflicting}"
                )
            return chart_name
        if len(row_names) == 1:
            return next(iter(row_names))
        if len(row_names) > 1:
            raise DumbbellValidationError(
                f"entity_{side} is ambiguous across rows: {sorted(row_names)}; "
                f"set a chart-level entity_{side}"
            )
        raise DumbbellValidationError(f"entity_{side} is required")

    def sorted_rows(self) -> list[MilestoneDumbbellRow]:
        """Rows ordered by their earlier endpoint date (stable)."""
        return sorted(self.rows, key=lambda row: (row.anchor_date, row.milestone))

    def to_dict(self) -> dict:
        rows = []
        for row in self.sorted_rows():
            data = row.to_dict()
            data["entity_a"] = self.entity_a or data["entity_a"]
            data["entity_b"] = self.entity_b or data["entity_b"]
            rows.append(data)
        return {
            "chart_type": self.chart_type,
            "title": self.title,
            "subtitle": self.subtitle,
            "entity_a": self.entity_a,
            "entity_b": self.entity_b,
            "source_note": self.source_note,
            "rows": rows,
        }

    def to_json(self, indent: int = 2) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False, indent=indent)

    @classmethod
    def from_dict(cls, data: dict) -> "MilestoneDumbbellChart":
        raw_rows = data.get("rows", [])
        if not isinstance(raw_rows, list):
            raise DumbbellValidationError("'rows' must be a list of milestone objects")
        return cls(
            rows=[MilestoneDumbbellRow.from_dict(row) for row in raw_rows],
            title=str(data.get("title", "") or ""),
            subtitle=str(data.get("subtitle", "") or ""),
            entity_a=str(data.get("entity_a", "") or ""),
            entity_b=str(data.get("entity_b", "") or ""),
            source_note=str(data.get("source_note", "") or ""),
        )


# ---------------------------------------------------------------------------
# Comparison Line — compare several entities on the same ordered categories
# ---------------------------------------------------------------------------

CHART_TYPE_COMPARISON_LINE = "comparison_line"

LINE_ROLES = ("own", "peer")


class ComparisonLineValidationError(ValueError):
    """Raised when a comparison line chart's input is not renderable."""


def _coerce_number(value: Any, where: str) -> float:
    if isinstance(value, bool) or value is None:
        raise ComparisonLineValidationError(f"{where} must be a number, got {value!r}")
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ComparisonLineValidationError(
            f"{where} must be a number, got {value!r}"
        ) from exc
    if number != number or number in (float("inf"), float("-inf")):
        raise ComparisonLineValidationError(f"{where} must be finite, got {value!r}")
    return number


@dataclass
class ComparisonLineSeries:
    """One entity's values across the chart's ordered categories.

    ``role`` only drives visual emphasis (``own`` = the subject of the
    analysis, always solid and heavier); it carries no business meaning.
    ``color`` / ``dash`` are optional overrides on top of the default palette.
    """

    name: str
    values: list[float] = field(default_factory=list)
    role: str = "peer"
    color: str = ""
    dash: str = ""

    def to_dict(self) -> dict:
        payload = {
            "name": self.name,
            "role": self.role,
            "values": list(self.values),
        }
        if self.color:
            payload["color"] = self.color
        if self.dash:
            payload["dash"] = self.dash
        return payload

    @classmethod
    def from_dict(cls, data: dict) -> "ComparisonLineSeries":
        if not isinstance(data, dict):
            raise ComparisonLineValidationError("each series must be an object")
        raw_values = data.get("values", [])
        if not isinstance(raw_values, (list, tuple)):
            raise ComparisonLineValidationError("series 'values' must be a list")
        return cls(
            name=str(data.get("name", "") or ""),
            values=list(raw_values),
            role=str(data.get("role", "peer") or "peer"),
            color=str(data.get("color", "") or ""),
            dash=str(data.get("dash", "") or ""),
        )


@dataclass
class ComparisonLineChart:
    """A multi-entity comparison line chart over ordered categories."""

    categories: list[str] = field(default_factory=list)
    series: list[ComparisonLineSeries] = field(default_factory=list)
    title: str = ""
    subtitle: str = ""
    x_label: str = ""
    y_label: str = ""
    source_note: str = ""
    y_min: Optional[float] = None
    y_max: Optional[float] = None
    y_step: Optional[float] = None
    markers: Optional[bool] = None
    decimals: int = 0
    value_suffix: str = ""
    chart_type: str = CHART_TYPE_COMPARISON_LINE

    def validate(self) -> "ComparisonLineChart":
        """Validate the chart in place and normalise numeric values."""
        categories = [str(c).strip() for c in self.categories]
        if len(categories) < 2:
            raise ComparisonLineValidationError("chart needs at least two categories")
        if any(not c for c in categories):
            raise ComparisonLineValidationError("categories cannot be empty")
        if len(set(categories)) != len(categories):
            raise ComparisonLineValidationError("categories must be unique")
        self.categories = categories

        if len(self.series) < 2:
            raise ComparisonLineValidationError("chart needs at least two series")

        names: set[str] = set()
        own_count = 0
        for index, item in enumerate(self.series):
            name = str(item.name).strip()
            if not name:
                raise ComparisonLineValidationError(f"series[{index}] has an empty name")
            if name in names:
                raise ComparisonLineValidationError(
                    f"duplicate series name {name!r}; each series must appear once"
                )
            names.add(name)
            item.name = name

            if len(item.values) != len(categories):
                raise ComparisonLineValidationError(
                    f"series {name!r} has {len(item.values)} values but the chart has "
                    f"{len(categories)} categories"
                )
            item.values = [
                _coerce_number(value, f"series {name!r} value[{i}]")
                for i, value in enumerate(item.values)
            ]

            if item.role not in LINE_ROLES:
                raise ComparisonLineValidationError(
                    f"series {name!r} role must be one of {LINE_ROLES}, got {item.role!r}"
                )
            if item.role == "own":
                own_count += 1
        if own_count > 1:
            raise ComparisonLineValidationError("at most one series can use role='own'")

        if not 0 <= int(self.decimals) <= 3:
            raise ComparisonLineValidationError("decimals must be between 0 and 3")
        self.decimals = int(self.decimals)

        for attr in ("y_min", "y_max", "y_step"):
            value = getattr(self, attr)
            if value is not None:
                setattr(self, attr, _coerce_number(value, attr))
        if self.y_step is not None and self.y_step <= 0:
            raise ComparisonLineValidationError("y_step must be positive")
        if (
            self.y_min is not None
            and self.y_max is not None
            and self.y_max <= self.y_min
        ):
            raise ComparisonLineValidationError("y_max must be greater than y_min")
        return self

    @property
    def own_series(self) -> Optional[ComparisonLineSeries]:
        for item in self.series:
            if item.role == "own":
                return item
        return None

    def value_bounds(self) -> tuple[float, float]:
        values = [value for item in self.series for value in item.values]
        return min(values), max(values)

    def to_dict(self) -> dict:
        return {
            "chart_type": self.chart_type,
            "title": self.title,
            "subtitle": self.subtitle,
            "x_label": self.x_label,
            "y_label": self.y_label,
            "source_note": self.source_note,
            "categories": list(self.categories),
            "series": [item.to_dict() for item in self.series],
            "y_min": self.y_min,
            "y_max": self.y_max,
            "y_step": self.y_step,
            "markers": self.markers,
            "decimals": self.decimals,
            "value_suffix": self.value_suffix,
        }

    def to_json(self, indent: int = 2) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False, indent=indent)

    @classmethod
    def from_dict(cls, data: dict) -> "ComparisonLineChart":
        if not isinstance(data, dict):
            raise ComparisonLineValidationError("input JSON must be an object")
        raw_categories = data.get("categories", [])
        raw_series = data.get("series", [])
        if not isinstance(raw_categories, (list, tuple)):
            raise ComparisonLineValidationError("'categories' must be a list")
        if not isinstance(raw_series, list):
            raise ComparisonLineValidationError("'series' must be a list of objects")
        markers = data.get("markers", None)
        return cls(
            categories=list(raw_categories),
            series=[ComparisonLineSeries.from_dict(item) for item in raw_series],
            title=str(data.get("title", "") or ""),
            subtitle=str(data.get("subtitle", "") or ""),
            x_label=str(data.get("x_label", "") or ""),
            y_label=str(data.get("y_label", "") or ""),
            source_note=str(data.get("source_note", "") or ""),
            y_min=data.get("y_min"),
            y_max=data.get("y_max"),
            y_step=data.get("y_step"),
            markers=None if markers is None else bool(markers),
            decimals=int(data.get("decimals", 0) or 0),
            value_suffix=str(data.get("value_suffix", "") or ""),
        )


# ---------------------------------------------------------------------------
# Ranked Bar — deterministic bars built from a typed data contract
# ---------------------------------------------------------------------------

CHART_TYPE_RANKED_BAR = "ranked_bar"
MAX_RANKED_BAR_SERIES = 6


class RankedBarValidationError(ValueError):
    """Raised when a ranked bar chart's input is not renderable."""


@dataclass
class RankedBarSeries:
    """One value series in a ranked bar chart."""

    name: str
    values: list[float] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {"name": self.name, "values": list(self.values)}

    @classmethod
    def from_dict(cls, data: dict) -> "RankedBarSeries":
        if not isinstance(data, dict):
            raise RankedBarValidationError("each bar series must be an object")
        raw_values = data.get("values", [])
        if not isinstance(raw_values, (list, tuple)):
            raise RankedBarValidationError("bar series 'values' must be a list")
        return cls(
            name=str(data.get("name", "") or ""),
            values=list(raw_values),
        )


@dataclass
class RankedBarChart:
    """Horizontal ranked bars; optional one-level stacked series.

    A missing value is never represented as null: the contract requires every
    category × series cell to be an explicit finite non-negative number. The
    Result Contract adapter rejects absent cells; only a real zero returned by
    the Operator may be rendered as zero.
    """

    categories: list[str] = field(default_factory=list)
    series: list[RankedBarSeries] = field(default_factory=list)
    title: str = ""
    subtitle: str = ""
    source_note: str = ""
    value_suffix: str = ""
    value_label: str = ""
    category_label: str = "类别"
    decimals: int = 0
    highlight_category: str = ""
    chart_type: str = CHART_TYPE_RANKED_BAR

    def validate(self) -> "RankedBarChart":
        categories = [str(c).strip() for c in self.categories]
        if not categories:
            raise RankedBarValidationError("ranked bar chart needs at least one category")
        if any(not c for c in categories):
            raise RankedBarValidationError("categories cannot be empty")
        if len(set(categories)) != len(categories):
            raise RankedBarValidationError("categories must be unique")
        self.categories = categories

        if not self.series:
            raise RankedBarValidationError("ranked bar chart needs at least one series")
        if len(self.series) > MAX_RANKED_BAR_SERIES:
            raise RankedBarValidationError(
                f"ranked bar chart supports at most {MAX_RANKED_BAR_SERIES} series; "
                "split the chart instead of merging categories"
            )
        names: set[str] = set()
        for i, item in enumerate(self.series):
            name = str(item.name).strip()
            if not name:
                raise RankedBarValidationError(f"series[{i}] has an empty name")
            if name in names:
                raise RankedBarValidationError(f"duplicate series name {name!r}")
            names.add(name)
            item.name = name
            if len(item.values) != len(categories):
                raise RankedBarValidationError(
                    f"series {name!r} has {len(item.values)} values but the chart has "
                    f"{len(categories)} categories"
                )
            values: list[float] = []
            for j, raw in enumerate(item.values):
                if raw is None:
                    raise RankedBarValidationError(
                        f"series {name!r} value[{j}] is missing; import a complete numeric "
                        "contract; the chart layer never synthesizes a zero"
                    )
                try:
                    value = _coerce_number(raw, f"series {name!r} value[{j}]")
                except ComparisonLineValidationError as exc:
                    raise RankedBarValidationError(str(exc)) from exc
                if value < 0:
                    raise RankedBarValidationError(
                        f"series {name!r} value[{j}] must be non-negative for ranked bars"
                    )
                values.append(value)
            item.values = values

        if not 0 <= int(self.decimals) <= 3:
            raise RankedBarValidationError("decimals must be between 0 and 3")
        self.decimals = int(self.decimals)
        if self.highlight_category and self.highlight_category not in categories:
            raise RankedBarValidationError("highlight_category must match a category")
        return self

    def category_totals(self) -> list[float]:
        return [sum(item.values[i] for item in self.series) for i in range(len(self.categories))]

    def value_bounds(self) -> tuple[float, float]:
        totals = self.category_totals()
        return min(totals), max(totals)

    def to_dict(self) -> dict:
        return {
            "chart_type": self.chart_type,
            "title": self.title,
            "subtitle": self.subtitle,
            "source_note": self.source_note,
            "value_suffix": self.value_suffix,
            "value_label": self.value_label,
            "category_label": self.category_label,
            "decimals": self.decimals,
            "highlight_category": self.highlight_category,
            "categories": list(self.categories),
            "series": [item.to_dict() for item in self.series],
        }

    def to_json(self, indent: int = 2) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False, indent=indent)

    @classmethod
    def from_dict(cls, data: dict) -> "RankedBarChart":
        if not isinstance(data, dict):
            raise RankedBarValidationError("input JSON must be an object")
        raw_categories = data.get("categories", [])
        raw_series = data.get("series", [])
        if not isinstance(raw_categories, (list, tuple)):
            raise RankedBarValidationError("'categories' must be a list")
        if not isinstance(raw_series, list):
            raise RankedBarValidationError("'series' must be a list of objects")
        return cls(
            categories=list(raw_categories),
            series=[RankedBarSeries.from_dict(item) for item in raw_series],
            title=str(data.get("title", "") or ""),
            subtitle=str(data.get("subtitle", "") or ""),
            source_note=str(data.get("source_note", "") or ""),
            value_suffix=str(data.get("value_suffix", "") or ""),
            value_label=str(data.get("value_label", "") or ""),
            category_label=str(data.get("category_label", "类别") or "类别"),
            decimals=int(data.get("decimals", 0) or 0),
            highlight_category=str(data.get("highlight_category", "") or ""),
        )


# ---------------------------------------------------------------------------
# Trend Line — one series on a true calendar-time axis
# ---------------------------------------------------------------------------

CHART_TYPE_TREND_LINE = "trend_line"
TREND_GRANULARITIES = ("date", "month")

_MONTH_PERIOD_RE = re.compile(r"^(?P<year>\d{4})-(?P<month>0[1-9]|1[0-2])$")
_ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class TrendLineValidationError(ValueError):
    """Raised when a trend line chart's input is not renderable."""


def parse_trend_period(value: Any, granularity: str) -> tuple[str, int]:
    """Return ``(canonical_period, calendar_key)`` for a trend observation.

    ``month`` accepts ``YYYY-MM`` and a month-start date (``YYYY-MM-01``), as
    emitted by the automotive sales contract. A non-first-day date is rejected
    because silently dropping the day would change the declared granularity.
    ``date`` accepts the existing Diagram date formats and requires a valid
    calendar date. ``calendar_key`` is ordered and allows proportional spacing.
    """
    if granularity not in TREND_GRANULARITIES:
        raise TrendLineValidationError(
            f"granularity must be one of {TREND_GRANULARITIES}, got {granularity!r}"
        )
    if not value:
        raise TrendLineValidationError("period must not be empty")
    if granularity == "month":
        if not isinstance(value, str):
            raise TrendLineValidationError(
                f"month period must be a string, got {value!r}"
            )
        text = value.strip()
        match = _MONTH_PERIOD_RE.fullmatch(text)
        if match:
            year, month = int(match.group("year")), int(match.group("month"))
        elif _ISO_DATE_RE.fullmatch(text):
            try:
                parsed = datetime.strptime(text, "%Y-%m-%d").date()
            except ValueError as exc:
                raise TrendLineValidationError(f"invalid month period {value!r}") from exc
            if parsed.day != 1:
                raise TrendLineValidationError(
                    f"month granularity expects YYYY-MM or YYYY-MM-01, got {value!r}"
                )
            year, month = parsed.year, parsed.month
        else:
            raise TrendLineValidationError(
                f"invalid month period {value!r}; expected YYYY-MM or YYYY-MM-01"
            )
        return f"{year:04d}-{month:02d}", year * 12 + month - 1
    try:
        parsed = parse_date(value)
    except DumbbellValidationError as exc:
        raise TrendLineValidationError(
            f"invalid date period {value!r}; expected YYYY-MM-DD"
        ) from exc
    return parsed.isoformat(), parsed.toordinal()


@dataclass
class TrendLinePoint:
    """One observed period and its numeric value."""

    period: Any
    value: Any

    def to_dict(self) -> dict:
        return {"period": self.period, "value": self.value}

    @classmethod
    def from_dict(cls, data: dict) -> "TrendLinePoint":
        if not isinstance(data, dict):
            raise TrendLineValidationError("each trend point must be an object")
        if "period" not in data or "value" not in data:
            raise TrendLineValidationError("each trend point needs 'period' and 'value'")
        return cls(period=data.get("period"), value=data.get("value"))


@dataclass
class TrendLineChart:
    """Single numeric series on a true calendar-time axis.

    Missing periods are never zero-filled or interpolated. Gaps are derived
    from the declared granularity and made explicit in ``missing_gaps``; the
    renderer breaks the line at every gap.
    """

    points: list[TrendLinePoint] = field(default_factory=list)
    granularity: str = ""
    title: str = ""
    subtitle: str = ""
    x_label: str = ""
    y_label: str = ""
    source_note: str = ""
    y_min: Optional[float] = None
    y_max: Optional[float] = None
    y_step: Optional[float] = None
    markers: Optional[bool] = None
    decimals: int = 0
    value_suffix: str = ""
    chart_type: str = CHART_TYPE_TREND_LINE

    def validate(self) -> "TrendLineChart":
        if self.granularity not in TREND_GRANULARITIES:
            raise TrendLineValidationError(
                f"granularity is required and must be one of {TREND_GRANULARITIES}, "
                f"got {self.granularity!r}"
            )
        if len(self.points) < 2:
            raise TrendLineValidationError("trend line needs at least two points")

        seen: set[str] = set()
        previous_key: Optional[int] = None
        normalized: list[TrendLinePoint] = []
        for index, point in enumerate(self.points):
            try:
                period, key = parse_trend_period(point.period, self.granularity)
            except TrendLineValidationError as exc:
                raise TrendLineValidationError(f"point[{index}]: {exc}") from exc
            if period in seen:
                raise TrendLineValidationError(
                    f"duplicate time point {period!r}; each period must appear once"
                )
            if previous_key is not None and key < previous_key:
                raise TrendLineValidationError(
                    f"time points must be sorted ascending; {period!r} follows an "
                    "later period"
                )
            seen.add(period)
            previous_key = key
            try:
                value = _coerce_number(point.value, f"period {period!r}")
            except ComparisonLineValidationError as exc:
                raise TrendLineValidationError(str(exc)) from exc
            normalized.append(TrendLinePoint(period=period, value=value))
        self.points = normalized

        if not 0 <= int(self.decimals) <= 3:
            raise TrendLineValidationError("decimals must be between 0 and 3")
        self.decimals = int(self.decimals)
        for attr in ("y_min", "y_max", "y_step"):
            value = getattr(self, attr)
            if value is not None:
                try:
                    value = _coerce_number(value, attr)
                except ComparisonLineValidationError as exc:
                    raise TrendLineValidationError(str(exc)) from exc
                setattr(self, attr, value)
        if self.y_step is not None and self.y_step <= 0:
            raise TrendLineValidationError("y_step must be positive")
        if self.y_min is not None and self.y_max is not None and self.y_max <= self.y_min:
            raise TrendLineValidationError("y_max must be greater than y_min")
        return self

    def value_bounds(self) -> tuple[float, float]:
        values = [point.value for point in self.points]
        return min(values), max(values)

    def missing_gaps(self) -> list[dict]:
        """Return only the inferred missing-period spans (never filled values).

        The declaration is deliberately conservative: ``month`` means every
        calendar month between observations should exist; ``date`` means every
        calendar day should exist. Whether a gap is valid business absence or
        missing data is a business question, so this method only reports it.
        """
        gaps: list[dict] = []
        for previous, current in zip(self.points, self.points[1:]):
            _, previous_key = parse_trend_period(previous.period, self.granularity)
            _, current_key = parse_trend_period(current.period, self.granularity)
            missing = current_key - previous_key - 1
            if missing > 0:
                gaps.append({
                    "after": previous.period,
                    "before": current.period,
                    "count": missing,
                })
        return gaps

    def missing_description(self) -> str:
        gaps = self.missing_gaps()
        if not gaps:
            return ""
        unit = "个月" if self.granularity == "month" else "天"
        if len(gaps) <= 4:
            spans = "；".join(
                f"{gap['after']} 后、{gap['before']} 前缺 {gap['count']} {unit}"
                for gap in gaps
            )
        else:
            total = sum(gap["count"] for gap in gaps)
            spans = f"共缺 {total} {unit}，{len(gaps)} 段缺口"
        return f"缺期（未返回）：{spans}；不补零、不插值、不连线"

    def to_dict(self) -> dict:
        return {
            "chart_type": self.chart_type,
            "granularity": self.granularity,
            "title": self.title,
            "subtitle": self.subtitle,
            "x_label": self.x_label,
            "y_label": self.y_label,
            "source_note": self.source_note,
            "points": [point.to_dict() for point in self.points],
            "missing_periods": self.missing_gaps(),
            "y_min": self.y_min,
            "y_max": self.y_max,
            "y_step": self.y_step,
            "markers": self.markers,
            "decimals": self.decimals,
            "value_suffix": self.value_suffix,
        }

    def to_json(self, indent: int = 2) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False, indent=indent)

    @classmethod
    def from_dict(cls, data: dict) -> "TrendLineChart":
        if not isinstance(data, dict):
            raise TrendLineValidationError("input JSON must be an object")
        raw_points = data.get("points", [])
        if not isinstance(raw_points, list):
            raise TrendLineValidationError("'points' must be a list of objects")
        markers = data.get("markers", None)
        return cls(
            points=[TrendLinePoint.from_dict(item) for item in raw_points],
            granularity=str(data.get("granularity", "") or ""),
            title=str(data.get("title", "") or ""),
            subtitle=str(data.get("subtitle", "") or ""),
            x_label=str(data.get("x_label", "") or ""),
            y_label=str(data.get("y_label", "") or ""),
            source_note=str(data.get("source_note", "") or ""),
            y_min=data.get("y_min"),
            y_max=data.get("y_max"),
            y_step=data.get("y_step"),
            markers=None if markers is None else bool(markers),
            decimals=int(data.get("decimals", 0) or 0),
            value_suffix=str(data.get("value_suffix", "") or ""),
        )


# ---------------------------------------------------------------------------
# Diverging Bar — signed values around one zero baseline
# ---------------------------------------------------------------------------

CHART_TYPE_DIVERGING_BAR = "diverging_bar"
DIVERGING_VALUE_KINDS = ("percentage", "percentage_point", "absolute")
DIVERGING_SORT_ORDERS = ("descending", "ascending", "input")


class DivergingBarValidationError(ValueError):
    """Raised when a diverging bar chart's input is not renderable."""


@dataclass
class DivergingBarChart:
    """Category values that may be positive, negative, or explicitly zero.

    ``value_kind`` is mandatory and is never inferred by the adapter: a
    percentage (%), a percentage-point difference, and an absolute count are
    different business metrics. Sorting is stable and deterministic.
    """

    categories: list[str] = field(default_factory=list)
    values: list[Any] = field(default_factory=list)
    value_kind: str = ""
    title: str = ""
    subtitle: str = ""
    source_note: str = ""
    value_suffix: str = ""
    value_label: str = ""
    category_label: str = "类别"
    sort_order: str = "descending"
    decimals: int = 1
    chart_type: str = CHART_TYPE_DIVERGING_BAR

    def validate(self) -> "DivergingBarChart":
        categories = [str(category).strip() for category in self.categories]
        if not categories:
            raise DivergingBarValidationError("diverging bar chart needs at least one category")
        if any(not category for category in categories):
            raise DivergingBarValidationError("categories cannot be empty")
        if len(set(categories)) != len(categories):
            raise DivergingBarValidationError("categories must be unique")
        self.categories = categories

        if len(self.values) != len(categories):
            raise DivergingBarValidationError(
                f"chart has {len(self.values)} values but {len(categories)} categories"
            )
        if self.value_kind not in DIVERGING_VALUE_KINDS:
            raise DivergingBarValidationError(
                "value_kind is required and must be one of "
                f"{DIVERGING_VALUE_KINDS}, got {self.value_kind!r}"
            )
        if self.sort_order not in DIVERGING_SORT_ORDERS:
            raise DivergingBarValidationError(
                f"sort_order must be one of {DIVERGING_SORT_ORDERS}, got {self.sort_order!r}"
            )
        if not 0 <= int(self.decimals) <= 3:
            raise DivergingBarValidationError("decimals must be between 0 and 3")
        self.decimals = int(self.decimals)

        values: list[float] = []
        for index, raw in enumerate(self.values):
            try:
                values.append(_coerce_number(raw, f"value[{index}]"))
            except ComparisonLineValidationError as exc:
                raise DivergingBarValidationError(str(exc)) from exc

        indices = list(range(len(categories)))
        if self.sort_order == "descending":
            indices.sort(key=lambda i: (-values[i], i))
        elif self.sort_order == "ascending":
            indices.sort(key=lambda i: (values[i], i))
        self.categories = [categories[i] for i in indices]
        self.values = [values[i] for i in indices]
        return self

    def display_suffix(self) -> str:
        if self.value_suffix:
            return self.value_suffix
        if self.value_kind == "percentage":
            return "%"
        if self.value_kind == "percentage_point":
            return "个百分点"
        return ""

    def value_bounds(self) -> tuple[float, float]:
        return min(self.values), max(self.values)

    def sign_counts(self) -> dict[str, int]:
        return {
            "positive": sum(value > 0 for value in self.values),
            "negative": sum(value < 0 for value in self.values),
            "zero": sum(value == 0 for value in self.values),
        }

    def to_dict(self) -> dict:
        return {
            "chart_type": self.chart_type,
            "title": self.title,
            "subtitle": self.subtitle,
            "source_note": self.source_note,
            "categories": list(self.categories),
            "values": list(self.values),
            "value_kind": self.value_kind,
            "value_suffix": self.value_suffix,
            "value_label": self.value_label,
            "category_label": self.category_label,
            "sort_order": self.sort_order,
            "decimals": self.decimals,
        }

    def to_json(self, indent: int = 2) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False, indent=indent)

    @classmethod
    def from_dict(cls, data: dict) -> "DivergingBarChart":
        if not isinstance(data, dict):
            raise DivergingBarValidationError("input JSON must be an object")
        raw_categories = data.get("categories", [])
        raw_values = data.get("values", [])
        if not isinstance(raw_categories, (list, tuple)):
            raise DivergingBarValidationError("'categories' must be a list")
        if not isinstance(raw_values, (list, tuple)):
            raise DivergingBarValidationError("'values' must be a list")
        return cls(
            categories=list(raw_categories),
            values=list(raw_values),
            value_kind=str(data.get("value_kind", "") or ""),
            title=str(data.get("title", "") or ""),
            subtitle=str(data.get("subtitle", "") or ""),
            source_note=str(data.get("source_note", "") or ""),
            value_suffix=str(data.get("value_suffix", "") or ""),
            value_label=str(data.get("value_label", "") or ""),
            category_label=str(data.get("category_label", "类别") or "类别"),
            sort_order=str(data.get("sort_order", "descending") or "descending"),
            decimals=int(data.get("decimals", 1) if data.get("decimals") is not None else 1),
        )
