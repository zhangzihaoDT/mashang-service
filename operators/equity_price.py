"""Price baseline, MSRP and equity adjustments for ATP reporting."""
from __future__ import annotations

import pandas as pd


# ── 权益价基准：上市期 TVD（锁定口径）────────────────────────────────────────
# 策略（2026-11 固定）：
#   TVD 随车型上市时间单调增长，MSRP 恒定 ⇒ 权益价应锚定「上市期」的 TVD，而非当期 TVD。
#   1) 上市后 EQUITY_WINDOW_DAYS 天内订单 ≥ EQUITY_MIN_N 单 → 用该窗口中位数（method=launch，精确）
#   2) 否则首月订单 ≥ EQUITY_MIN_N → 用首月中位数（method=first_month，精确）
#   3) 否则 → 用「月内中位数的历史最小值」（method=fallback，近似；上市期数据缺失）
#   MSRP 取产品内众数（MSRP 本应恒定；出现多个值说明上游产品名粒度不足，会在 warnings 中告警）
#   权益价 = MSRP(众数) − TVD基准；折扣率 = 1 − 开票价 / (权益价 + 选装挂牌)
EQUITY_WINDOW_DAYS = 60
EQUITY_MIN_N = 30
EQUITY_MIN_MONTH_N = 10


def build_equity_baseline(
    price_df: pd.DataFrame | None,
    gen_by_order: "pd.Series | None" = None,
    bdef: dict | None = None,
) -> dict:
    """按产品计算上市期 TVD 基准与 MSRP 众数，返回
    {product: {"tvd_base", "method", "msrp", "msrp_variants"}}。

    gen_by_order：order_number → 代际（series_group_logic），用于反查上市日。
    bdef：business_definition，上市日取 time_periods.{gen}.end（禁止从数据推断）。
    msrp_variants > 1 表示同一产品名下存在多个 MSRP（多个 SKU 共用产品名），调用方应告警。
    """
    if price_df is None or price_df.empty or "product" not in price_df.columns:
        return {}
    d = price_df.dropna(subset=["product"]).copy()
    # 基准只用「用户车」订单：试驾车/大客户等 TVD 常为 0，会污染基准
    if "order_type" in d.columns:
        d = d[d["order_type"].fillna("").astype(str) == "用户车"]
    if d.empty:
        return {}

    # 上市日：order → 代际 → time_periods[gen].end
    launch_by_order = pd.Series(dtype="datetime64[ns]")
    if gen_by_order is not None and bdef:
        tp = bdef.get("time_periods", {}) or {}
        launch_map = {k: pd.Timestamp(v["end"]) for k, v in tp.items()
                      if isinstance(v, dict) and v.get("end")}
        gen = gen_by_order.reindex(d.index)
        launch_by_order = gen.map(launch_map)
    d["_launch"] = launch_by_order

    out: dict = {}
    for prod, g in d.groupby("product"):
        tv = g["total_vehicle_discount"].dropna()
        if tv.empty:
            continue
        launch = g["_launch"].dropna()
        tvd_base, method = None, "fallback"

        if not launch.empty and g["invoice_time"].notna().any():
            l = launch.iloc[0]
            win = g[(g["invoice_time"] >= l) &
                    (g["invoice_time"] < l + pd.Timedelta(days=EQUITY_WINDOW_DAYS))]["total_vehicle_discount"].dropna()
            if len(win) >= EQUITY_MIN_N:
                tvd_base, method = float(win.median()), "launch"
            else:
                it = g["invoice_time"].dropna()
                if not it.empty:
                    first_m = it.min().to_period("M")
                    # 用 g 自身列构造掩码，避免子集 Series 索引错位
                    fm = g.loc[g["invoice_time"].dt.to_period("M") == first_m,
                               "total_vehicle_discount"].dropna()
                else:
                    fm = pd.Series(dtype=float)
                if len(fm) >= EQUITY_MIN_N:
                    tvd_base, method = float(fm.median()), "first_month"

        if tvd_base is None:
            # 回退：只用月样本 ≥ EQUITY_MIN_MONTH_N 的「月内中位」取最小，避免小样本月把基准拉成 0
            mono = g.groupby(g["invoice_time"].dt.to_period("M"))["total_vehicle_discount"]
            agg = mono.agg(["median", "size"])
            agg = agg[agg["size"] >= EQUITY_MIN_MONTH_N]
            if agg.empty:
                tvd_base = float(tv.quantile(0.05))
            else:
                tvd_base = float(agg["median"].min())
            method = "fallback"

        out[str(prod)] = {
            "tvd_base": tvd_base,
            "method": method,
            # MSRP 取产品内众数：MSRP 本应恒定，多值说明产品名粒度不足
            "msrp": _product_msrp(g["vehicle_price"]),
            "msrp_variants": int(g["vehicle_price"].dropna().nunique()),
        }
    return out


