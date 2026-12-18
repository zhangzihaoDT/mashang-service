import unittest

from operators.vin_as_time import (
    Policy,
    TRANSLIT,
    VERSION,
    WEIGHTS,
    VinASTimeAnalyzer,
    VinASTimeEstimator,
    parse_vin,
)


def vin(serial, year="T", plant="Z", prefix="LSJEH43C"):
    v = prefix + "0" + year + plant + f"{serial:06d}"
    rem = sum(TRANSLIT[c] * w for c, w in zip(v, WEIGHTS)) % 11
    return v[:8] + ("X" if rem == 10 else str(rem)) + v[9:]


def anchor(serial, t, **kwargs):
    return {"vin": vin(serial, **kwargs), "real_as_offline_time": t}


class TestEstimator(unittest.TestCase):
    def setUp(self):
        self.a = anchor(100, "2026-01-01 00:00:00")
        self.b = anchor(200, "2026-01-03 00:00:00")
        self.op = VinASTimeEstimator([self.b, self.a])

    def test_exact(self):
        r = self.op.estimate(self.a["vin"])
        self.assertEqual(r.status, "OBSERVED")
        self.assertEqual(r.observed_as_time, "2026-01-01 00:00:00")
        self.assertIsNone(r.estimated_as_time)

    def test_interpolation(self):
        r = self.op.estimate(vin(150))
        self.assertEqual(r.status, "ESTIMATED")
        self.assertEqual(r.estimated_as_time, "2026-01-02 00:00:00")
        self.assertIsNone(r.observed_as_time)
        self.assertEqual((r.lower_serial, r.upper_serial, r.serial_gap), (100, 200, 100))

    def test_serial_api(self):
        self.assertEqual(
            self.op.estimate_serial(150, prefix="LSJEH43C", year_code="T", plant="Z"),
            self.op.estimate(vin(150)),
        )

    def test_no_extrapolation(self):
        for x in (99, 201):
            self.assertEqual(self.op.estimate(vin(x)).reason, "OUTSIDE_ANCHOR_RANGE")

    def test_no_cross_sequence(self):
        for args in (dict(year="S"), dict(plant="A"), dict(prefix="LSJEH436")):
            self.assertEqual(self.op.estimate(vin(150, **args)).reason, "UNKNOWN_SEQUENCE")

    def test_reversed(self):
        op = VinASTimeEstimator([
            anchor(100, "2026-01-03 00:00:00"),
            anchor(200, "2026-01-01 00:00:00"),
        ])
        self.assertEqual(op.estimate(vin(150)).reason, "REVERSED_ANCHOR_TIME")
        self.assertEqual(op.estimate(vin(100)).status, "OBSERVED")

    def test_wide_serial(self):
        op = VinASTimeEstimator([self.a, self.b], Policy(99, 168))
        self.assertEqual(op.estimate(vin(150)).reason, "SERIAL_GAP_TOO_WIDE")

    def test_wide_time(self):
        op = VinASTimeEstimator([self.a, self.b], Policy(1000, 47))
        self.assertEqual(op.estimate(vin(150)).reason, "TIME_GAP_TOO_WIDE")

    def test_checksum(self):
        v = vin(100)
        with self.assertRaises(ValueError):
            parse_vin(v[:8] + ("1" if v[8] == "0" else "0") + v[9:])

    def test_conflict(self):
        with self.assertRaises(ValueError):
            VinASTimeEstimator([self.a, anchor(100, "2026-01-02 00:00:00")])

    def test_duplicate_identical(self):
        self.assertEqual(
            VinASTimeEstimator([self.a, self.a, self.b]).estimate(vin(150)).status,
            "ESTIMATED",
        )

    def test_missing_or_invalid_time(self):
        for t in ("", "2026-01-01", "2026-01-01T00:00:00+08:00"):
            with self.assertRaises(ValueError):
                VinASTimeEstimator([anchor(100, t)])

    def test_inconsistent_redundant_columns(self):
        with self.assertRaises(ValueError):
            VinASTimeEstimator([dict(self.a, vin_serial6="101")])
        with self.assertRaises(ValueError):
            VinASTimeEstimator([dict(self.a, vin_model_year_code="S")])

    def test_leave_one_out(self):
        op = VinASTimeEstimator([self.a, self.b, anchor(150, "2026-01-02 00:00:00")])
        r = op.validate_leave_one_out()
        self.assertEqual([x["status"] for x in r], ["UNAVAILABLE", "ESTIMATED", "UNAVAILABLE"])
        self.assertEqual(r[1]["abs_error_hours"], 0)


