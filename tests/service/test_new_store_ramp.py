import pandas as pd

from operators.new_store_ramp import run_new_store_ramp_operator


def _inputs():
    orders = pd.DataFrame(
        [
            ["A-open", "A", "2024-01-01", "2024-01-01 09:00:00", "上海市"],
            ["A-d30", "A", "2024-01-01", "2024-01-31 23:00:00", "上海市"],
            ["A-d31", "A", "2024-01-01", "2024-02-01 00:00:00", "上海市"],
            ["A-d60", "A", "2024-01-01", "2024-03-01 00:00:00", "上海市"],
            ["A-d90", "A", "2024-01-01", "2024-03-31 00:00:00", "上海市"],
            ["A-d91", "A", "2024-01-01", "2024-04-01 00:00:00", "上海市"],
            ["A-pre", "A", "2024-01-01", "2023-12-31 23:00:00", "上海市"],
            ["A-open", "A", "2024-01-01", "2024-01-01 09:00:00", "上海市"],
        ],
        columns=["order_number", "store_name", "store_create_date", "lock_time", "store_city"],
    )
    leads = pd.DataFrame(
        [["A", "2024-01-01", "IMA001"]],
        columns=["门店", "日期", "门店代码"],
    )
    store_info = pd.DataFrame(
        [["IMA001", "交付店"]],
        columns=["Dealer Code", "Dealer_type"],
    )
    return orders, leads, store_info


def test_ramp_uses_inclusive_offsets_dedup_and_excludes_preopening_orders():
    orders, leads, store_info = _inputs()
    result = run_new_store_ramp_operator(
        orders, leads, store_info, "2024-12-31", opening_years=(2024,)
    )
    assert result["error"] is None
    assert result["population_count"] == 1
    summary = {row["horizon_days"]: row for row in result["summary_rows"]}
    assert summary[30]["eligible_stores"] == 1
    assert summary[30]["mean_cumulative_locks"] == 2.0  # offsets 0 and 30
    assert summary[60]["mean_cumulative_locks"] == 4.0  # plus offsets 31 and 60
    assert summary[90]["mean_cumulative_locks"] == 5.0  # plus offset 90; 91 excluded
    assert summary[90]["total_cumulative_locks"] == 5
    assert summary[30]["median_cumulative_locks"] == 2.0


def test_ramp_does_not_treat_unobserved_horizon_as_zero():
    orders, leads, store_info = _inputs()
    # 2024-01-31 is day 30 for A: D30 is observable, D60 is not.
    result = run_new_store_ramp_operator(
        orders, leads, store_info, "2024-01-31", opening_years=(2024,)
    )
    assert result["error"] is None
    assert {row["horizon_days"] for row in result["summary_rows"]} == {30}
    assert result["cohorts"][0]["eligible_stores_by_horizon"]["30"] == 1
    assert result["cohorts"][0]["eligible_stores_by_horizon"]["60"] == 0
    assert result["cohorts"][0]["eligible_stores_by_horizon"]["90"] == 0


def test_ramp_groups_by_city_tier_dealer_type_and_opening_batch():
    orders = pd.DataFrame(
        [
            ["a1", "店甲", "2024-01-01", "2024-01-01 08:00:00", "上海市"],
            ["a2", "店甲", "2024-01-01", "2024-02-10 08:00:00", "上海市"],
            ["b1", "店乙", "2024-04-01", "2024-04-01 08:00:00", "杭州市"],
            ["b2", "店乙", "2024-04-01", "2024-05-01 08:00:00", "杭州市"],
            ["c1", "店丙", "2024-10-01", "2024-10-01 08:00:00", "未知地名"],
        ],
        columns=["order_number", "store_name", "store_create_date", "lock_time", "store_city"],
    )
    leads = pd.DataFrame(
        [
            ["店甲", "2024-01-10", "IMA010"],
            ["店乙", "2024-04-15", "IMH020"],
        ],
        columns=["门店", "日期", "门店代码"],
    )
    store_info = pd.DataFrame(
        [["IMA010", "交付店"], ["IMH020", "体验店"]],
        columns=["Dealer Code", "Dealer_type"],
    )
    result = run_new_store_ramp_operator(orders, leads, store_info, "2025-12-31")
    assert result["error"] is None
    assert result["population_count"] == 3
    # All stores have reached D90 by the as-of date.
    for rows in (result["city_tier_rows"], result["dealer_type_rows"]):
        keys = {"city_tier", "dealer_type"}
        for row in rows:
            if row["horizon_days"] == 90:
                if "city_tier" in row:
                    assert row["city_tier"] in {"一线", "新一线", "未知"}
                if "dealer_type" in row:
                    assert row["dealer_type"] in {"交付店", "体验店", "未知"}
    d90_tier = {row["city_tier"]: row for row in result["city_tier_rows"] if row["horizon_days"] == 90}
    assert d90_tier["一线"]["eligible_stores"] == 1
    assert d90_tier["新一线"]["eligible_stores"] == 1
    assert d90_tier["未知"]["eligible_stores"] == 1
    assert sum(row["eligible_stores"] for row in d90_tier.values()) == 3
    d90_type = {row["dealer_type"]: row for row in result["dealer_type_rows"] if row["horizon_days"] == 90}
    assert d90_type["交付店"]["eligible_stores"] == 1
    assert d90_type["体验店"]["eligible_stores"] == 1
    assert d90_type["未知"]["eligible_stores"] == 1
    assert {row["opening_batch"] for row in result["summary_rows"]} == {"2024"}
    # Quarterly opening batches contain Q1 1 store, Q2 1 store, Q4 1 store.
    q = run_new_store_ramp_operator(
        orders, leads, store_info, "2025-12-31", batch_granularity="quarter"
    )
    assert {row["opening_batch"] for row in q["summary_rows"]} == {"2024Q1", "2024Q2", "2024Q4"}
    m = run_new_store_ramp_operator(
        orders, leads, store_info, "2025-12-31", batch_granularity="month"
    )
    assert {row["opening_batch"] for row in m["summary_rows"]} == {"2024-01", "2024-04", "2024-10"}


