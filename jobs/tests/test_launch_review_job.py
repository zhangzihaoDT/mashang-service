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
    assert sum(out["result"]["summary"].values()) == 19
    groups = out["result"]["modules"]
    assert groups["delivery"]["lock_to_delivery"]["data"]["valid"] == 0
    assert groups["product"]["versions"]["data"]["counts"] == {"Hyper": 1}
    assert groups["channel"]["store_locks"]["data"]["zero_lock_stores"] == 1
    active = groups["channel"]["active_store_count"]["data"]
    assert active["active_store_count"] == 2
    assert active["tier_rows"][0]["count"] == 2
    assert groups["conversion"]["leads"]["data"] == 10
    assert groups["conversion"]["drive_rate"]["status"] == "FAIL"
    assert out["followup_context"]["generation"] == "LS9M1"


def test_incomplete_day(frames):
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
    assert sum(result["summary"].values()) == 19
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
