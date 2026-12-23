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

    def test_gender(self):
        orders = pd.DataFrame(dict(order_number=list("abbc"), order_gender=["女", "男", "男", None]))
        self.assertEqual(review.gender_distribution(orders)["shares"]["未知"], 1 / 3)
        orders.loc[2, "order_gender"] = "女"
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
