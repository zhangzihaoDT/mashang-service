import json

import pandas as pd
import pytest

from jobs import launch_review as job
from jobs.adapter import load_jobs, validate_params


def test_params():
    cfg = load_jobs()["launch_review"]
    args = {"generation": "LS9M1", "as_of": "2026-12-17"}
    assert validate_params(cfg, args) == args
    for bad in ({}, {"generation": "LS9M1"}, dict(args, path="x"), dict(args, generation="../x")):
        with pytest.raises(ValueError):
            validate_params(cfg, bad)


@pytest.mark.parametrize("gen,day", [("unknown", "2026-12-17"), ("LS9M1", "2026-12-16"),
                                      ("LS9M1", "2026-02-30")])
def test_invalid(gen, day):
    assert job.build_contract(gen, day)["status"] == "error"


@pytest.fixture
def frames(monkeypatch):
    orders = pd.DataFrame(dict(
        order_number=["private1", "private2"], product_name=["全新智己LS9 Hyper", "LS9"],
        order_type="用户车", buyer_identity_no=None, owner_identity_no=None,
        order_create_date=pd.Timestamp("2026-12-12"), store_create_date=pd.Timestamp("2026-01-01"),
        store_name=["A", "B"], store_city="上海市", license_city="上海市",
        owner_gender="女", buyer_age=30, first_assign_time=pd.Timestamp("2026-12-10"),
        lock_time=pd.to_datetime(["2026-12-17 20:00", "2026-12-18 10:00"]),
        intention_payment_time=pd.Timestamp("2026-12-12"), intention_refund_time=pd.NaT,
        deposit_payment_time=pd.NaT, deposit_refund_time=pd.NaT, approve_refund_time=pd.NaT,
        delivery_date=pd.Timestamp("2026-12-18"), invoice_upload_time=pd.NaT))
    frames = {"order_data": orders,
              "assign_data": pd.DataFrame({"Assign Time 年/月/日": ["2026-12-17"], "下发线索数": [10]})}
    monkeypatch.setattr(job, "_load", lambda scope, day: (frames, []))
    return frames


def test_partial_and_privacy(frames):
    out = job.build_contract("LS9M1", "2026-12-17")
    assert out["status"] == "partial_success", out["errors"]
    assert "private" not in json.dumps(out, allow_nan=False)
    assert sum(out["result"]["summary"].values()) == 21
    groups = out["result"]["modules"]
    assert groups["delivery"]["lock_to_delivery"]["data"]["valid"] == 0
    assert groups["product"]["versions"]["data"]["counts"] == {"Hyper": 1}
    assert groups["channel"]["store_locks"]["data"]["zero_lock_stores"] == 1
    active = groups["channel"]["active_store_count"]["data"]
    assert active["active_store_count"] == 2
    assert active["tier_rows"][0]["count"] == 2
    assert active["display_rows"] == active["tier_rows"][:-1]
    ages = groups["channel"]["store_age"]["data"]
    assert [r["age_days"] for r in ages] == ["0–30", "31–60", "61–90", "91–365", "366+"]
    assert ages[3]["stores"] == 2 and ages[3]["locks"] == 1
    assert groups["conversion"]["leads"]["data"] == 10
    assert groups["conversion"]["drive_rate"]["status"] == "FAIL"
    assert out["followup_context"]["generation"] == "LS9M1"


def test_license_city_official_tiers(frames):
    frames["order_data"]["license_city"] = "忻州市"
    result = job.build_contract("LS9M1", "2026-12-17")["result"]
    city = result["profiles"]["city_tier"]
    assert city["granularity"] == "official"
    assert city["city_field"] == "license_city"
    assert [row["tier"] for row in city["rows"]] == ["一线", "新一线", "二线", "三线", "四线", "五线", "未知"]
    assert [row["count"] for row in city["rows"]] == [0, 0, 0, 0, 0, 1, 0]
    assert city["total"] == result["retail_locks"]
    assert city["display_rows"] == city["rows"][:-1]


def test_nonzero_unknown_visible(frames):
    frames["order_data"]["license_city"] = "未匹配"
    frames["order_data"]["store_city"] = "未匹配"
    result = job.build_contract("LS9M1", "2026-12-17")["result"]
    city = result["profiles"]["city_tier"]
    active = result["modules"]["channel"]["active_store_count"]["data"]
    assert city["display_rows"] == city["rows"]
    assert active["display_rows"] == active["tier_rows"]
    assert city["unknown_count"] == 1 and active["tier_rows"][-1]["count"] == 2


def test_incomplete_day(frames):
    assert job.build_contract("LS9M1", "2026-12-18")["status"] == "error"


def test_incomplete_day_within_thirty_minute_grace(frames):
    frames["order_data"].loc[1, "lock_time"] = pd.Timestamp("2026-12-18 23:40")
    out = job.build_contract("LS9M1", "2026-12-18")
    assert out["status"] != "error"
    assert out["result"]["window"]["lock_observation_end"].startswith("2026-12-18T23:40")


def test_incomplete_day_beyond_thirty_minute_grace(frames):
    frames["order_data"].loc[1, "lock_time"] = pd.Timestamp("2026-12-18 23:29:59")
    assert job.build_contract("LS9M1", "2026-12-18")["status"] == "error"


