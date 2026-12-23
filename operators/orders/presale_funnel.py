#!/usr/bin/env python
"""预售小订转化漏斗 — 泛化处理链路（任意代际）。

固定链路（口径全部来自 knowledge/rules/business_definition.json）：
  1) 代际归属：series_group_logic（按 product_name 判定），而非 series 字段
  2) 预售窗口：按 monitor.presale_cohort_start_by_series 解析 cohort 起点；未配置时沿用官方预售开放时刻
               ~ time_periods.{gen}.end + 1 天（上市日结束，口径到当日 24:00）
  3) 小订池：intention_payment_time ∈ [开放时刻, 上市日结束)，按 order_number 去重；
              默认剔除测试单（总部主理店 + 假身份号），可选 --include-test-orders
  4) 漏斗：退订 = intention_refund_time 非空；留存 = 未退意向金；
           转大定 = deposit_payment_time 非空；锁单 = lock_time 非空；
           大定退款 = deposit_refund_time 非空；纯留存 = 留存且未锁单
  5) point-in-time：以 --as-of 当日 24:00 为截止，晚于截止的退订/转化不计入
"""
from __future__ import annotations

from typing import cast

import pandas as pd

from knowledge.rules.sales_phase import (
    detect_active, model_series_of, presale_cohort_start_parts, series_label,
)
from operators.orders.filters import flag_test_orders


def resolve_default_generations(bdef: dict, today: pd.Timestamp) -> list[str]:
    active = detect_active(bdef, today, phases=("presale",))
    if active:
        return [active[0]["generation"]]
    periods = [
        (gen, tp.get("start"))
        for gen, tp in (bdef.get("time_periods") or {}).items()
        if (tp or {}).get("start")
    ]
    periods.sort(key=lambda item: item[1], reverse=True)
    return [periods[0][0]] if periods else []


def resolve_window(bdef: dict, generation: str) -> tuple[pd.Timestamp, pd.Timestamp]:
    tp = (bdef.get("time_periods") or {}).get(generation) or {}
    start, end = tp.get("start"), tp.get("end")
    if not start or not end:
        raise ValueError(f"business_definition.time_periods.{generation} 缺少 start/end")
    cohort_hour, cohort_minute = presale_cohort_start_parts(bdef, generation)
    open_ts = pd.Timestamp(start) + pd.Timedelta(hours=cohort_hour, minutes=cohort_minute)
    close_ts = pd.Timestamp(end) + pd.Timedelta(days=1)
    return cast(pd.Timestamp, open_ts), cast(pd.Timestamp, close_ts)


