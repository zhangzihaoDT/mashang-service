"""Presale cohort computation for the active generation."""
from __future__ import annotations

import pandas as pd

from knowledge.rules.sales_phase import (
    compare_keys, open_hour, open_minute, presale_open_ended_window_days, series_label,
)
from operators.orders.filters import flag_test_orders


def compute(df: pd.DataFrame, business_def: dict, today: pd.Timestamp, generation: str) -> dict:
    time_periods: dict = business_def.get("time_periods", {})
    tp = time_periods.get(generation, {}) or {}
    start = pd.Timestamp(tp["start"]) if tp.get("start") else None
    end = pd.Timestamp(tp["end"]) if tp.get("end") else None
    open_h = open_hour(business_def, generation)
    open_m = open_minute(business_def, generation)
    label = series_label(business_def, generation)

    # 剔除测试单（总部主理店 + 假身份号）；计数按当前代际口径
    test_mask = flag_test_orders(df, business_def)
    if "series_group_logic" in df.columns:
        test_excluded = int((test_mask & df["series_group_logic"].eq(generation)).sum())
    else:
        test_excluded = int(test_mask.sum())
    if test_mask.any():
        df = df.loc[~test_mask].copy()

    # 观测截止点：数据最新时刻，封顶当日 23:59:59
    obs = today.normalize() + pd.Timedelta(hours=23, minutes=59, seconds=59)
    max_it = df["intention_payment_time"].max()
    if pd.notna(max_it):
        obs = min(obs, pd.Timestamp(max_it))

    base = df.loc[
        df["intention_payment_time"].notna(),
        [
            "order_number",
            "intention_payment_time",
            "intention_refund_time",
            "series_group_logic",
            "product_name",
            "parent_region_name",
            "buyer_identity_no",
            "store_name",
        ],
    ].copy()

    metrics = {
        "generation": generation,
        "label": label,
        "open_hour": open_h,
        "open_minute": open_m,
        "test_orders_excluded": test_excluded,
        "today": today.date().isoformat(),
        "series_start": start.date().isoformat() if start is not None else None,
        "series_end": end.date().isoformat() if end is not None else None,
        "open_ended_window_days": presale_open_ended_window_days(business_def),
        "obs": obs.isoformat(),
        "open_ts": None,
        "data_before_open": False,
        "elapsed_hours": 0,
        "elapsed_minutes": 0,
        "cum": 0,
        "today_count": 0,
        "retention": 0,
        "retention_users": 0,
        "peak_hour": None,
        "peak_count": 0,
        "next_hour_count": 0,
        "start_day_total": 0,
        "start_day_retained": 0,
        "launch_day_total": 0,
        "launch_day_retention": 0,
        "retention_by_product": [],
        "retention_by_region": [],
        "retention_no_region": 0,
        "compare": {},
        "prelaunch_compare": {},
        "days_before_launch": None,
    }

    if start is None:
        return metrics

    open_t = start + pd.Timedelta(hours=open_h, minutes=open_m)
    metrics["open_ts"] = open_t.isoformat()
    # 数据尚未更新到开放时刻（如开放当天源数据滞后）：不渲染 0 指标，改发等待提示
    metrics["data_before_open"] = bool(obs < open_t)

    current_mask = (
        base["series_group_logic"].eq(generation)
        & (base["intention_payment_time"] >= open_t)
        & (base["intention_payment_time"] <= obs)
    )

    metrics["cum"] = int(base.loc[current_mask, "order_number"].nunique())

    # 当日小订：观察当日（自然日）内新增意向金支付订单
    today_start = today.normalize()
    today_mask = (
        base["series_group_logic"].eq(generation)
        & (base["intention_payment_time"] >= max(open_t, today_start))
        & (base["intention_payment_time"] <= obs)
    )
    metrics["today_count"] = int(base.loc[today_mask, "order_number"].nunique())

    retention_slice = base.loc[
        current_mask & base["intention_refund_time"].isna(),
        ["order_number", "product_name", "parent_region_name", "buyer_identity_no", "store_name"],
    ]
    metrics["retention"] = int(retention_slice["order_number"].nunique()) if not retention_slice.empty else 0

    if not retention_slice.empty:
        order_counts_per_user = retention_slice.groupby("buyer_identity_no")["order_number"].nunique()
        metrics["retention_users"] = int((order_counts_per_user == 1).sum())

        product_counts = retention_slice.groupby("product_name")["order_number"].nunique()
        metrics["retention_by_product"] = sorted(
            [
                {
                    "product_name": p,
                    "count": int(c),
                    "share": round(c / metrics["retention"] * 100, 1),
                    "limited": "限量版" in (p or ""),
                }
                for p, c in product_counts.items()
            ],
            key=lambda x: x["count"],
            reverse=True,
        )

        region_rows = []
        for region_name, region_slice in retention_slice.groupby("parent_region_name"):
            count = int(region_slice["order_number"].nunique())
            cr5 = None
            store_counts = region_slice.dropna(subset=["store_name"]).groupby("store_name")["order_number"].nunique()
            total = float(store_counts.sum())
            if total > 0:
                cr5 = round(float(store_counts.nlargest(5).sum()) / total * 100, 1)
            region_rows.append(
                {
                    "region_name": region_name,
                    "count": count,
                    "share": round(count / metrics["retention"] * 100, 1),
                    "cr5": cr5,
                }
            )
        metrics["retention_by_region"] = sorted(region_rows, key=lambda x: x["count"], reverse=True)
        metrics["retention_no_region"] = int(
            retention_slice.loc[retention_slice["parent_region_name"].isna(), "order_number"].nunique()
        )

    day_window_end = open_t + pd.Timedelta(hours=24)
    day_slice = base.loc[
        base["series_group_logic"].eq(generation)
        & (base["intention_payment_time"] >= open_t)
        & (base["intention_payment_time"] < day_window_end),
        ["order_number", "intention_payment_time", "intention_refund_time"],
    ].copy()
    if not day_slice.empty:
        day_slice["hour"] = day_slice["intention_payment_time"].dt.hour.astype("int64")
        hourly = day_slice.groupby("hour")["order_number"].nunique().reindex(range(24), fill_value=0)
        peak_hour = int(hourly.idxmax())
        metrics["peak_hour"] = peak_hour
        metrics["peak_count"] = int(hourly.iloc[peak_hour])
        metrics["next_hour_count"] = int(hourly.iloc[peak_hour + 1]) if peak_hour < 23 else 0
        metrics["start_day_total"] = int(hourly.sum())
        # 留存口径：窗口内支付且未退（退订晚于窗口末视为留存）
        metrics["start_day_retained"] = int(
            day_slice.loc[
                day_slice["intention_refund_time"].isna()
                | (day_slice["intention_refund_time"] > day_window_end),
                "order_number",
            ].nunique()
        )

    launch_day_end = start + pd.Timedelta(days=1)
    launch_slice = base.loc[
        base["series_group_logic"].eq(generation)
        & (base["intention_payment_time"] >= open_t)
        & (base["intention_payment_time"] < launch_day_end),
        ["order_number", "intention_refund_time"],
    ]
    metrics["launch_day_total"] = int(launch_slice["order_number"].nunique())
    metrics["launch_day_retention"] = int(
        launch_slice.loc[
            launch_slice["intention_refund_time"].isna() | (launch_slice["intention_refund_time"] > launch_day_end),
            "order_number",
        ].nunique()
    )

    elapsed_hours_exact = 0.0
    if obs > open_t:
        elapsed_hours_exact = (obs - open_t).total_seconds() / 3600
        metrics["elapsed_hours"] = round(elapsed_hours_exact, 1)
        metrics["elapsed_minutes"] = round(elapsed_hours_exact * 60)

    for cmp_key in compare_keys(business_def, generation):
        cmp_tp = time_periods.get(cmp_key, {}) or {}
        if not cmp_tp.get("start"):
            metrics["compare"][cmp_key] = None
            continue
        cmp_start = pd.to_datetime(cmp_tp["start"])
        cmp_open = cmp_start + pd.Timedelta(
            hours=open_hour(business_def, cmp_key), minutes=open_minute(business_def, cmp_key)
        )
        cmp_end = cmp_open + pd.Timedelta(hours=elapsed_hours_exact)
        cmp_slice = base.loc[
            base["series_group_logic"].eq(cmp_key)
            & (base["intention_payment_time"] >= cmp_open)
            & (base["intention_payment_time"] <= cmp_end)
            & ((base["intention_refund_time"] > cmp_end) | base["intention_refund_time"].isna()),
            "order_number",
        ]
        metrics["compare"][cmp_key] = int(cmp_slice.nunique())

    # 历史上市前累计留存（上市前相同天数）：按「距上市天数」对齐。
    # days_before = 目标上市日 - 当日；历史截止日 = 历史上市日 - days_before；
    # 窗口 = [历史开放时刻, 历史截止日次日)，截至该时刻未退（退订晚于该时刻视为留存）。
    days_before = (end.normalize() - today.normalize()).days if isinstance(end, pd.Timestamp) else None
    metrics["days_before_launch"] = days_before
    for cmp_key in compare_keys(business_def, generation):
        cmp_tp = time_periods.get(cmp_key, {}) or {}
        if days_before is None or not cmp_tp.get("start") or not cmp_tp.get("end"):
            metrics["prelaunch_compare"][cmp_key] = None
            continue
        cmp_start = pd.to_datetime(cmp_tp["start"])
        cmp_cut = pd.to_datetime(cmp_tp["end"]) - pd.Timedelta(days=days_before) + pd.Timedelta(days=1)
        cmp_open = cmp_start + pd.Timedelta(
            hours=open_hour(business_def, cmp_key), minutes=open_minute(business_def, cmp_key)
        )
        if cmp_cut <= cmp_open:
            metrics["prelaunch_compare"][cmp_key] = None
            continue
        cmp_slice = base.loc[
            base["series_group_logic"].eq(cmp_key)
            & (base["intention_payment_time"] >= cmp_open)
            & (base["intention_payment_time"] < cmp_cut)
            & ((base["intention_refund_time"] > cmp_cut) | base["intention_refund_time"].isna()),
            "order_number",
        ]
        metrics["prelaunch_compare"][cmp_key] = int(cmp_slice.nunique())

    return metrics
