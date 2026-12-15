"""Point-in-time backlog, domestic inventory, leads and sales coverage."""
import numpy as np
import pandas as pd

from operators.dealer_unsold_inventory import compute as compute_inventory
from operators.effective_locked_orders import (
    build_outcome_frame, estimate_curve_global, estimate_curve_by_series, predict_p,
)
from operators.orders.owner import is_corporate_owner
LEAD_WINDOW_DAYS = 30
OVERSEAS = {"上汽国际", "海外"}
SERIES_MAP = {"LSJEL": "LS8", "LSJEH": "LS9", "LSJWL": "LS7",
              "LSJWR": "LS6", "LSJWT": "L6", "LSJE3": "L7"}
SERIES_ORDER = ["LS6", "LS8", "LS9", "L6", "LS7", "L7"]
TRAIN_WINDOW = 365
MATURITY = 120
SHRINKAGE = 30.0


def compute_pit_backlog(odf: pd.DataFrame, as_of: pd.Timestamp,
                        pool_window: str = "rolling", model: str = "series",
                        series: str | None = None) -> dict | None:
    """point-in-time Backlog 重建（任意观察日，非当前状态）。

    池子成员按 as-of 判定：开票/退订时间为空或晚于观察日的订单仍计入当时池子。
    PIT ELOE 逐单重建：已知最终开票→1、已退订→0、仍悬置→模型概率（Age-only / Age×Series）。
    训练曲线只用观察日之前的锁单（out-of-sample），避免 look-ahead。
    """
    as_of = pd.Timestamp(as_of).normalize()
    obs_end = as_of + pd.Timedelta(days=1)

    if series:
        odf = odf[odf["series"] == series]

    train_start = max(as_of - pd.Timedelta(days=TRAIN_WINDOW), odf["lock_time"].min())
    train_end = min(as_of - pd.Timedelta(days=MATURITY), as_of)
    if train_end <= train_start:
        return None
    train = build_outcome_frame(odf, train_start, train_end)
    if len(train) < 500:
        return None
    global_curve = estimate_curve_global(train, MATURITY)
    series_curves = (estimate_curve_by_series(train, MATURITY, SHRINKAGE)
                     if model == "series" else None)

    if pool_window == "rolling":
        current_start = as_of - pd.Timedelta(days=365)
    else:
        current_start = pd.Timestamp(year=as_of.year, month=1, day=1)

    mask = (odf["lock_time"].notna()
            & (odf["invoice_upload_time"].isna() | (odf["invoice_upload_time"] >= obs_end))
            & (odf["apply_refund_time"].isna() | (odf["apply_refund_time"] >= obs_end))
            & (odf["actual_refund_time"].isna() | (odf["actual_refund_time"] >= obs_end))
            & (odf["lock_time"] >= current_start)
            & (odf["lock_time"] < obs_end))
    pool = odf[mask].copy()
    if pool.empty:
        return None
    pool["age"] = (as_of - pool["lock_time"]).dt.days.clip(lower=1)
    pool["p_model"] = [predict_p(int(a), s, global_curve, series_curves, MATURITY)
                       for a, s in zip(pool["age"], pool["series"])]
    final_inv = pool["invoice_upload_time"].notna().astype(int)
    final_ref = (pool["apply_refund_time"].notna()
                 | pool["actual_refund_time"].notna()).astype(int)
    pool["p"] = np.where(final_inv == 1, 1.0,
                         np.where(final_ref == 1, 0.0, pool["p_model"]))
    sub = pool.groupby("order_number", as_index=False).first()

    total = int(len(sub))
    eloe = float(sub["p"].sum())
    by_series = {}
    for s in SERIES_ORDER:
        ss = sub[sub["series"] == s]
        if ss.empty:
            continue
        eff = float(ss["p"].sum())
        by_series[s] = {
            "pending": int(len(ss)),
            "effective": round(eff, 1),
            "at_risk": round(len(ss) - eff, 1),
            "rate": round(eff / len(ss), 4),
        }
    return {
        "as_of": str(as_of.date()),
        "pool_window": pool_window,
        "model": "Age×Series" if model == "series" else "Age-only",
        "pending": total,
        "eloe": round(eloe, 1),
        "at_risk": round(total - eloe, 1),
        "rate": round(eloe / total, 4),
        "by_series": by_series,
    }


