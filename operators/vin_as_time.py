"""VIN AS Time Analyzer, V1.1.0.

AS refers to source field real_as_offline_time, not a verified production date.
All timestamps are naive local source timestamps.

The primary capabilities are sequence-local integrity, correlation, ordering and
time-field comparison analysis. Missing-time interpolation is retained as an
optional capability; interpolated times are estimates, never measured facts.
"""
from __future__ import annotations

import argparse
from bisect import bisect_left
from collections import Counter, defaultdict
import csv
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from itertools import chain
import json
import math
import re
import statistics
import sys
from typing import Iterable, Mapping

VERSION = "1.1.0"
SOURCE_FIELD = "real_as_offline_time"
DEFAULT_TIME_FIELDS = (
    "real_as_offline_time",
    "real_qc_offline_time",
    "first_in_inv_time",
    "actual_in_inv_time",
    "actual_waybill_out_time",
    "real_in_dc_time",
    "out_delivery_center_time",
    "schedule_effective_time",
    "order_binding_time",
    "real_out_vdc_time",
    "attribute_dealer_date",
)
VIN_CHARS = re.compile(r"^[A-HJ-NPR-Z0-9]{17}$")
SERIAL_RE = re.compile(r"^[0-9]{6}$")
TRANSLIT = dict(zip("ABCDEFGHJKLMNPRSTUVWXYZ", (1,2,3,4,5,6,7,8,1,2,3,4,5,7,9,2,3,4,5,6,7,8,9)))
TRANSLIT.update({str(i): i for i in range(10)})
WEIGHTS = (8,7,6,5,4,3,2,10,0,9,8,7,6,5,4,3,2)
_EPOCH = datetime(1970, 1, 1)


def parse_vin(vin: str) -> tuple[str, int]:
    """Return (sequence_key, numeric_serial); validate 17 chars and check digit."""
    if not isinstance(vin, str):
        raise ValueError("VIN must be a string")
    vin = vin.strip().upper()
    if not VIN_CHARS.fullmatch(vin) or not SERIAL_RE.fullmatch(vin[11:]):
        raise ValueError("Expected 17 valid VIN characters and numeric six-digit serial")
    rem = sum(TRANSLIT[c] * w for c, w in zip(vin, WEIGHTS)) % 11
    if vin[8] != ("X" if rem == 10 else str(rem)):
        raise ValueError("VIN check digit mismatch")
    # Deliberately isolate WMI + VDS features + year + plant; check digit omitted.
    return vin[:8] + vin[9:11], int(vin[11:])


def _is_missing(value: object) -> bool:
    if value is None:
        return True
    if isinstance(value, str):
        return value.strip().lower() in {"", "nan", "nat", "none", "<na>"}
    try:
        return bool(value != value)
    except Exception:
        return False


def parse_timestamp(value: str | datetime) -> datetime:
    if isinstance(value, datetime):
        t = value.to_pydatetime() if hasattr(value, "to_pydatetime") else value
        if t.tzinfo is not None:
            raise ValueError("Expected naive source-local time; normalize offsets upstream")
        return t
    if not isinstance(value, str) or not value.strip():
        raise ValueError("AS timestamp is missing")
    s = value.strip()
    if "T" not in s and " " not in s:
        raise ValueError("Expected full AS timestamp, not a date only")
    try:
        t = datetime.fromisoformat(s)
    except ValueError:
        try:
            t = datetime.strptime(s, "%Y/%m/%d %H:%M:%S")
        except ValueError as exc:
            raise ValueError(f"Invalid timestamp {s!r}") from exc
    if t.tzinfo is not None:
        raise ValueError("Expected naive source-local time; normalize offsets upstream")
    return t


@dataclass(frozen=True)
class Anchor:
    vin: str
    serial: int
    time: datetime


@dataclass(frozen=True)
class Policy:
    max_serial_gap: int = 1000
    max_time_gap_hours: float = 168.0

    def __post_init__(self):
        import math
        if type(self.max_serial_gap) is not int or self.max_serial_gap <= 0:
            raise ValueError("max_serial_gap must be a positive integer")
        if not math.isfinite(self.max_time_gap_hours) or self.max_time_gap_hours <= 0:
            raise ValueError("max_time_gap_hours must be positive and finite")


