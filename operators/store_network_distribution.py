"""active_store_breakdown：对 active_store_base 有效门店母集做结构分布。"""
from __future__ import annotations

from collections import Counter
from typing import Any

import pandas as pd

from operators.active_store import get_active_store_names, _to_day_series
from operators.city_tier import (
    CITY_TIER_STANDARD,
    REPORT_TIER_ORDER,
    UNKNOWN_TIER,
    classify_city,
)

STORE_TYPE_FIELD = "Dealer_type"
CITY_FIELD = "store_city"
TYPE_UNKNOWN = "未知"


def _latest_identity_map(
    leads: pd.DataFrame, as_of: str | pd.Timestamp | None
) -> tuple[dict[str, str], list[str]]:
    """Return latest unambiguous active store-name -> Dealer Code bridge.

    Uses the identity history already maintained in store_daily_leads. If the
    caller supplies a date, only identities observed on/before that date count.
    """
    required = {"门店", "日期", "门店代码"}
    if leads is None or not required.issubset(leads.columns):
        return {}, []
    work = leads[["门店", "日期", "门店代码"]].copy()
    work["日期"] = pd.to_datetime(work["日期"], errors="coerce")
    work["门店"] = work["门店"].astype(str).str.strip()
    work["门店代码"] = work["门店代码"].astype(str).str.strip().str.upper()
    work = work.dropna(subset=["日期"])
    work = work[work["门店"].ne("") & work["门店代码"].ne("")]
    if as_of is not None:
        work = work[work["日期"] <= pd.Timestamp(as_of).normalize()]
    if work.empty:
        return {}, []
    latest = work.groupby("门店")["日期"].transform("max")
    current = work[work["日期"].eq(latest)]
    mapping: dict[str, str] = {}
    ambiguous: list[str] = []
    for name, group in current.groupby("门店", sort=False):
        codes = sorted(set(group["门店代码"]))
        if len(codes) == 1:
            mapping[name] = codes[0]
        else:
            ambiguous.append(name)
    return mapping, ambiguous


def _summarize(values: list[str], order: tuple[str, ...]) -> list[dict[str, Any]]:
    counts = Counter(values)
    labels = [*order, *(sorted(set(counts) - set(order)))]
    total = len(values)
    return [
        {
            "category": label,
            "count": int(counts[label]),
            "share": (counts[label] / total) if total else 0.0,
        }
        for label in labels
    ]