def compute_inventory_snapshot(df_inv: pd.DataFrame, odf: pd.DataFrame,
                               as_of: pd.Timestamp, series: str | None) -> dict:
    """国内 DC 在库_未开票快照：real_in_dc_time < obs_end 且未出库未开票。"""
    inv = compute_inventory(df_inv, odf)
    domestic = inv[~inv["bloc_name"].isin(OVERSEAS)].copy()
    obs_end = as_of + pd.Timedelta(days=1)
    domestic["arrival"] = pd.to_datetime(domestic["real_in_dc_time"])
    domestic["exit_event"] = domestic[["out_delivery_center_time", "order_invoice_upload_time"]].min(axis=1)
    mask = (domestic["arrival"] < obs_end) & (domestic["exit_event"].isna() | (domestic["exit_event"] >= obs_end))
    cur = domestic[mask].copy()
    cur["series"] = cur["vin"].str[:5].map(SERIES_MAP).fillna("其他")
    if series:
        cur = cur[cur["series"] == series]
    by_series = {m: int((cur["series"] == m).sum()) for m in SERIES_ORDER}
    return {"total": int(len(cur)), "by_series": by_series}


def compute_leads_metrics(assign_df: pd.DataFrame, as_of: pd.Timestamp) -> dict | None:
    """30 日日均下发线索 + 有效门店数 + 单店日均（assign_data，整体口径）。

    30 日日均下发线索 = 过去 30 日下发线索数 / 30；
    有效门店数 = 近 30 日下发门店数日均（日均接收线索的门店规模）；
    单店日均 = 30 日日均下发线索 / 有效门店数。
    """
    as_of = pd.Timestamp(as_of).normalize()
    start = as_of - pd.Timedelta(days=LEAD_WINDOW_DAYS)
    w = assign_df[(assign_df["_date"] > start) & (assign_df["_date"] <= as_of)]
    if w.empty:
        return None
    leads_sum = float(w["下发线索数"].sum())
    stores_avg = float(w["下发门店数"].mean())
    leads_avg = leads_sum / LEAD_WINDOW_DAYS
    return {
        "window_start": (start + pd.Timedelta(days=1)).strftime("%Y-%m-%d"),
        "window_end": as_of.strftime("%Y-%m-%d"),
        "days": LEAD_WINDOW_DAYS,
        "leads_30d_sum": int(round(leads_sum)),
        "leads_30d_avg": round(leads_avg, 1),
        "effective_stores_avg": round(stores_avg, 1),
        "leads_per_store_daily": round(leads_avg / stores_avg, 1) if stores_avg > 0 else None,
    }


def compute_sales_30d(odf: pd.DataFrame, as_of: pd.Timestamp,
                      series: str | None) -> dict:
    """近 30 日开票销量（零售开票剔除对公），用于库存覆盖天数分母。"""
    as_of = pd.Timestamp(as_of).normalize()
    start = as_of - pd.Timedelta(days=LEAD_WINDOW_DAYS)
    inv = odf[pd.to_datetime(odf["invoice_upload_time"]).between(start, as_of)]
    inv = inv[inv["lock_time"].notna()]
    if "owner_identity_no" in inv.columns:
        corp = inv["owner_identity_no"].apply(
            lambda x: is_corporate_owner(x) if pd.notna(x) else False)
        inv = inv[~corp]
    if series:
        inv = inv[inv["series"] == series]
    out = {m: int((inv["series"] == m).sum()) for m in SERIES_ORDER}
    out["total"] = int(len(inv))
    return out


def coverage_days(inventory: int, sales_30d: int) -> float | None:
    """库存覆盖天数 MOS = 库存数 / 近 30 日日均开票销量。"""
    if not sales_30d:
        return None
    return round(inventory * LEAD_WINDOW_DAYS / sales_30d, 1)