@dataclass(frozen=True)
class Estimate:
    sequence_key: str
    serial: int
    status: str
    reason: str
    observed_as_time: str | None = None
    estimated_as_time: str | None = None
    lower_vin: str | None = None
    upper_vin: str | None = None
    lower_serial: int | None = None
    upper_serial: int | None = None
    lower_as_time: str | None = None
    upper_as_time: str | None = None
    serial_gap: int | None = None
    time_gap_hours: float | None = None
    algorithm_version: str = VERSION
    source_time_field: str = SOURCE_FIELD
    max_serial_gap: int = 1000
    max_time_gap_hours: float = 168.0

    def to_dict(self) -> dict:
        return asdict(self)


def _iso(t: datetime) -> str:
    return t.isoformat(sep=" ", timespec="seconds")


class VinASTimeEstimator:
    """Reusable, in-memory deterministic operator with O(log n) lookup."""

    def __init__(self, rows: Iterable[Mapping[str, str]], policy: Policy | None = None,
                 time_field: str = SOURCE_FIELD):
        self.policy = policy or Policy()
        self.time_field = time_field
        groups: dict[str, dict[int, Anchor]] = {}
        for number, row in enumerate(rows, 1):
            try:
                key, serial = parse_vin(row["vin"])
                t = parse_timestamp(row[time_field])
                # If redundant fields are provided, fail on inconsistent source data.
                if row.get("vin_serial6") not in (None, "") and int(row["vin_serial6"]) != serial:
                    raise ValueError("vin_serial6 does not match VIN")
                if row.get("vin_model_year_code") not in (None, "") and row["vin_model_year_code"] != key[8]:
                    raise ValueError("vin_model_year_code does not match VIN")
                anchor = Anchor(row["vin"].strip().upper(), serial, t)
                bucket = groups.setdefault(key, {})
                if serial in bucket and bucket[serial] != anchor:
                    raise ValueError("conflicting anchors for same sequence and serial")
                bucket[serial] = anchor
            except (ValueError, KeyError, TypeError) as e:
                raise ValueError(f"Invalid anchor row {number}: {e}") from e
        if not groups:
            raise ValueError("No AS anchors")
        self._anchors = {k: tuple(sorted(v.values(), key=lambda a: a.serial)) for k, v in groups.items()}
        self._serials = {k: tuple(a.serial for a in v) for k, v in self._anchors.items()}

    @classmethod
    def from_csv(cls, path, policy: Policy | None = None, time_field: str = SOURCE_FIELD):
        with open(path, encoding="utf-8-sig", newline="") as f:
            return cls(csv.DictReader(f), policy=policy, time_field=time_field)

    def estimate(self, vin: str) -> Estimate:
        key, serial = parse_vin(vin)
        return self._estimate(key, serial)

    def estimate_serial(self, serial: int, *, prefix: str, year_code: str, plant: str) -> Estimate:
        """Lookup a six-digit serial without fabricating a complete VIN."""
        if type(serial) is not int or not 0 <= serial <= 999999:
            raise ValueError("serial must be an integer in [0, 999999]")
        key = prefix.upper() + year_code.upper() + plant.upper()
        if len(prefix) != 8 or len(year_code) != 1 or len(plant) != 1 or not re.fullmatch(r"[A-HJ-NPR-Z0-9]{10}", key):
            raise ValueError("Expected prefix(8), year_code(1), plant(1)")
        return self._estimate(key, serial)

    def _result(self, key: str, serial: int, status: str, reason: str, **kwargs) -> Estimate:
        return Estimate(key, serial, status, reason, source_time_field=self.time_field,
                        max_serial_gap=self.policy.max_serial_gap,
                        max_time_gap_hours=self.policy.max_time_gap_hours, **kwargs)

    def _estimate(self, key: str, serial: int, *, exclude_exact: bool = False) -> Estimate:
        if key not in self._anchors:
            return self._result(key, serial, "UNAVAILABLE", "UNKNOWN_SEQUENCE")
        anchors, serials = self._anchors[key], self._serials[key]
        i = bisect_left(serials, serial)
        exact = i < len(serials) and serials[i] == serial
        if exact and not exclude_exact:
            a = anchors[i]
            return self._result(key, serial, "OBSERVED", "EXACT_ANCHOR",
                            observed_as_time=_iso(a.time), lower_vin=a.vin, upper_vin=a.vin,
                            lower_serial=serial, upper_serial=serial,
                            lower_as_time=_iso(a.time), upper_as_time=_iso(a.time),
                            serial_gap=0, time_gap_hours=0.0)
        j = i + 1 if exact and exclude_exact else i
        lo = anchors[i-1] if i > 0 else None
        hi = anchors[j] if j < len(anchors) else None
        context = dict(lower_vin=lo.vin if lo else None, upper_vin=hi.vin if hi else None,
                       lower_serial=lo.serial if lo else None, upper_serial=hi.serial if hi else None,
                       lower_as_time=_iso(lo.time) if lo else None, upper_as_time=_iso(hi.time) if hi else None)
        if lo is None or hi is None:
            return self._result(key, serial, "UNAVAILABLE", "OUTSIDE_ANCHOR_RANGE", **context)
        span = hi.serial - lo.serial
        dt = hi.time - lo.time
        hours = dt.total_seconds() / 3600
        context.update(serial_gap=span, time_gap_hours=hours)
        if dt < timedelta(0):
            return self._result(key, serial, "UNAVAILABLE", "REVERSED_ANCHOR_TIME", **context)
        if span > self.policy.max_serial_gap:
            return self._result(key, serial, "UNAVAILABLE", "SERIAL_GAP_TOO_WIDE", **context)
        if hours > self.policy.max_time_gap_hours:
            return self._result(key, serial, "UNAVAILABLE", "TIME_GAP_TOO_WIDE", **context)
        t = lo.time + dt * ((serial - lo.serial) / span)
        return self._result(key, serial, "ESTIMATED", "BRACKETED_LINEAR_INTERPOLATION",
                        estimated_as_time=_iso(t), **context)

    def validate_leave_one_out(self) -> list[dict]:
        """Hold out each actual anchor; exclude itself, including at boundaries."""
        results = []
        for key, anchors in sorted(self._anchors.items()):
            for a in anchors:
                result = self._estimate(key, a.serial, exclude_exact=True)
                pred = result.estimated_as_time
                error = abs((datetime.fromisoformat(pred) - a.time).total_seconds()) / 3600 if pred else None
                results.append(dict(vin=a.vin, actual_as_time=_iso(a.time),
                                    abs_error_hours=error, **result.to_dict()))
        return results