def test_config_dimensions_are_not_metrics(frames):
    config = pd.DataFrame([
        ("外饰", "EXCOLOR", "黑", "BK"),
        ("内饰", "INCOLOR", "灰", "GY"),
        ("轮毂", "WHEEL", "21寸", "21"),
        ("已选", "PACK", "智选包", "Pro"),
    ], columns=["Attribute", "attribute_code", "value", "value_code"])
    config["Order Number"] = "private1"
    frames.update(config_attribute=lambda ids: config, config_semantics={})
    result = job.build_contract("LS9M1", "2026-12-17")["result"]
    assert sum(result["summary"].values()) == 21
    product = result["modules"]["product"]
    assert product["config_selection_rate"]["status"] == "PASS"
    ranks = product["config_preference_ranking"]["data"]
    assert {r["dimension"] for r in ranks} == {"外饰", "内饰", "轮毂", "选装包"}
    assert all(r["rows"][0]["rank"] == 1 for r in ranks)


def test_config_known_base_and_observed_dimensions():
    from operators.launch_report import _configuration
    target = pd.DataFrame({"order_number": list("abcde"), "series_group_logic": "LS9M1"})
    config = pd.DataFrame({"Order Number": list("aabcdd"), "Attribute": "外饰",
                           "attribute_code": "EXCOLOR", "value": list("黑黑黑白黑白"),
                           "value_code": list("BBBWBW")})
    rates, ranks, reason = _configuration(target, config, {}, "LS9", "LS9M1")
    assert (rates[0]["known_orders"], rates[0]["conflict_orders"], rates[0]["missing_orders"]) == (3, 1, 1)
    assert rates[0]["groups"][0]["share_of_known"] == 2 / 3
    assert rates[0]["groups"][0]["share_of_total"] == 2 / 5
    assert [r["value"] for r in ranks[0]["rows"]] == ["黑", "白"]
    assert len(ranks) == len(rates) == 1
    assert reason == "缺失或冲突维度：外饰"
    rates, ranks, reason = _configuration(target.iloc[:3], config.iloc[:4], {}, "LS9", "LS9M1")
    assert reason is None
    assert [row["dimension"] for row in ranks] == ["外饰"]
    assert _configuration(target, config.iloc[:0], {}, "LS9", "LS9M1")[0] is None


def test_launch_day_cohort(frames):
    from operators.orders.presale_funnel import compute_funnel
    definition = json.loads(job.BUSINESS_DEFINITION_PATH.read_bytes())
    orders = pd.concat([frames["order_data"].iloc[:1]] * 7, ignore_index=True)
    orders["order_number"] = list("abcdefg")
    orders["series_group_logic"] = "LS9M1"
    orders["intention_payment_time"] = pd.to_datetime([
        "2026-12-16 23:59", "2026-12-17 00:00", "2026-12-17 23:59",
        "2026-12-18 00:00", "2026-12-17 10:00", "2026-12-17 11:00", "2026-12-17 12:00"])
    orders["lock_time"] = pd.to_datetime([
        "2026-12-17 20:00", "2026-12-17 21:00", "2026-12-22 23:59",
        "2026-12-19 00:00", "2026-12-23 00:00", "2026-12-17 09:00", None])
    orders = pd.concat([orders, orders.iloc[:2]], ignore_index=True)
    for day, expected in [(17, 1), (22, 2)]:
        out = compute_funnel(orders, definition, "LS9M1", pd.Timestamp(2026, 12, day),
                             False, include_launch_day=True)
        assert out["launch_day_intention_share"] == 5 / 6
        assert out["launch_day_intention_locks"] == expected
        assert out["launch_day_same_day_locks"] == 1
        assert out["presale_locks_on_launch_day"] == 2
        assert out["launch_day_reversed_locks"] == 1


def test_full_pool_retail_conversion(frames):
    orders = pd.concat([frames["order_data"].iloc[:1]] * 6, ignore_index=True)
    orders["order_number"] = list("abcdef")
    orders["order_type"] = ["用户车", None, "员工", "用户车", None, "用户车"]
    orders.loc[1:4, "intention_payment_time"] = pd.Timestamp("2026-12-17 10:00")
    orders.loc[1, "lock_time"] = pd.NaT
    orders.loc[3, "lock_time"] = pd.Timestamp("2026-12-18 10:00")
    orders.loc[5, "lock_time"] = pd.Timestamp("2026-12-19 10:00")
    frames["order_data"] = orders
    result = job.build_contract("LS9M1", "2026-12-18")
    launch = result["result"]["modules"]["launch"]
    pool = launch["presale"]["data"]
    assert pool["cohort_total"] == 6 and pool["missing_order_type"] == 2
    assert pool["all_type_locks"] == 4 and pool["other_or_unknown_locks"] == 2
    assert pool["pending"] == 2 and pool["lock_total"] == 2
    assert launch["presale_lock_rate"]["data"] == 2 / 6
    assert launch["launch_day_intention_share"]["data"] == 4 / 6
    assert launch["launch_day_intention_locks"]["data"] == 1
    assert pool["launch_day_same_day_locks"] == 0
    assert pool["prelaunch_lock_rate"] == 1 / 2
    assert pool["launch_day_lock_rate"] == 1 / 4
    assert launch["locks"]["data"]["cumulative_lock_count"] == 2
    assert launch["locks"]["data"]["cumulative_intention_conv"] == 2


def test_launch_chart_inputs_are_aggregates(frames):
    result = job.build_contract("LS9M1", "2026-12-17")["result"]
    assert result["cumulative_locks"] == [result["retail_locks"]] == [1]
    assert result["daily"][-1] == {"date": "2026-12-17", "offset": 0, "leads": 10, "drives": None}
    assert result["profiles"]["store_city"]["city_field"] == "store_city"
    cycle = result["modules"]["conversion"]["lead_to_lock"]["data"]
    assert "days_by_order" not in cycle
    assert cycle["histogram"]["lower_days"] == [0, 1, 3, 7, 14, 30, 90]
    assert cycle["histogram"]["counts"] == [0, 0, 0, 1, 0, 0, 0]
