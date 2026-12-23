"""New Store Ramp Analyzer：新店开业后 D30 / D60 / D90 累计锁单。

门店以订单侧原始 store_name 为粒度；开业日取该名称在订单表中最早的
store_create_date。D30/D60/D90 从开业日（D0）累计到开业日 + N 天（含首尾），
按 order_number 去重，且不纳入开业日前的锁单。

支持按开业批次、城市线级与门店业态（store_info.Dealer_type）分组。城市线级
调用 city_tier.classify_city(aggregate=True)；门店业态经 store_daily_leads 最近
无歧义门店代码映射到 store_info.Dealer Code 后再匹配。匹配不到或存在歧义的
门店保留在分母中并归入“未知”。
"""
from __future__ import annotations

from typing import Any, Sequence

import pandas as pd

from operators.city_tier import (
    CITY_TIER_STANDARD,
    REPORT_TIER_ORDER,
    UNKNOWN_TIER,
    classify_city,
)
from operators.store_network_distribution import _latest_identity_map

DEFAULT_HORIZONS = (30, 60, 90)
DEALER_TYPE_ORDER = ("交付店", "体验店", "售后服务店", "未分类", "未知")
CITY_TIER_ORDER = (*REPORT_TIER_ORDER, UNKNOWN_TIER)
BATCH_GRANULARITIES = ("year", "quarter", "month")


def _error(code: str, message: str) -> dict[str, Any]:
    return {"type": "new_store_ramp", "error": code, "message": message}


def _batch(open_dates: pd.Series, granularity: str) -> pd.Series:
    if granularity == "year":
        return open_dates.dt.year.astype(str)
    if granularity == "quarter":
        return open_dates.dt.year.astype(str) + "Q" + open_dates.dt.quarter.astype(str)
    return open_dates.dt.strftime("%Y-%m")


def _aggregate(frame: pd.DataFrame, keys: list[str]) -> list[dict[str, Any]]:
    """Aggregate store-level observations; do not invent rows for empty groups."""
    if frame.empty:
        return []
    grouped = frame.groupby(keys, dropna=False, observed=True)["cumulative_locks"].agg(
        eligible_stores="size",
        mean_cumulative_locks="mean",
        median_cumulative_locks="median",
        total_cumulative_locks="sum",
    ).reset_index()
    for col in ("mean_cumulative_locks", "median_cumulative_locks"):
        grouped[col] = grouped[col].astype(float).round(4)
    grouped["eligible_stores"] = grouped["eligible_stores"].astype(int)
    grouped["total_cumulative_locks"] = grouped["total_cumulative_locks"].astype(int)
    return grouped.to_dict("records")