def _looks_like_time_field(name: str) -> bool:
    return name in {"time", "date"} or name.endswith("_time") or name.endswith("_date")


def _finite_round(value, digits: int = 6):
    if value is None:
        return None
    v = float(value)
    return round(v, digits) if math.isfinite(v) else None


def _quantile(values: list[float], q: float):
    """Linear-interpolated quantile; values must be sorted."""
    if not values:
        return None
    pos = (len(values) - 1) * q
    lo = math.floor(pos)
    hi = math.ceil(pos)
    if lo == hi:
        return values[lo]
    return values[lo] + (values[hi] - values[lo]) * (pos - lo)


def _correlation_stats(xs: list, ys: list) -> dict:
    """Pearson / Spearman / Kendall tau-b within one VIN sequence."""
    out = {
        "n": len(xs),
        "pearson": None,
        "spearman": None,
        "kendall_tau": None,
        "reason": None,
    }
    if len(xs) < 3:
        out["reason"] = "INSUFFICIENT_SAMPLE"
        return out
    if len(set(xs)) < 2 or len(set(ys)) < 2:
        out["reason"] = "CONSTANT_VALUES"
        return out
    from scipy.stats import kendalltau, pearsonr, spearmanr

    out["pearson"] = _finite_round(pearsonr(xs, ys).statistic)
    out["spearman"] = _finite_round(spearmanr(xs, ys).statistic)
    out["kendall_tau"] = _finite_round(kendalltau(xs, ys).statistic)
    return out