def compute_funnel(
    df: pd.DataFrame,
    bdef: dict,
    generation: str,
    as_of: pd.Timestamp,
    include_test_orders: bool,
    *, include_launch_day: bool = False, retail_conversion: bool = False,
) -> dict:
    """上市复盘传入完整订单，retail_conversion 只收紧转化分子，不预筛小订池。"""
    open_ts, close_ts = resolve_window(bdef, generation)
    cutoff = as_of.normalize() + pd.Timedelta(days=1)

    slice_df = cast(pd.DataFrame, df.loc[df["series_group_logic"].eq(generation)]).copy()
    test_mask = cast(pd.Series, flag_test_orders(slice_df, bdef))
    test_orders = int(test_mask.sum())
    if not include_test_orders:
        slice_df = slice_df.loc[~test_mask]

    pay = cast(pd.Series, slice_df["intention_payment_time"])
    cohort = cast(pd.DataFrame, slice_df.loc[pay.notna() & (pay >= open_ts) & (pay < close_ts)])
    cohort = cohort.drop_duplicates(subset=["order_number"])

    refund_ts = cast(pd.Series, cohort["intention_refund_time"])
    deposit_ts = cast(pd.Series, cohort["deposit_payment_time"])
    deposit_refund_ts = cast(pd.Series, cohort["deposit_refund_time"])
    lock_ts = cast(pd.Series, cohort["lock_time"])

    def flag(series: pd.Series) -> pd.Series:
        return (series.notna() & (series < cutoff)).fillna(False)

    refunded_mask = cast(pd.Series, flag(refund_ts))
    deposit_mask = cast(pd.Series, flag(deposit_ts))
    lock_mask = cast(pd.Series, flag(lock_ts))

    refunded = int(refunded_mask.sum())
    deposit = int(deposit_mask.sum())
    deposit_refunded = int(flag(deposit_refund_ts).sum())
    locked = int(lock_mask.sum())

    total = int(cast(pd.Series, cohort["order_number"]).nunique())

    # 互斥进度漏斗（优先级：锁单 > 转大定 > 退订 > 纯留存），四项之和 = 小订池
    locked_only = locked
    deposit_not_locked = int((deposit_mask & ~lock_mask).sum())
    refunded_not_progressed = int((refunded_mask & ~deposit_mask & ~lock_mask).sum())
    pending = int((~refunded_mask & ~deposit_mask & ~lock_mask).sum())

    def rate(num: int, den: int) -> float:
        return round(num / den, 4) if den else 0.0

    row = {
        "generation": generation,
        "label": series_label(bdef, generation),
        "model_series": model_series_of(bdef, generation),
        "presale_open": open_ts.strftime("%Y-%m-%d %H:%M"),
        "presale_close": close_ts.strftime("%Y-%m-%d"),
        "as_of_cutoff": cutoff.strftime("%Y-%m-%d"),
        "cohort_total": total,
        "locked_only": locked_only,
        "deposit_not_locked": deposit_not_locked,
        "refunded_not_progressed": refunded_not_progressed,
        "pending": pending,
        "retained_not_refunded": total - refunded,
        "refunded_total": refunded,
        "deposit_total": deposit,
        "lock_total": locked,
        "deposit_refunded_total": deposit_refunded,
        "locked_rate": rate(locked_only, total),
        "deposit_not_locked_rate": rate(deposit_not_locked, total),
        "refunded_not_progressed_rate": rate(refunded_not_progressed, total),
        "pending_rate": rate(pending, total),
        "lock_total_rate": rate(locked, total),
        "deposit_total_rate": rate(deposit, total),
        "refunded_total_rate": rate(refunded, total),
        "test_orders_excluded": 0 if include_test_orders else test_orders,
        "presale_ongoing": bool(as_of.normalize() < close_ts),
    }
    if retail_conversion:
        retail = cohort["order_type"].eq("用户车").fillna(False)
        paid = cohort["intention_payment_time"]
        eligible = lock_mask & retail & lock_ts.ge(paid)
        converted_total = int(eligible.sum())
        row.update(
            all_type_locks=locked,
            other_or_unknown_locks=int((lock_mask & ~retail).sum()),
            reversed_retail_locks=int((lock_mask & retail & lock_ts.lt(paid)).sum()),
            missing_order_type=int(cohort["order_type"].astype("string").fillna("").str.strip().eq("").sum()),
            lock_total=converted_total, locked_only=converted_total,
            lock_total_rate=converted_total / total if total else None,
            locked_rate=converted_total / total if total else None,
        )
        # 已锁但不符合转化口径的订单仍在池内，不得回流至大定、退订或待转化。
        lock_mask = lock_mask & retail
    if include_launch_day and cutoff >= close_ts:
        # 锁定上市自然日支付的小订；后续锁单随观察日推进，不能早于支付。
        launch_day = close_ts - pd.Timedelta(days=1)
        paid = cohort["intention_payment_time"]
        on_day = paid.ge(launch_day)
        converted = on_day & lock_mask & lock_ts.ge(paid)
        day_total = int(on_day.sum())
        row.update(
            launch_day_intentions=day_total,
            launch_day_intention_share=day_total / total if total else None,
            launch_day_intention_locks=int(converted.sum()),
            launch_day_same_day_locks=int((converted & lock_ts.lt(close_ts)).sum()),
            presale_locks_on_launch_day=int((lock_mask & lock_ts.ge(paid) &
                                              lock_ts.ge(launch_day) & lock_ts.lt(close_ts)).sum()),
            launch_day_reversed_locks=int((on_day & lock_mask & lock_ts.lt(paid)).sum()),
        )
        if retail_conversion:
            before = total - day_total
            before_locks = row["lock_total"] - row["launch_day_intention_locks"]
            row.update(
                prelaunch_intentions=before, prelaunch_intention_locks=before_locks,
                prelaunch_lock_rate=before_locks / before if before else None,
                launch_day_lock_rate=row["launch_day_intention_locks"] / day_total if day_total else None,
            )
    excluded = row.get("other_or_unknown_locks", 0) + row.get("reversed_retail_locks", 0)
    assert row["locked_only"] + excluded + deposit_not_locked + refunded_not_progressed + pending == total
    return row