def _product_msrp(s: pd.Series) -> float | None:
    """产品内 MSRP 众数（并列时取较小值，保持稳定）；全空返回 None。"""
    v = s.dropna()
    if v.empty:
        return None
    vc = v.value_counts()
    top = vc[vc == vc.max()].index
    return float(min(top))


def attach_equity_price(price_df: pd.DataFrame | None, baseline: dict) -> pd.DataFrame | None:
    """把产品级 MSRP / TVD 基准接到订单上，计算权益价、应然价与折扣率。

    msrp           = 产品内 MSRP 众数（产品级常量，保证同一产品口径一致）
    equity_price   = msrp − tvd_base（产品级常量，上市期权益车价）
    expected_price = equity_price + option_price（应然价：权益车价 + 全部选装挂牌）
    discount_rate  = 1 − invoice_amount / expected_price

    折扣率用「应然价」作分母：分子分母都含选装，量纲一致，不会把赠送选装误当让利。
    """
    if price_df is None or price_df.empty or not baseline:
        return None
    base_map = {k: v["tvd_base"] for k, v in baseline.items()}
    fb_map = {k: (v["method"] == "fallback") for k, v in baseline.items()}
    msrp_map = {k: v.get("msrp") for k, v in baseline.items()}
    out = price_df.copy()
    out["tvd_base"] = out["product"].map(base_map)
    out["_is_fallback"] = out["product"].map(fb_map).fillna(True).astype(bool)
    # 产品级众数 MSRP（缺失时退回订单级 vehicle_price）
    out["msrp"] = out["product"].map(msrp_map)
    out["msrp"] = out["msrp"].where(out["msrp"].notna(), out["vehicle_price"])
    out["equity_price"] = out["msrp"] - out["tvd_base"]
    # 应然价 = 权益车价 + 选装挂牌
    out["expected_price"] = out["equity_price"] + out["option_price"].fillna(0)
    safe_exp = out["expected_price"].where(out["expected_price"].abs() > 1)
    out["discount_rate"] = (1 - out["invoice_amount"] / safe_exp).where(safe_exp.notna())
    return out


def _discount_for_segment(
    price_df: pd.DataFrame | None,
    seg_df: pd.DataFrame,
    start: str,
    end_excl: str,
) -> dict:
    """计算分组的 MSRP 均价、权益价均价、应然价均价、折扣率与基准可信度。

    订单口径与 run_atp_operator 完全一致：用户车 + 已锁单 + invoice_upload_time 落在窗口内。
    返回 dict（无数据时各标量为 None、n=0）：
      msrp      = Σvehicle_price / n
      equity    = Σ(vehicle_price − tvd_base) / n
      expected  = Σ(equity_price + option_price) / n
      rate      = 1 − Σinvoice_amount / Σexpected_price（金额加权）
      n         参与样本数
      fallback_share  近似基准（上市期数据缺失）订单占比
    """
    empty = {"msrp": None, "equity": None, "expected": None,
             "rate": None, "n": 0, "fallback_share": 0.0}
    if price_df is None or seg_df is None or seg_df.empty:
        return empty
    d = seg_df
    if "order_type" in d.columns:
        d = d[d["order_type"].fillna("Unknown").astype(str) == "用户车"]
    if "invoice_upload_time" not in d.columns or "lock_time" not in d.columns:
        return empty
    iu = pd.to_datetime(d["invoice_upload_time"], errors="coerce")
    st, en = pd.to_datetime(start, errors="coerce"), pd.to_datetime(end_excl, errors="coerce")
    d = d[d["lock_time"].notna() & (iu >= st) & (iu < en)]
    if d.empty:
        return empty

    ids = d["order_number"].astype(str)
    hit = ids[ids.isin(price_df.index)]
    if hit.empty:
        return empty
    sub = price_df.loc[hit.unique()]
    valid = sub[sub["discount_rate"].notna()]
    if valid.empty:
        return empty

    n = len(valid)
    # MSRP 用产品级众数（与权益价同源），避免同产品混多档导致非整数均值
    total_vp = float(valid["msrp"].sum()) if "msrp" in valid.columns else float(valid["vehicle_price"].sum())
    total_eq = float(valid["equity_price"].sum())
    total_exp = float(valid["expected_price"].sum())
    total_inv = float(valid["invoice_amount"].sum())
    # 该分组中「近似基准」订单占比（上市期价格数据缺失 → 退回月内中位最小值）
    fb_share = float(valid["_is_fallback"].mean()) if "_is_fallback" in valid.columns else 0.0
    return {
        "msrp": total_vp / n,
        "equity": total_eq / n,
        "expected": total_exp / n,
        "rate": (1 - total_inv / total_exp) if total_exp else None,
        "n": int(n),
        "fallback_share": fb_share,
    }
