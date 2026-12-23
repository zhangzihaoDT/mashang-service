import json
import unittest
from pathlib import Path

import pandas as pd

from operators import launch_review as review

ROOT = Path(__file__).resolve().parents[1]


class LaunchReviewTest(unittest.TestCase):
    def test_tp(self):
        definition = json.loads((ROOT / "knowledge/rules/business_definition.json").read_text())
        data = pd.DataFrame([
            ("2026-10-01", "奕境", "X9", 3, 20),
            ("2026-11-01", "小鹏", "GX", 1, 10),
            ("2026-11-01", "小鹏", "GX", 3, 30),
            ("2026-11-01", "大众", "id.era 9X", 1, None),
            ("2026-11-01", "领克", "900L", 0, 30),
            ("2026-12-01", "奕境", "X9", 1, 10),
        ], columns=["date_month", "brand", "model", "sales", "weighted_tp"])
        result = review.core_competitor_tp(data, definition, "LS9M1", as_of="2026-11-30")
        self.assertEqual(result["month"], "2026-11")
        self.assertEqual(result["rows"][0]["tp_yuan"], 25)
        self.assertEqual([r["status"] for r in result["rows"]],
                         ["ok", "unmatched", "incomplete_tp", "no_sales"])
        with self.assertRaises(ValueError):
            review.core_competitor_tp(data, {"core_competitor_mapping": {}}, "LS9", as_of="2026-11")

    def test_ls9_competitor_sources(self):
        definition = json.loads((ROOT / "knowledge/rules/business_definition.json").read_text())
        data = pd.DataFrame([
            ("领克", "领克900", "900", "插电式混合动力", 1, 10),
            ("腾势", "腾势N8L", "DM", "插电式混合动力", 3, 20),
            ("腾势", "腾势N8L", "EV", "纯电动", 4, 80),
            ("极氪", "极氪9X", "9X", "插电式混合动力", 2, 30),
            ("AITO", "问界M9", "REEV", "增程", 3, 40),
            ("AITO", "问界M9", "EV", "纯电动", 1, 60),
        ], columns=["brand", "model", "sub_model", "fuel_type", "sales", "weighted_tp"])
        data["date_month"] = "2025-11-01"
        tp = review.core_competitor_tp(data, definition, "LS9", as_of="2025-11-17")["rows"]
        self.assertEqual([r["name"] for r in tp], ["领克900", "腾势N8L DM", "ZEEKR 9X", "问界M9"])
        self.assertEqual([r["tp_yuan"] for r in tp], [10, 20, 30, 45])
        mix = review.core_competitor_mix(data, definition, "LS9", as_of="2025-11-17")["rows"]
        self.assertEqual([r["sales"] for r in mix], [1, 3, 2, 4])
        self.assertEqual(mix[3]["versions"][0]["share"], .75)
        missing = review.core_competitor_tp(data.drop(columns="fuel_type"), definition,
                                            "LS9", as_of="2025-11-17")["rows"]
        self.assertEqual(missing[1]["status"], "missing_fuel_type")

    def test_leads(self):
        orders = pd.DataFrame(dict(order_number=list("aabcd"), lock_time="2026-05-02",
                                   first_assign_time=["2026-05-01 12:00"] * 2 +
                                   [None, "2026-05-03", "2026-05-02"]))
        out = review.lead_to_lock(orders)
        self.assertEqual(out["days_by_order"], {"a": 0.5, "d": 0})
        self.assertEqual((out["missing"], out["negative"]), (1, 1))

    def test_delivery(self):
        orders = pd.DataFrame(dict(order_number=["a"], lock_time=["2026-05-02 12:00"],
                                   delivery_date=["2026-05-02"], actual=["2026-05-02 18:00"]))
        self.assertEqual(review.lock_to_delivery(orders)["mean_days"], 0)
        self.assertEqual(review.lock_to_delivery(orders, timestamp_field="actual")["median_days"], .25)
        orders["delivery_date"] = None
        self.assertIsNone(review.lock_to_delivery(orders)["mean_days"])

    def test_network(self):
        orders = pd.DataFrame(dict(store_name=list("abccde"), store_create_date="2025-01-01",
                                   store_city=["上海市", "上海", "北京", "南京", "广州", "杭州"],
                                   order_create_date=["2026-05-02"] * 4 + ["2026-05-01", "2026-06-01"]))
        out = review.active_city_coverage(orders, "2026-05-31")
        self.assertEqual(out["coverage"], 1 / 337)
        self.assertEqual(out["unresolved_stores"], ["c"])
        self.assertEqual([r["count"] for r in out["tier_rows"]], [2, 0, 0, 0, 0, 0, 1])
        self.assertEqual(out["tier_rows"][-1]["share"], 1 / 3)

    def test_active_store_official_tiers(self):
        from operators.city_tier import CITY_TIER_GROUPS
        cities = [group[0][1] for group in CITY_TIER_GROUPS.values()]
        orders = pd.DataFrame(dict(store_name=list("abcdefaa"), store_create_date="2025-01-01",
                                   store_city=cities + ["上海", "上海市"], order_create_date="2026-05-31"))
        out = review.active_city_coverage(orders, "2026-05-31")
        self.assertEqual(out["active_stores"], 6)
        self.assertEqual([r["count"] for r in out["tier_rows"]], [1] * 6 + [0])

    def test_gender(self):
        orders = pd.DataFrame(dict(order_number=list("abbc"), order_gender=["男"] * 4, owner_gender=["女", "男", "男", None]))
        result = review.gender_distribution(orders)
        self.assertEqual(result["known"], 2)
        self.assertEqual(result["shares"], {"男": .5, "女": .5, "未知": None})
        self.assertEqual(result["unknown_rate"], 1 / 3)
        for sample in (orders.tail(1), orders.head(0)):
            out = review.gender_distribution(sample)
            self.assertEqual(out["known"], 0)
            self.assertTrue(all(value is None for value in out["shares"].values()))
        self.assertEqual(review.gender_distribution(orders, field="order_gender")["counts"]["男"], 3)
        orders.loc[2, "owner_gender"] = "女"
        with self.assertRaises(ValueError):
            review.gender_distribution(orders)

    def test_repeat(self):
        orders = pd.DataFrame(dict(
            order_number=list("abcd"), series_group_logic=["LS9"] + ["LS9M1"] * 3,
            lock_time=["2026-01-01", "2026-05-01", "2026-05-02", "2026-06-01"],
            delivery_date=["2026-02-01", None, None, None], invoice_upload_time=None,
            lead_phone_md5=None, buyer_one_id=["1", "1", None, "1"], owner_identity_no=None))
        out = review.returning_buyer_rate(orders, "2026-05-01", "2026-06-01", generation="LS9M1")
        self.assertEqual(out["summary"]["repeat_rate"], .5)
        self.assertEqual(out["summary"]["unknown"], 1)

    def test_launch_window(self):
        orders = pd.DataFrame(dict(
            order_number=list("abcd"), series_group_logic=["LS9"] + ["LS9M1"] * 3,
            lock_time=pd.to_datetime(["2026-04-01 10:00", "2026-05-01 19:59",
                                      "2026-05-01 20:00", "2026-05-01 21:00"]),
            delivery_date=["2026-05-01 12:00", None, None, None], invoice_upload_time=None,
            lead_phone_md5=None, buyer_one_id=["1"] * 4, owner_identity_no=None))
        out = review.returning_buyer_rate(orders, "2026-05-01 20:00", "2026-05-01 21:00", generation="LS9M1")
        self.assertEqual(out["window_start"], "2026-05-01T20:00:00")
        self.assertEqual(out["summary"]["n"], 1)
        self.assertEqual(out["summary"]["repeat"], 1)

    def test_hyper(self):
        from operators.orders.product_names import classify_product_names
        orders = pd.DataFrame({"product_name": ["全新智己LS9 Hyper", "全新智己LS9 52 Ultra 航盾", "全新智己LS9 66 Ultra 骁遥"]})
        self.assertEqual(classify_product_names(orders, "LS9M1").product_version.tolist(),
                         ["Hyper", "52 Ultra", "66 Ultra"])

    def test_period_rate(self):
        drives = pd.DataFrame({"create_date 年/月/日": ["2026年5月1日", "2026年5月2日"],
                               "试驾数": [10, 20]})
        leads = pd.DataFrame({"Assign Time 年/月/日": ["2026-05-02", "2026-05-01"],
                              "下发线索数": [90, 10], "下发线索当日试驾数": [1, 2]})
        window = ("2026-05-01", "2026-05-03")
        self.assertEqual(review.period_drive_rate(drives, leads, *window)["drive_rate"], .3)
        with self.assertRaises(ValueError):
            review.period_drive_rate(drives.iloc[:1], leads, *window)
        leads["下发线索数"] = 0
        self.assertIsNone(review.period_drive_rate(drives, leads, *window)["drive_rate"])

    def test_first_assignment_is_default(self):
        orders = pd.DataFrame(dict(order_number=["a"], lock_time=["2026-05-02"],
                                   first_assign_time=["2026-05-01"]))
        orders["valid_assign_time"] = ["2026-05-01 18:00"]
        self.assertEqual(review.lead_to_lock(orders)["mean_days"], 1)
        with self.assertRaisesRegex(ValueError, "first_assign_time"):
            review.lead_to_lock(orders.drop(columns="first_assign_time"))

    def test_mix(self):
        config = {"core_competitor_mapping": {"G": ["甲A", "乙B", "丙C"]}}
        data = pd.DataFrame(dict(date_month=["2026-01-01"] * 5 + ["2025-12-01"],
                                 brand=list("甲甲甲乙乙丙"), model=list("AAABBC"),
                                 sub_model=["高", "高", "低", None, "中", "旧"],
                                 sales=[2, 4, 2, 1, 4, 9]))
        out = review.core_competitor_mix(data, config, "G", as_of="2026-02-01")
        first = out["comparison"][0]["models"]
        self.assertEqual(first["甲A"]["share"], .75)
        self.assertEqual(first["乙B"]["share"], .8)
        self.assertIsNone(first["丙C"])
        self.assertEqual(out["rows"][1]["versions"][1]["sub_model"], "未知")

    def test_store_age(self):
        day = pd.Timestamp("2026-06-01")
        data = pd.DataFrame(dict(
            order_number=list("abcdefg"), store_name=list("ABCDEFG"),
            order_create_date=[day] * 6 + [day - pd.Timedelta(days=31)],
            store_create_date=[day - pd.Timedelta(days=n) for n in (0, 30, 31, 60, 90, 91, 100)],
            series_group_logic=list("GGGXGGG"),
            lock_time=[day, day, day, day, day - pd.Timedelta(days=1),
                       day + pd.Timedelta(days=1), day]))
        out = review.launch_store_locks(pd.concat([data, data.iloc[:1]]), "G",
                                        launch_open=day, as_of=day)
        self.assertEqual(out["locks_per_store"], 4 / 6)
        self.assertEqual(out["unassigned_or_inactive_locks"], 1)
        self.assertEqual([r["stores"] for r in out["age_rows"]], [2, 2, 1, 1, 0])
        self.assertEqual([r["locks"] for r in out["age_rows"]], [2, 1, 0, 0, 0])
        self.assertEqual(out["age_rows"][0]["lock_share"], 2 / 3)

    def test_store_age_boundaries(self):
        day = pd.Timestamp("2026-12-22")
        ages = [0, 30, 31, 60, 61, 90, 91, 365, 366, 730]
        data = pd.DataFrame(dict(order_number=range(10), store_name=list("ABCDEFGHIJ"),
                                 order_create_date=day, lock_time=day,
                                 store_create_date=day - pd.to_timedelta(ages, unit="D"),
                                 series_group_logic=list("GGGGGGGGGX")))
        result = review.launch_store_locks(data, "G", launch_open=day, as_of=day)
        rows = result["age_rows"]
        self.assertEqual([r["stores"] for r in rows], [2] * 5)
        self.assertEqual([r["locks"] for r in rows], [2, 2, 2, 2, 1])
        self.assertEqual(rows[-1]["locks_per_store"], .5)

    def test_unknown_display(self):
        known = {"tier": "五线", "count": 0}
        zero = [known, {"tier": "未知", "count": 0}]
        self.assertEqual(review.display_tier_rows(zero, zero), ([known], [known]))
        for value in (1, None):
            other = [known, {"tier": "未知", "count": value}]
            self.assertEqual(review.display_tier_rows(zero, other), (zero, other))
        self.assertEqual(review.display_tier_rows(zero, [known]), (zero, [known]))

    def test_review_metric_contract(self):
        metrics = json.loads((ROOT / "knowledge/metrics/metrics.json").read_text())
        relations = metrics["metric_relations"]
        self.assertNotIn("试驾率", relations["下发线索当日试驾率"]["aliases"])
        self.assertEqual(relations["试驾率"]["numerator"], "试驾量")
        self.assertEqual(metrics["metrics"]["试驾量"]["dataset"], "test_drive_data")
        self.assertEqual(relations["试驾率"]["denominator"], "下发线索数")
