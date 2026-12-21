import pandas as pd
import json
from pathlib import Path

from operators.store_network_distribution import run_store_network_distribution_operator


def test_store_network_distribution_uses_active_store_population_and_code_bridge():
    orders = pd.DataFrame(
        [
            ["订单甲", "简称甲", "2026-12-21", "2020-01-01", "上海市"],
            ["订单乙", "简称甲", "2026-12-01", "2020-01-01", "上海市"],
            ["订单丙", "简称乙", "2026-12-20", "2020-01-01", "杭州市"],
            ["订单丁", "未来门店", "2026-12-20", "2026-12-22", "北京市"],
        ],
        columns=["order_number", "store_name", "order_create_date", "store_create_date", "store_city"],
    )
    leads = pd.DataFrame(
        [
            ["简称甲", "2026-12-20", "IMA001"],
            ["简称乙", "2026-12-20", "IMH001"],
        ],
        columns=["门店", "日期", "门店代码"],
    )
    master = pd.DataFrame(
        [
            ["IMA001", "交付店", "开业"],
            ["IMH001", "体验店", "暂停"],
        ],
        columns=["Dealer Code", "Dealer_type", "Store Create Status Desc"],
    )

    result = run_store_network_distribution_operator(orders, leads, master, "2026-12-21")

    assert result["population_count"] == 2
    assert result["type_matched_count"] == 2
    assert {r["category"]: r["count"] for r in result["type_rows"]} == {
        "交付店": 1,
        "体验店": 1,
        "售后服务店": 0,
        "未分类": 0,
        "未知": 0,
    }
    assert {r["category"]: r["count"] for r in result["city_tier_rows"]} == {
        "一线": 1,
        "新一线": 1,
        "二线": 0,
        "三线及以下": 0,
        "未知": 0,
    }
    assert sum(r["count"] for r in result["type_rows"]) == result["population_count"]
    assert sum(r["count"] for r in result["city_tier_rows"]) == result["population_count"]


def test_store_network_distribution_keeps_unmatched_and_unknowns_in_denominator():
    orders = pd.DataFrame(
        [
            ["1", "代码缺失", "2026-12-21", "2020-01-01", "未知地名"],
            ["2", "无城市", "2026-12-20", "2020-01-01", ""],
        ],
        columns=["order_number", "store_name", "order_create_date", "store_create_date", "store_city"],
    )
    leads = pd.DataFrame(
        [["代码缺失", "2026-12-20", "NOPE"]], columns=["门店", "日期", "门店代码"]
    )
    master = pd.DataFrame(
        [["IMA999", "交付店", "开业"]],
        columns=["Dealer Code", "Dealer_type", "Store Create Status Desc"],
    )

    result = run_store_network_distribution_operator(orders, leads, master, "2026-12-21")

    assert result["population_count"] == 2
    assert result["type_unknown_count"] == 2
    assert result["city_unknown_count"] == 2
    assert {r["category"]: r["count"] for r in result["type_rows"]}["未知"] == 2
    assert {r["category"]: r["count"] for r in result["city_tier_rows"]}["未知"] == 2


def test_store_network_distribution_rejects_missing_bridge_contract():
    result = run_store_network_distribution_operator(
        pd.DataFrame(columns=["store_name", "order_create_date", "store_create_date", "store_city"]),
        pd.DataFrame(columns=["门店", "日期"]),
        pd.DataFrame(columns=["Dealer Code", "Dealer_type"]),
        "2026-12-21",
    )
    assert result["error"] == "no_order_data"


def test_store_network_distribution_uses_latest_code_and_audits_ambiguity():
    orders = pd.DataFrame(
        [
            ["1", "正常店", "2026-12-21", "2020-01-01", "上海市"],
            ["2", "歧义店", "2026-12-21", "2020-01-01", "未知地名"],
            ["3", "重复主档店", "2026-12-21", "2020-01-01", "杭州市"],
        ],
        columns=["order_number", "store_name", "order_create_date", "store_create_date", "store_city"],
    )
    leads = pd.DataFrame(
        [
            ["正常店", "2026-12-01", "IMH010"],
            ["正常店", "2026-12-20", "IMA010"],
            ["歧义店", "2026-12-20", "IMA011"],
            ["歧义店", "2026-12-20", "IMH011"],
            ["重复主档店", "2026-12-20", "IMD012"],
        ],
        columns=["门店", "日期", "门店代码"],
    )
    master = pd.DataFrame(
        [
            ["IMA010", "未分类", "开业"],
            ["IMA011", "交付店", "开业"],
            ["IMH011", "体验店", "开业"],
            ["IMD012", "交付店", "开业"],
            ["IMD012", "售后服务店", "暂停"],
        ],
        columns=["Dealer Code", "Dealer_type", "Store Create Status Desc"],
    )

    result = run_store_network_distribution_operator(orders, leads, master, "2026-12-21")

    assert result["population_count"] == 3
    assert result["type_matched_count"] == 1
    assert result["type_unknown_count"] == 2
    assert {row["category"]: row["count"] for row in result["type_rows"]}["未分类"] == 1
    assert {row["category"]: row["count"] for row in result["type_rows"]}["未知"] == 2
    assert result["bridge_ambiguous_store_names"] == 1
    assert result["duplicate_master_dealer_codes"] == 1
    assert result["city_unknown_reasons"] == {
        "missing_city": 0,
        "unmapped_city": 1,
        "conflicting_city": 0,
    }
    assert result["city_unknown_count"] == 1


def test_store_network_distribution_is_discoverable_as_direct_call():
    from operators.registry import get_operator_catalog_md, get_registered_operator_callables

    root = Path(__file__).resolve().parents[2]
    registry = json.loads((root / "operators/registry.json").read_text(encoding="utf-8"))
    catalog = json.loads((root / "operators/operator_catalog.json").read_text(encoding="utf-8"))
    call = "operators.store_network_distribution.run_store_network_distribution_operator"
    assert registry["operators"]["store_network_distribution"]["callable"] == call
    assert registry["operators"]["store_network_distribution"]["parent_operator"] == "active_store"
    assert get_registered_operator_callables()["store_network_distribution"] == call
    entry = next(row for row in catalog if row.get("callable") == call)
    assert "active_store" in entry["summary"]
    assert "Dealer_type" in entry["summary"]
    assert "city_tier" in entry["summary"]
    assert call in get_operator_catalog_md()
    assert "下游母算子 `active_store`" in get_operator_catalog_md()
    assert "store_network_distribution" not in registry["intent_map"]