def test_ramp_uses_latest_unambiguous_dealer_code_and_keeps_unknown_in_denominator():
    orders = pd.DataFrame(
        [["x1", "店甲", "2024-01-01", "2024-01-01", "上海市"]],
        columns=["order_number", "store_name", "store_create_date", "lock_time", "store_city"],
    )
    # 最新日期的门店代码有两个 → 歧义，不得回退到旧代码或名称。
    leads = pd.DataFrame(
        [
            ["店甲", "2024-01-10", "IMA010"],
            ["店甲", "2024-02-10", "IMH020"],
            ["店甲", "2024-02-10", "IMS020"],
        ],
        columns=["门店", "日期", "门店代码"],
    )
    store_info = pd.DataFrame(
        [["IMA010", "交付店"], ["IMH020", "体验店"], ["IMS020", "售后服务店"]],
        columns=["Dealer Code", "Dealer_type"],
    )
    result = run_new_store_ramp_operator(orders, leads, store_info, "2024-12-31")
    assert result["error"] is None
    d90 = next(row for row in result["dealer_type_rows"] if row["horizon_days"] == 90)
    assert d90["dealer_type"] == "未知"
    assert d90["eligible_stores"] == 1
    assert result["dealer_type_coverage"] == 0.0


def test_ramp_returns_contract_errors_for_missing_inputs():
    orders, leads, store_info = _inputs()
    assert run_new_store_ramp_operator(orders.iloc[0:0], leads, store_info, "2024-12-31")["error"] == "no_order_data"
    assert run_new_store_ramp_operator(orders.drop(columns=["store_city"]), leads, store_info, "2024-12-31")["error"] == "missing_order_fields"
    assert run_new_store_ramp_operator(orders, leads, store_info, "not-a-date")["error"] == "invalid_as_of"
    assert run_new_store_ramp_operator(orders, leads, store_info, "2024-12-31", horizons=(0,))["error"] == "invalid_horizons"
    assert run_new_store_ramp_operator(orders, leads, store_info, "2024-12-31", batch_granularity="week")["error"] == "invalid_batch_granularity"


def test_new_store_ramp_is_discoverable_as_direct_call():
    import json
    from pathlib import Path

    from operators.registry import get_operator_catalog_md, get_registered_operator_callables

    root = Path(__file__).resolve().parents[2]
    registry = json.loads((root / "operators/registry.json").read_text(encoding="utf-8"))
    catalog = json.loads((root / "operators/operator_catalog.json").read_text(encoding="utf-8"))
    call = "operators.new_store_ramp.run_new_store_ramp_operator"
    assert registry["operators"]["new_store_ramp"]["callable"] == call
    assert get_registered_operator_callables()["new_store_ramp"] == call
    entry = next(row for row in catalog if row.get("callable") == call)
    assert "New Store Ramp Analyzer" in entry["title"]
    assert "D30/D60/D90" in entry["summary"]
    assert "城市线级" in entry["summary"] and "Dealer_type" in entry["summary"]
    assert call in get_operator_catalog_md()
    assert "new_store_ramp" not in registry["intent_map"]