class VinASTimeAnalyzer(VinASTimeEstimator):
    """VIN AS Time Analyzer V1.1.0.

    Analysis is sequence-local. Sequence key = VIN characters 1-8 + year code
    (10) + plant (11), i.e. WMI + VDS features + model year + plant.
    The V1.0 anchor-based estimator API remains available and interoperable.
    """

    def __init__(self, rows, policy=None, time_field=SOURCE_FIELD, time_fields=None):
        self.policy = policy or Policy()
        self.time_field = time_field
        self._total_rows = 0
        self._invalid_vin_rows = 0
        self._invalid_vin_examples: list[dict] = []
        self._vins: list[str] = []
        self._sequence_keys: list[str] = []
        self._serial_numbers: list[int] = []
        self._time_values: dict[str, list[datetime | None]] = {}
        self._time_invalid: dict[str, int] = defaultdict(int)
        self._invalid_time_examples: dict[str, list[dict]] = defaultdict(list)

        it = iter(rows)
        try:
            first = next(it)
        except StopIteration as exc:
            raise ValueError("No rows to analyze") from exc

        if time_fields is None:
            keys = list(first.keys()) if hasattr(first, "keys") else []
            detected = [str(k) for k in keys if _looks_like_time_field(str(k))]
            time_fields = [time_field] + [k for k in detected if k != time_field]
        elif isinstance(time_fields, str):
            time_fields = [time_fields]
        fields = list(dict.fromkeys([time_field, *time_fields]))
        self.time_fields = tuple(fields)
        for f in self.time_fields:
            self._time_values[f] = []

        for row_index, row in enumerate(chain([first], it), 1):
            self._total_rows += 1
            raw_vin = row.get("vin") if hasattr(row, "get") else None
            try:
                key, serial = parse_vin(raw_vin)
                if not _is_missing(row.get("vin_serial6")):
                    if int(row["vin_serial6"]) != serial:
                        raise ValueError("vin_serial6 does not match VIN")
                if not _is_missing(row.get("vin_model_year_code")):
                    if str(row["vin_model_year_code"]) != key[8]:
                        raise ValueError("vin_model_year_code does not match VIN")
            except (ValueError, KeyError, TypeError) as exc:
                self._invalid_vin_rows += 1
                if len(self._invalid_vin_examples) < 20:
                    self._invalid_vin_examples.append(
                        {"row": row_index, "vin": repr(raw_vin), "error": str(exc)}
                    )
                continue

            self._vins.append(str(raw_vin).strip().upper())
            self._sequence_keys.append(key)
            self._serial_numbers.append(serial)
            for field in self.time_fields:
                value = row.get(field)
                if _is_missing(value):
                    self._time_values[field].append(None)
                    continue
                try:
                    parsed = parse_timestamp(value)
                except (ValueError, TypeError) as exc:
                    self._time_values[field].append(None)
                    self._time_invalid[field] += 1
                    if len(self._invalid_time_examples[field]) < 20:
                        self._invalid_time_examples[field].append(
                            {"row": row_index, "vin": self._vins[-1], "error": str(exc)}
                        )
                else:
                    self._time_values[field].append(parsed)

        self._build_anchors()

    def _build_anchors(self) -> None:
        """Build the optional interpolation anchor index from valid AS values."""
        groups: dict[str, dict[int, Anchor]] = {}
        as_values = self._time_values[self.time_field]
        for i, t in enumerate(as_values):
            if t is None:
                continue
            key = self._sequence_keys[i]
            serial = self._serial_numbers[i]
            anchor = Anchor(self._vins[i], serial, t)
            bucket = groups.setdefault(key, {})
            if serial in bucket and bucket[serial] != anchor:
                raise ValueError("conflicting anchors for same sequence and serial")
            bucket[serial] = anchor
        self._anchors = {
            k: tuple(sorted(v.values(), key=lambda a: a.serial)) for k, v in groups.items()
        }
        # Base estimator methods read serial lists from self._serials.
        self._serials = {k: tuple(a.serial for a in v) for k, v in self._anchors.items()}

    @classmethod
    def from_csv(cls, path, policy=None, time_field=SOURCE_FIELD, time_fields=None):
        with open(path, encoding="utf-8-sig", newline="") as f:
            return cls(csv.DictReader(f), policy=policy, time_field=time_field,
                       time_fields=time_fields)

    @classmethod
    def from_parquet(cls, path, policy=None, time_field=SOURCE_FIELD, time_fields=None):
        """Read only the VIN and time-field columns from a local parquet file."""
        import pandas as pd

        df = pd.read_parquet(path)
        if time_fields is None:
            time_fields = [c for c in df.columns if c != "vin" and _looks_like_time_field(c)]
        fields = list(dict.fromkeys([time_field, *time_fields]))
        missing = [c for c in fields if c not in df.columns]
        if missing:
            raise ValueError(f"Missing time fields in parquet: {missing}")
        selected = df[["vin", *fields]].copy()

        def rows():
            for tup in selected.itertuples(index=False, name=None):
                yield dict(zip(["vin", *fields], tup))

        return cls(rows(), policy=policy, time_field=time_field, time_fields=fields)

    def _require_time_field(self, time_field: str | None) -> str:
        field = time_field or self.time_field
        if field not in self._time_values:
            raise ValueError(f"unknown time field: {field}")
        return field

    def profile(self) -> dict:
        """Completeness, coverage, VIN validity and uniqueness."""
        n = len(self._vins)
        counts = Counter(self._vins)
        time_fields = {}
        for field in self.time_fields:
            values = self._time_values[field]
            valid_values = [t for t in values if t is not None]
            valid = len(valid_values)
            invalid = self._time_invalid.get(field, 0)
            missing = n - valid - invalid
            time_fields[field] = {
                "valid": valid,
                "missing": missing,
                "invalid": invalid,
                "coverage_rate": round(valid / n, 6) if n else None,
                "min": _iso(min(valid_values)) if valid_values else None,
                "max": _iso(max(valid_values)) if valid_values else None,
                "complete": missing == 0 and invalid == 0,
                "invalid_examples": self._invalid_time_examples.get(field, []),
            }
        return {
            "version": VERSION,
            "time_anchor_field": self.time_field,
            "total_rows": self._total_rows,
            "valid_vin_rows": n,
            "invalid_vin_rows": self._invalid_vin_rows,
            "valid_vin_rate": round(n / self._total_rows, 6) if self._total_rows else None,
            "unique_vins": len(counts),
            "duplicate_vin_rows": n - len(counts),
            "duplicate_vin_examples": [
                {"vin": vin, "count": c} for vin, c in counts.items() if c > 1
            ][:20],
            "sequence_count": len(set(self._sequence_keys)),
            "time_fields": time_fields,
            "invalid_vin_examples": self._invalid_vin_examples,
        }

    def analyze_sequence(self, time_field: str | None = None, *, anomaly_limit: int = 20) -> dict:
        """Sequence-local serial/time correlation and adjacent-order consistency."""
        field = self._require_time_field(time_field)
        groups: dict[str, list[int]] = defaultdict(list)
        for i, key in enumerate(self._sequence_keys):
            groups[key].append(i)

        sequences = []
        all_magnitudes: list[float] = []
        for key in sorted(groups):
            idxs = groups[key]
            timed = [
                (self._serial_numbers[i], self._vins[i], self._time_values[field][i])
                for i in idxs if self._time_values[field][i] is not None
            ]
            timed.sort(key=lambda x: (x[0], x[1]))
            xs = [x[0] for x in timed]
            ys = [((x[2] - _EPOCH).total_seconds()) for x in timed]
            corr = _correlation_stats(xs, ys)

            reversed_pairs = []
            for left, right in zip(timed, timed[1:]):
                delta = (left[2] - right[2]).total_seconds() / 3600.0
                if delta > 0:
                    reversed_pairs.append((delta, left, right))
            reversed_pairs.sort(key=lambda x: -x[0])
            magnitudes = sorted(delta for delta, _, _ in reversed_pairs)
            all_magnitudes.extend(magnitudes)
            adjacent_pairs = max(len(timed) - 1, 0)
            serial_gap_1 = [
                (left, right) for left, right in zip(timed, timed[1:])
                if right[0] - left[0] == 1
            ]
            serial_gap_1_reverse = sum(1 for left, right in serial_gap_1 if left[2] > right[2])

            limit = len(reversed_pairs) if anomaly_limit is None else max(0, anomaly_limit)
            anomalies = []
            for delta, left, right in reversed_pairs[:limit]:
                anomalies.append({
                    "lower_serial_vin": left[1],
                    "upper_serial_vin": right[1],
                    "lower_serial": left[0],
                    "upper_serial": right[0],
                    "serial_gap": right[0] - left[0],
                    "lower_time": _iso(left[2]),
                    "upper_time": _iso(right[2]),
                    "reverse_hours": round(delta, 3),
                })

            sequences.append({
                "sequence_key": key,
                "manufacturer": key[:3],
                "vehicle_feature_code": key[3:8],
                "year_code": key[8],
                "plant_code": key[9],
                "n_rows": len(idxs),
                "n_time": len(timed),
                "n_missing_time": len(idxs) - len(timed),
                "correlation_n": corr["n"],
                "pearson": corr["pearson"],
                "spearman": corr["spearman"],
                "kendall_tau": corr["kendall_tau"],
                "correlation_reason": corr["reason"],
                "adjacent_pairs": adjacent_pairs,
                "reverse_pairs": len(reversed_pairs),
                "reverse_rate": round(len(reversed_pairs) / adjacent_pairs, 6)
                if adjacent_pairs else None,
                "max_reverse_hours": round(reversed_pairs[0][0], 3)
                if reversed_pairs else 0.0,
                "time_inversion_magnitude": {
                    "n": len(magnitudes),
                    "mean_hours": _finite_round(statistics.fmean(magnitudes), 3)
                    if magnitudes else None,
                    "median_hours": _finite_round(statistics.median(magnitudes), 3)
                    if magnitudes else None,
                    "p90_hours": _finite_round(_quantile(magnitudes, 0.9), 3)
                    if magnitudes else None,
                    "max_hours": _finite_round(magnitudes[-1], 3) if magnitudes else None,
                },
                "serial_gap_1_pairs": len(serial_gap_1),
                "serial_gap_1_reverse_pairs": serial_gap_1_reverse,
                "serial_gap_1_reverse_rate": round(serial_gap_1_reverse / len(serial_gap_1), 6)
                if serial_gap_1 else None,
                "anomalies": anomalies,
                "anomalies_total": len(reversed_pairs),
                "anomalies_complete": limit >= len(reversed_pairs),
            })

        summary = {
            "sequence_count": len(sequences),
            "sequences_with_correlation": sum(
                1 for s in sequences if s["correlation_reason"] is None
            ),
            "rows_with_time": sum(s["n_time"] for s in sequences),
            "adjacent_pairs": sum(s["adjacent_pairs"] for s in sequences),
            "reverse_pairs": sum(s["reverse_pairs"] for s in sequences),
        }
        if summary["adjacent_pairs"]:
            summary["reverse_rate"] = round(
                summary["reverse_pairs"] / summary["adjacent_pairs"], 6
            )
        for metric in ("pearson", "spearman", "kendall_tau"):
            vals = sorted(s[metric] for s in sequences if s[metric] is not None)
            summary[metric] = {
                "sequence_count": len(vals),
                "min": vals[0] if vals else None,
                "median": _finite_round(statistics.median(vals)) if vals else None,
                "max": vals[-1] if vals else None,
            }
        all_magnitudes.sort()
        summary["time_inversion_magnitude"] = {
            "n": len(all_magnitudes),
            "mean_hours": _finite_round(statistics.fmean(all_magnitudes), 3)
            if all_magnitudes else None,
            "median_hours": _finite_round(statistics.median(all_magnitudes), 3)
            if all_magnitudes else None,
            "p90_hours": _finite_round(_quantile(all_magnitudes, 0.9), 3)
            if all_magnitudes else None,
            "max_hours": _finite_round(all_magnitudes[-1], 3) if all_magnitudes else None,
        }
        return {
            "time_field": field,
            "sequence_count": len(sequences),
            "sequences": sequences,
            "summary": summary,
            "note": "相关性只在同一 VIN 序列内独立计算；高相关不确认 AS 业务语义或因果关系。",
        }

    def compare_time_fields(self, fields=None, *, base_field=None, examples: int = 5) -> dict:
        """Interval distribution of `field - base_field` over paired valid rows."""
        base = self._require_time_field(base_field)
        if fields is None:
            fields = [f for f in self.time_fields if f != base]
        elif isinstance(fields, str):
            fields = [fields]
        comparisons = []
        for field in fields:
            self._require_time_field(field)
            vals = []
            for i in range(len(self._vins)):
                a = self._time_values[base][i]
                b = self._time_values[field][i]
                if a is None or b is None:
                    continue
                vals.append(((b - a).total_seconds() / 3600.0, self._vins[i]))
            diffs = sorted(v for v, _ in vals)
            negative = [(v, vin) for v, vin in vals if v < 0]
            negative.sort()
            item = {
                "base_field": base,
                "field": field,
                "n": len(vals),
                "missing_either": len(self._vins) - len(vals),
                "negative": len(negative),
                "zero": sum(1 for v in diffs if v == 0),
                "mean_hours": _finite_round(statistics.fmean(diffs)) if diffs else None,
                "median_hours": _finite_round(statistics.median(diffs)) if diffs else None,
                "p90_hours": _finite_round(_quantile(diffs, 0.9)),
                "min_hours": _finite_round(diffs[0]) if diffs else None,
                "max_hours": _finite_round(diffs[-1]) if diffs else None,
                "negative_rate": round(len(negative) / len(vals), 6) if vals else None,
                "negative_examples": [
                    {"vin": vin, "hours": round(v, 3)} for v, vin in negative[:examples]
                ],
            }
            comparisons.append(item)
        return {
            "base_field": base,
            "row_count": len(self._vins),
            "comparisons": comparisons,
            "note": "差值方向为 field - base_field；时间间隔按小时计。",
        }

    def production_timeline(self, time_field: str | None = None, *, sequence_key: str | None = None,
                            include_daily: bool = True) -> dict:
        """Sequence-local monthly and daily serial range / time distribution."""
        field = self._require_time_field(time_field)
        monthly: dict[tuple[str, str], dict] = {}
        daily: dict[tuple[str, str], dict] = {}

        def add(bucket, key, serial, t):
            rec = bucket.get(key)
            if rec is None:
                bucket[key] = {"count": 1, "min_serial": serial, "max_serial": serial,
                               "min_time": t, "max_time": t}
            else:
                rec["count"] += 1
                rec["min_serial"] = min(rec["min_serial"], serial)
                rec["max_serial"] = max(rec["max_serial"], serial)
                rec["min_time"] = min(rec["min_time"], t)
                rec["max_time"] = max(rec["max_time"], t)

        for i, t in enumerate(self._time_values[field]):
            if t is None:
                continue
            key = self._sequence_keys[i]
            if sequence_key is not None and key != sequence_key:
                continue
            add(monthly, (t.strftime("%Y-%m"), key), self._serial_numbers[i], t)
            if include_daily:
                add(daily, (t.strftime("%Y-%m-%d"), key), self._serial_numbers[i], t)

        def rows(bucket):
            out = []
            for (period, key), rec in sorted(bucket.items()):
                out.append({
                    "period": period,
                    "sequence_key": key,
                    "count": rec["count"],
                    "min_serial": rec["min_serial"],
                    "max_serial": rec["max_serial"],
                    "min_time": _iso(rec["min_time"]),
                    "max_time": _iso(rec["max_time"]),
                })
            return out

        result = {"time_field": field, "monthly": rows(monthly),
                  "month_count": len(monthly), "daily": []}
        if include_daily:
            result["daily"] = rows(daily)
            result["day_count"] = len(daily)
        return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--anchors", required=True)
    parser.add_argument("--time-field", default=SOURCE_FIELD)
    parser.add_argument("--max-serial-gap", type=int, default=1000)
    parser.add_argument("--max-time-gap-hours", type=float, default=168)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--vin")
    mode.add_argument("--serial", type=int)
    mode.add_argument("--input", help="Batch CSV with a vin column")
    mode.add_argument("--validate", action="store_true")
    parser.add_argument("--prefix")
    parser.add_argument("--year-code")
    parser.add_argument("--plant")
    args = parser.parse_args(argv)
    try:
        op = VinASTimeEstimator.from_csv(args.anchors, Policy(args.max_serial_gap, args.max_time_gap_hours), args.time_field)
        if args.vin:
            print(json.dumps(op.estimate(args.vin).to_dict(), ensure_ascii=False, indent=2))
        elif args.serial is not None:
            if not all((args.prefix, args.year_code, args.plant)):
                parser.error("--serial requires --prefix, --year-code, --plant")
            print(json.dumps(op.estimate_serial(args.serial, prefix=args.prefix, year_code=args.year_code,
                                               plant=args.plant).to_dict(), ensure_ascii=False, indent=2))
        elif args.validate:
            print(json.dumps(op.validate_leave_one_out(), ensure_ascii=False, indent=2))
        else:
            with open(args.input, encoding="utf-8-sig", newline="") as f:
                rows = list(csv.DictReader(f))
            fields = ["vin"] + list(Estimate.__dataclass_fields__)
            # Validate all request VINs before emitting partial CSV.
            outputs = [{"vin": row["vin"], **op.estimate(row["vin"]).to_dict()} for row in rows]
            writer = csv.DictWriter(sys.stdout, fieldnames=fields)
            writer.writeheader()
            writer.writerows(outputs)
    except (ValueError, KeyError, OSError) as e:
        parser.exit(2, f"error: {e}\n")


if __name__ == "__main__":
    main()