def run_store_network_distribution_operator(
    orders: pd.DataFrame,
    leads: pd.DataFrame,
    store_info: pd.DataFrame,
    as_of: str | pd.Timestamp,
) -> dict[str, Any]:
    """Classify the active-store operator population by Dealer_type and city tier.

    Population and denominator are exactly the unique raw store_name values
    returned by ``get_active_store_names``. Dealer_type is joined through the
    latest unambiguous ``store_daily_leads.门店代码`` identity to
    ``store_info.Dealer Code``. City tier uses order_data.store_city and the
    canonical city_tier classifier, aggregated to report tiers.
    """
    empty = {"type": "store_network_distribution", "error": None}
    order_required = {"store_name", "store_create_date"}
    order_date_col = "order_create_date" if "order_create_date" in (orders.columns if orders is not None else []) else "order_create_time"
    if orders is None or orders.empty:
        return {**empty, "error": "no_order_data", "message": "缺少订单数据。"}
    if orders is not None:
        order_missing = (order_required | {order_date_col, "store_city"}) - set(orders.columns)
    else:
        order_missing = order_required | {order_date_col, "store_city"}
    if order_missing:
        missing = sorted(order_missing)
        return {**empty, "error": "missing_order_fields", "message": f"订单数据缺少字段: {missing}"}
    if store_info is None or store_info.empty:
        return {**empty, "error": "no_store_info", "message": "缺少门店主数据。"}
    required_master = {"Dealer Code", "Dealer_type"}
    if not required_master.issubset(store_info.columns):
        missing = sorted(required_master - set(store_info.columns))
        return {**empty, "error": "missing_store_info_fields", "message": f"门店主数据缺少字段: {missing}"}
    if leads is None or not {"门店", "日期", "门店代码"}.issubset(leads.columns):
        return {
            **empty,
            "error": "missing_identity_bridge",
            "message": "门店线索数据缺少门店/日期/门店代码，无法按 Dealer Code 关联。",
        }
    invalid_as_of = pd.to_datetime(as_of, errors="coerce")
    if pd.isna(invalid_as_of):
        return {**empty, "error": "invalid_as_of", "message": "as_of 必须是有效日期。"}

    as_of_day = pd.Timestamp(invalid_as_of).normalize()
    active = get_active_store_names(orders, as_of_day)
    active_names = list(dict.fromkeys(str(name).strip() for name in active if str(name).strip()))
    if not active_names:
        return {**empty, "error": "no_active_stores", "message": "active_store 算子未返回有效门店。"}

    bridge, ambiguous_bridge = _latest_identity_map(leads, as_of_day)
    master = store_info.copy()
    if "Store Create Status Desc" in master.columns:
        master = master[master["Store Create Status Desc"].astype(str).str.strip().ne("全部")]
    master["Dealer Code"] = master["Dealer Code"].astype(str).str.strip().str.upper()
    master["Dealer_type"] = master["Dealer_type"].astype(str).str.strip().replace("", TYPE_UNKNOWN)
    master = master[master["Dealer Code"].ne("")]
    code_counts = master["Dealer Code"].value_counts()
    duplicate_codes = set(code_counts[code_counts.gt(1)].index)
    master_by_code = master.drop_duplicates("Dealer Code", keep=False).set_index("Dealer Code")

    # Each active raw store_name is one population member, even if several
    # entries resolve to a common Dealer Code.
    store_types: list[str] = []
    matched_type_stores = 0
    unmatched_type: list[str] = []
    for name in active_names:
        code = bridge.get(name)
        if not code or code in duplicate_codes or code not in master_by_code.index:
            store_types.append(TYPE_UNKNOWN)
            unmatched_type.append(name)
            continue
        matched_type_stores += 1
        store_types.append(str(master_by_code.at[code, "Dealer_type"]) or TYPE_UNKNOWN)

    # Keep one city per active raw store_name. Conflicting city identities are
    # represented as unknown rather than choosing an arbitrary order row.
    normalized_orders = orders.copy()
    normalized_orders["_date"] = _to_day_series(normalized_orders)
    normalized_orders["_store_name"] = normalized_orders["store_name"].astype(str).str.strip()
    normalized_orders["_store_city"] = normalized_orders[CITY_FIELD].fillna("").astype(str).str.strip()
    window_start = as_of_day - pd.Timedelta(days=29)
    window = normalized_orders[
        normalized_orders["_store_name"].isin(active_names)
        & normalized_orders["_date"].between(window_start, as_of_day)
    ]
    city_tiers: list[str] = []
    missing_city_stores: list[str] = []
    unmapped_city_stores: list[str] = []
    conflicting_city_stores: list[str] = []
    for name in active_names:
        cities = sorted(set(window.loc[window["_store_name"].eq(name), "_store_city"]) - {""})
        if not cities:
            missing_city_stores.append(name)
            city_tiers.append(UNKNOWN_TIER)
        elif len(cities) > 1:
            conflicting_city_stores.append(name)
            city_tiers.append(UNKNOWN_TIER)
        else:
            tier = classify_city(cities[0], aggregate=True)
            if tier == UNKNOWN_TIER:
                unmapped_city_stores.append(name)
            city_tiers.append(tier)

    type_order = ("交付店", "体验店", "售后服务店", "未分类", TYPE_UNKNOWN)
    tier_order = ("一线", "新一线", "二线", "三线及以下", UNKNOWN_TIER)
    return {
        "type": "store_network_distribution",
        "as_of": as_of_day.date().isoformat(),
        "window_start": window_start.date().isoformat(),
        "window_end": as_of_day.date().isoformat(),
        "window_days": 30,
        "population_operator": "active_store",
        "population_count": len(active_names),
        "type_population_count": len(active_names),
        "city_population_count": len(active_names),
        "type_matched_count": matched_type_stores,
        "type_unknown_count": len(unmatched_type),
        "type_coverage": (matched_type_stores / len(active_names)) if active_names else 0.0,
        "type_match_status": "complete" if not unmatched_type else "partial",
        "population_deduplication": "unique raw order_data.store_name, identical to active_store operator",
        "type_field": STORE_TYPE_FIELD,
        "type_bridge": "latest unambiguous store_daily_leads (門店, 日期) -> 门店代码 -> store_info.Dealer Code",
        "type_matched_count": matched_type_stores,
        "type_unknown_count": len(unmatched_type),
        "type_rows": _summarize(store_types, type_order),
        "city_field": CITY_FIELD,
        "city_tier_standard": CITY_TIER_STANDARD,
        "city_tier_granularity": "report",
        "city_matched_count": len(active_names) - len(missing_city_stores) - len(unmapped_city_stores) - len(conflicting_city_stores),
        "city_unknown_count": len(missing_city_stores) + len(unmapped_city_stores) + len(conflicting_city_stores),
        "city_coverage": (
            (len(active_names) - len(missing_city_stores) - len(unmapped_city_stores) - len(conflicting_city_stores))
            / len(active_names)
        ) if active_names else 0.0,
        "city_unknown_reasons": {
            "missing_city": len(missing_city_stores),
            "unmapped_city": len(unmapped_city_stores),
            "conflicting_city": len(conflicting_city_stores),
        },
        "city_tier_rows": _summarize(city_tiers, tier_order),
        "bridge_ambiguous_store_names": len(ambiguous_bridge),
        "duplicate_master_dealer_codes": len(duplicate_codes),
        "data_source": ["order_data", "store_daily_leads", "store_info"],
    }