def run_new_store_ramp_operator(
    orders: pd.DataFrame,
    leads: pd.DataFrame,
    store_info: pd.DataFrame,
    as_of: str | pd.Timestamp,
    *,
    horizons: Sequence[int] = DEFAULT_HORIZONS,
    opening_years: Sequence[int] | None = None,
    batch_granularity: str = "year",
) -> dict[str, Any]:
    """Run the New Store Ramp Analyzer.

    Each unique raw ``store_name`` is one store. ``opening_years`` optionally
    limits the cohort; by default all openings through ``as_of`` are included.
    A store is only included at horizon N when opening date + N days <= as_of;
    unobserved horizon values are never filled with zero.
    """
    if batch_granularity not in BATCH_GRANULARITIES:
        return _error("invalid_batch_granularity", f"batch_granularity 必须是 {BATCH_GRANULARITIES}。")
    if orders is None or orders.empty:
        return _error("no_order_data", "缺少订单数据。")
    required_orders = {"order_number", "store_name", "store_create_date", "lock_time", "store_city"}
    missing_orders = sorted(required_orders - set(orders.columns))
    if missing_orders:
        return _error("missing_order_fields", f"订单数据缺少字段: {missing_orders}")
    if store_info is None or store_info.empty:
        return _error("no_store_info", "缺少门店主数据。")
    required_master = {"Dealer Code", "Dealer_type"}
    missing_master = sorted(required_master - set(store_info.columns))
    if missing_master:
        return _error("missing_store_info_fields", f"门店主数据缺少字段: {missing_master}")
    if leads is None or not {"门店", "日期", "门店代码"}.issubset(leads.columns):
        return _error("missing_identity_bridge", "门店线索数据缺少门店/日期/门店代码，无法按 Dealer Code 关联门店业态。")

    try:
        horizon_list = sorted({int(h) for h in horizons})
    except (TypeError, ValueError):
        return _error("invalid_horizons", "horizons 必须是正整数列表。")
    if not horizon_list or any(h <= 0 for h in horizon_list):
        return _error("invalid_horizons", "horizons 必须是正整数列表。")
    try:
        as_of_day = pd.Timestamp(as_of).normalize()
    except (TypeError, ValueError):
        return _error("invalid_as_of", "as_of 必须是有效日期。")
    if pd.isna(as_of_day):
        return _error("invalid_as_of", "as_of 必须是有效日期。")

    work = orders.copy()
    work["_open"] = pd.to_datetime(work["store_create_date"], errors="coerce").dt.normalize()
    work["_lock"] = pd.to_datetime(work["lock_time"], errors="coerce")
    work = work[work["store_name"].notna() & work["_open"].notna()]

    # A store is one raw store_name. The earliest dated opening record is the
    # opening date, matching the active_store operator's eligibility rule.
    stores = work.groupby("store_name", as_index=False)["_open"].min().rename(columns={"_open": "opening_date"})
    stores = stores[stores["opening_date"] <= as_of_day].copy()
    if opening_years is not None:
        allowed_years = {int(year) for year in opening_years}
        stores = stores[stores["opening_date"].dt.year.isin(allowed_years)].copy()
    if stores.empty:
        return _error("no_new_stores", "指定开业年份内没有截至统计日已开业的门店。")
    stores["opening_year"] = stores["opening_date"].dt.year.astype(int)
    stores["opening_batch"] = _batch(stores["opening_date"], batch_granularity).to_numpy()

    cohort_names = stores["store_name"].tolist()
    cohort_work = work[work["store_name"].isin(cohort_names)].copy()

    # City tier: accept one unambiguous store_city per store_name; conflicts
    # are retained as 未知 rather than choosing an arbitrary row.
    city_values = cohort_work["store_city"].fillna("").astype(str).str.strip()
    city_values = city_values[city_values.ne("")]
    city_lists = cohort_work.loc[city_values.index].assign(_city=city_values).groupby("store_name")["_city"].agg(
        lambda values: sorted(set(values))
    )
    city_by_store = city_lists.map(lambda values: values[0] if len(values) == 1 else None)
    stores["city_tier"] = stores["store_name"].map(city_by_store).map(
        lambda city: classify_city(city, aggregate=True) if city else UNKNOWN_TIER
    )

    # Dealer type: use the same latest unambiguous store_name -> Dealer Code
    # identity bridge as the active-store structure operator.
    bridge, ambiguous_names = _latest_identity_map(leads, as_of_day)
    ambiguous_set = set(ambiguous_names)
    master = store_info.copy()
    if "Store Create Status Desc" in master.columns:
        master = master[master["Store Create Status Desc"].astype(str).str.strip().ne("全部")]
    master["_code"] = master["Dealer Code"].astype(str).str.strip().str.upper()
    master["_type"] = master["Dealer_type"].astype(str).str.strip().replace("", "未知")
    master = master[master["_code"].ne("")]
    type_sets = master.groupby("_code")["_type"].agg(lambda values: sorted(set(values)))
    type_by_code = type_sets.map(lambda values: values[0] if len(values) == 1 else "未知").to_dict()

    def _dealer_type(store_name: object) -> str:
        code = bridge.get(str(store_name).strip())
        return type_by_code.get(code, "未知") if code else "未知"

    stores["dealer_type"] = stores["store_name"].map(_dealer_type)
    stores["_bridge_ambiguous"] = stores["store_name"].map(lambda name: str(name).strip() in ambiguous_set)

    # Build one row per observed (store, horizon). A store that has not yet
    # reached a horizon is omitted, never counted as zero at that horizon.
    eligibility = {
        h: stores["store_name"][(as_of_day - stores["opening_date"]).dt.days.ge(h)].tolist()
        for h in horizon_list
    }
    observation_frames: list[pd.DataFrame] = []
    lock_base = cohort_work.loc[cohort_work["_lock"].notna(), ["store_name", "order_number", "_lock"]].copy()
    lock_base = lock_base.merge(stores[["store_name", "opening_date"]], on="store_name", how="inner")
    lock_base["_offset"] = (lock_base["_lock"].dt.normalize() - lock_base["opening_date"]).dt.days
    for h in horizon_list:
        names = eligibility[h]
        if not names:
            continue
        counts = (
            lock_base[lock_base["store_name"].isin(names) & lock_base["_offset"].between(0, h)]
            .groupby("store_name")["order_number"].nunique()
        )
        frame = stores[stores["store_name"].isin(names)].copy()
        frame["horizon_days"] = h
        frame["cumulative_locks"] = frame["store_name"].map(counts).fillna(0).astype(int)
        observation_frames.append(frame)
    observed = pd.concat(observation_frames, ignore_index=True) if observation_frames else pd.DataFrame()

    def _sorted_rows(rows: list[dict[str, Any]], extra_keys: tuple[str, ...] = ()) -> list[dict[str, Any]]:
        # Stable business ordering: batch, horizon, then configured category.
        def batch_key(value: str) -> tuple[int, int]:
            if "Q" in value:
                y, q = value.split("Q", 1)
                return int(y), int(q)
            if "-" in value:
                y, m = value.split("-", 1)
                return int(y), int(m)
            return int(value), 0

        def row_key(row: dict[str, Any]) -> tuple[Any, ...]:
            parts: list[Any] = [batch_key(str(row["opening_batch"])), int(row["horizon_days"])]
            for key in extra_keys:
                value = row.get(key, "")
                order = CITY_TIER_ORDER if key == "city_tier" else DEALER_TYPE_ORDER if key == "dealer_type" else ()
                parts.append(order.index(value) if value in order else len(order))
            return tuple(parts)

        return sorted(rows, key=row_key)

    summary_rows = _sorted_rows(_aggregate(observed, ["opening_batch", "opening_year", "horizon_days"]))
    city_rows = _sorted_rows(
        _aggregate(observed, ["opening_batch", "opening_year", "city_tier", "horizon_days"]),
        ("city_tier",),
    )
    type_rows = _sorted_rows(
        _aggregate(observed, ["opening_batch", "opening_year", "dealer_type", "horizon_days"]),
        ("dealer_type",),
    )

    cohorts: list[dict[str, Any]] = []
    for (batch, year), group in stores.groupby(["opening_batch", "opening_year"], sort=True):
        cohorts.append({
            "opening_batch": batch,
            "opening_year": int(year),
            "store_count": int(len(group)),
            "eligible_stores_by_horizon": {str(h): int((as_of_day - group["opening_date"]).dt.days.ge(h).sum()) for h in horizon_list},
            "dealer_type_unknown_stores": int(group["dealer_type"].eq("未知").sum()),
            "city_tier_unknown_stores": int(group["city_tier"].eq(UNKNOWN_TIER).sum()),
            "dealer_type_counts": {str(k): int(v) for k, v in group["dealer_type"].value_counts().items()},
            "city_tier_counts": {str(k): int(v) for k, v in group["city_tier"].value_counts().items()},
        })

    return {
        "type": "new_store_ramp",
        "error": None,
        "as_of": as_of_day.date().isoformat(),
        "horizons_days": horizon_list,
        "opening_years": sorted(int(y) for y in stores["opening_year"].unique()),
        "batch_granularity": batch_granularity,
        "population_count": int(len(stores)),
        "population_deduplication": "unique raw order_data.store_name, opening date = earliest store_create_date",
        "city_field": "store_city",
        "city_tier_standard": CITY_TIER_STANDARD,
        "city_tier_granularity": "report",
        "dealer_type_field": "Dealer_type",
        "dealer_type_bridge": "store_daily_leads 最新无歧义 门店代码 -> store_info.Dealer Code；未匹配/歧义归未知",
        "dealer_type_coverage": round(float(stores["dealer_type"].ne("未知").mean()), 4),
        "cohorts": cohorts,
        "summary_rows": summary_rows,
        "city_tier_rows": city_rows,
        "dealer_type_rows": type_rows,
        "data_source": ["order_data", "store_daily_leads", "store_info"],
        "warnings": [
            "未满观察期的门店在对应 horizon 不出现，不补零。",
            "门店业态和城市分组中未匹配或冲突值保留为“未知”，仍计入 eligible_stores。",
            "门店粒度是订单侧原始 store_name；未做物理门店去重，名称别名/换铺可能形成独立门店记录。",
        ],
    }