class TestAnalyzer(unittest.TestCase):
    def test_version(self):
        self.assertEqual(VERSION, "1.1.0")

    def test_profile_reports_quality_and_coverage(self):
        a = anchor(100, "2026-01-01 00:00:00")
        bad = dict(anchor(300, "2026-01-01 00:00:00"))
        bad["vin"] = bad["vin"][:-1] + "?"
        row_missing = anchor(250, None)
        op = VinASTimeAnalyzer([
            a,
            anchor(150, "2026-01-02 00:00:00"),
            anchor(200, "2026-01-03 00:00:00"),
            row_missing,
            a,
            bad,
        ])
        p = op.profile()
        self.assertEqual(p["total_rows"], 6)
        self.assertEqual(p["valid_vin_rows"], 5)
        self.assertEqual(p["invalid_vin_rows"], 1)
        self.assertEqual(p["valid_vin_rate"], round(5 / 6, 6))
        self.assertEqual(p["unique_vins"], 4)
        self.assertEqual(p["duplicate_vin_rows"], 1)
        self.assertEqual(p["sequence_count"], 1)
        self.assertEqual(len(p["invalid_vin_examples"]), 1)
        as_stats = p["time_fields"]["real_as_offline_time"]
        self.assertEqual((as_stats["valid"], as_stats["missing"]), (4, 1))
        self.assertEqual(as_stats["coverage_rate"], 0.8)
        self.assertFalse(as_stats["complete"])

    def test_analyze_sequence_is_sequence_local_and_detects_reversals(self):
        a_key = "LSJEH43CTZ"
        b_key = "LSJWR409TZ"
        rows = [
            anchor(100, "2026-01-01 00:00:00"),
            anchor(101, "2026-01-02 00:00:00"),
            anchor(102, "2026-01-03 00:00:00"),
            anchor(103, "2026-01-04 00:00:00"),
            anchor(100, "2026-01-04 00:00:00", prefix="LSJWR409"),
            anchor(101, "2026-01-03 00:00:00", prefix="LSJWR409"),
            anchor(102, "2026-01-02 00:00:00", prefix="LSJWR409"),
            anchor(103, "2026-01-01 00:00:00", prefix="LSJWR409"),
        ]
        res = VinASTimeAnalyzer(rows).analyze_sequence(anomaly_limit=1)
        self.assertEqual(res["sequence_count"], 2)
        by_key = {s["sequence_key"]: s for s in res["sequences"]}
        self.assertEqual(set(by_key), {a_key, b_key})
        self.assertEqual(by_key[a_key]["correlation_n"], 4)
        self.assertEqual(by_key[b_key]["correlation_n"], 4)
        self.assertAlmostEqual(by_key[a_key]["spearman"], 1.0)
        self.assertAlmostEqual(by_key[b_key]["spearman"], -1.0)
        self.assertEqual(by_key[b_key]["reverse_pairs"], 3)
        self.assertEqual(by_key[b_key]["reverse_rate"], 1.0)
        self.assertEqual(by_key[b_key]["max_reverse_hours"], 24.0)
        magnitude = by_key[b_key]["time_inversion_magnitude"]
        self.assertEqual(magnitude["n"], 3)
        self.assertEqual(magnitude["mean_hours"], 24.0)
        self.assertEqual(magnitude["median_hours"], 24.0)
        self.assertEqual(magnitude["p90_hours"], 24.0)
        self.assertEqual(magnitude["max_hours"], 24.0)
        self.assertEqual(by_key[a_key]["time_inversion_magnitude"]["n"], 0)
        self.assertEqual(len(by_key[b_key]["anomalies"]), 1)
        self.assertEqual(by_key[b_key]["anomalies_total"], 3)
        self.assertFalse(by_key[b_key]["anomalies_complete"])
        self.assertEqual(by_key[b_key]["anomalies"][0]["lower_serial"], 100)
        self.assertEqual(by_key[b_key]["anomalies"][0]["reverse_hours"], 24.0)
        self.assertEqual(res["summary"]["reverse_rate"], 0.5)
        summary_mag = res["summary"]["time_inversion_magnitude"]
        self.assertEqual((summary_mag["n"], summary_mag["mean_hours"]), (3, 24.0))

    def test_compare_time_fields_distribution(self):
        rows = [
            dict(anchor(100, "2026-01-01 00:00:00"),
                 real_qc_offline_time="2026-01-01 02:00:00"),
            dict(anchor(101, "2026-01-01 00:00:00"),
                 real_qc_offline_time="2026-01-01 08:00:00"),
            dict(anchor(102, "2026-01-01 00:00:00"), real_qc_offline_time=None),
            dict(anchor(103, "2026-01-01 00:00:00"),
                 real_qc_offline_time="2025-12-31 23:00:00"),
        ]
        res = VinASTimeAnalyzer(rows).compare_time_fields()
        self.assertEqual(res["base_field"], "real_as_offline_time")
        self.assertEqual(len(res["comparisons"]), 1)
        c = res["comparisons"][0]
        self.assertEqual(c["field"], "real_qc_offline_time")
        self.assertEqual((c["n"], c["missing_either"], c["negative"]), (3, 1, 1))
        self.assertAlmostEqual(c["mean_hours"], 3.0)
        self.assertAlmostEqual(c["median_hours"], 2.0)
        self.assertAlmostEqual(c["p90_hours"], 6.8)
        self.assertEqual(c["negative_examples"][0]["hours"], -1.0)

    def test_production_timeline_monthly_and_daily(self):
        rows = [
            anchor(100, "2026-01-01 10:00:00"),
            anchor(101, "2026-01-01 12:00:00"),
            anchor(102, "2026-02-01 10:00:00"),
            anchor(200, "2026-01-01 09:00:00", prefix="LSJWR409"),
        ]
        op = VinASTimeAnalyzer(rows)
        tl = op.production_timeline()
        self.assertEqual(tl["month_count"], 3)
        self.assertEqual(tl["day_count"], 3)
        by_period = {(r["period"], r["sequence_key"]): r for r in tl["monthly"]}
        self.assertEqual(by_period[("2026-01", "LSJEH43CTZ")]["count"], 2)
        self.assertEqual(by_period[("2026-01", "LSJEH43CTZ")]["min_serial"], 100)
        self.assertEqual(by_period[("2026-01", "LSJEH43CTZ")]["max_serial"], 101)
        self.assertEqual(by_period[("2026-02", "LSJEH43CTZ")]["count"], 1)
        self.assertEqual(by_period[("2026-01", "LSJWR409TZ")]["count"], 1)
        by_day = {(r["period"], r["sequence_key"]): r for r in tl["daily"]}
        self.assertEqual(by_day[("2026-01-01", "LSJEH43CTZ")]["count"], 2)
        self.assertEqual(by_day[("2026-01-01", "LSJWR409TZ")]["count"], 1)

        filtered = op.production_timeline(sequence_key="LSJEH43CTZ", include_daily=False)
        self.assertEqual(len(filtered["monthly"]), 2)
        self.assertNotIn("day_count", filtered)

    def test_from_parquet_roundtrip(self):
        import tempfile
        from pathlib import Path

        import pandas as pd

        df = pd.DataFrame([
            anchor(100, "2026-01-01 00:00:00"),
            anchor(101, "2026-01-02 00:00:00"),
        ])
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "anchors.parquet"
            df.to_parquet(path, index=False)
            op = VinASTimeAnalyzer.from_parquet(path)
            p = op.profile()
            self.assertEqual(p["valid_vin_rows"], 2)
            self.assertEqual(p["time_fields"]["real_as_offline_time"]["valid"], 2)


if __name__ == "__main__":
    unittest.main()
