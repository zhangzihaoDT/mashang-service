"""上市复盘纯计算入口。调用方传同版快照、业务定义及零售订单，详见 docs/launch_review.md。"""
from __future__ import annotations

import math
import re

import pandas as pd

from operators.active_store import _to_day_series, get_active_store_names
from operators.city_tier import CITY_TIER_STANDARD, _load_city_registry, _normalize_city
from operators.repurchase import run_repurchase_operator


def _unique_orders(df, fields):
    rows = df[["order_number", *fields]].copy()
    rows["order_number"] = rows.order_number.astype("string").str.strip()
    rows = rows.drop_duplicates()
    if rows.order_number.fillna("").eq("").any() or rows.order_number.duplicated().any():
        raise ValueError("缺少订单号或同一订单存在冲突记录")
    return rows


def _key(value):
    return re.sub(r"\s+", "", str(value)).casefold() if pd.notna(value) else ""


def core_competitor_tp(monthly, definition, generation, *, as_of, aliases=None):
    """按代际取最新版月度切片。aliases 为标准名称到 (brand, model) 的明确映射。"""
    names = definition["core_competitor_mapping"].get(generation)
    if not names:
        raise ValueError(f"未定义核心竞品: {generation}")
    months = pd.to_datetime(monthly["date_month"], errors="raise").dt.to_period("M")
    month = months[months <= pd.Period(as_of, freq="M")].max()
    if pd.isna(month):
        raise ValueError("观察月及之前无 TP&MIX 数据")
    data = monthly.loc[months.eq(month)].copy()
    brand, model = data.brand.map(_key), data.model.map(_key)
    rows = []
    for name in names:
        if aliases and name in aliases:
            b, m = aliases[name]
            mask = brand.eq(_key(b)) & model.eq(_key(m))
        else:
            mask = model.eq(_key(name)) | ((brand + model).eq(_key(name)) & model.ne(""))
        selected = data.loc[mask]
        row = {"name": name, "tp_yuan": None, "status": "unmatched"}
        rows.append(row)
        if selected.empty:
            continue
        if len(set(zip(brand[mask], model[mask]))) != 1:
            row["status"] = "ambiguous"
            continue
        sales = pd.to_numeric(selected.sales, errors="coerce").astype(float)
        tp = pd.to_numeric(selected.weighted_tp, errors="coerce").astype(float)
        positive = sales.gt(0)
        if not sales.map(math.isfinite).all() or sales.lt(0).any():
            row["status"] = "invalid_sales"
        elif not positive.any():
            row["status"] = "no_sales"
        elif not tp[positive].map(math.isfinite).all() or tp[positive].le(0).any():
            row["status"] = "incomplete_tp"
        else:
            value = (tp[positive] * sales[positive]).sum() / sales.sum()
            row.update(status="ok", tp_yuan=round(float(value), 2), sales=float(sales.sum()))
    return {"generation": generation, "month": str(month), "rows": rows}


def _duration(orders, start, end, *, calendar=False):
    rows = _unique_orders(orders, [start, end])
    a, b = [pd.to_datetime(rows[c], errors="coerce", format="mixed") for c in (start, end)]
    if calendar:
        a, b = a.dt.normalize(), b.dt.normalize()
    days = (b - a).dt.total_seconds() / 86400
    valid = days[days.ge(0)]
    return {
        "unit": "calendar_days" if calendar else "elapsed_days",
        "valid": len(valid), "missing": int(days.isna().sum()), "negative": int(days.lt(0).sum()),
        "mean_days": float(valid.mean()) if len(valid) else None,
        "median_days": float(valid.median()) if len(valid) else None,
        "days_by_order": dict(zip(rows.order_number[days.ge(0)], valid)),
    }


def lead_to_lock(orders, *, assign_field="first_assign_time"):
    """使用订单已关联的首次有效下发时间，不由渠道留资反推。"""
    return _duration(orders, assign_field, "lock_time")


def lock_to_delivery(orders, *, timestamp_field=None):
    """默认按实际交付日期计算自然日差。存在精确交付时刻时显式传字段名。"""
    return _duration(orders, "lock_time", timestamp_field or "delivery_date",
                     calendar=timestamp_field is None)


def active_city_coverage(orders, as_of):
    """全网近 30 日有效门店，按第一财经 2025 年版完整榜单去重。"""
    day = pd.Timestamp(as_of).normalize()
    dates = _to_day_series(orders)
    source = orders.loc[dates.le(day)]
    active = get_active_store_names(source, day)
    if active.empty:
        raise ValueError("未取得有效门店母集")
    window = orders.loc[dates.between(day - pd.Timedelta(days=29), day)
                        & orders.store_name.isin(active)]
    cities = set()
    unresolved = []
    for name, group in window.groupby("store_name", observed=True):
        values = {_normalize_city(c) for c in group.store_city.dropna() if str(c).strip()}
        if len(values) == 1 and None not in values:
            cities.update(values)
        else:
            unresolved.append(str(name))
    total = len(_load_city_registry()[0])
    return {"standard": CITY_TIER_STANDARD, "active_stores": len(active),
            "unresolved_stores": unresolved, "cities": sorted(cities),
            "covered": len(cities) or None, "total": total, "coverage": len(cities) / total if cities else None}


def gender_distribution(orders, *, field="order_gender"):
    """传目标锁单群体，按单计数，性别未知保留在分母。"""
    if field not in ("order_gender", "owner_gender"):
        raise ValueError("请选择购车人或车主性别")
    rows = _unique_orders(orders, [field])
    labels = rows[field].astype("string").str.strip().str.lower().map(
        {"男": "男", "男性": "男", "m": "男", "male": "男",
         "女": "女", "女性": "女", "f": "女", "female": "女"}
    ).fillna("未知")
    counts = labels.value_counts().reindex(["男", "女", "未知"], fill_value=0).to_dict()
    return {"field": field, "total": len(rows), "counts": counts,
            "shares": {k: v / len(rows) if len(rows) else None for k, v in counts.items()}}


def returning_buyer_rate(history, start, end, *, generation=None):
    """传全量已关联身份的零售订单，历史跨代际，目标锁单限定 [start, end)。"""
    fields = ["lock_time", "delivery_date", "invoice_upload_time", "lead_phone_md5",
              "buyer_one_id", "owner_identity_no"]
    if generation is not None:
        fields.append("series_group_logic")
    return run_repurchase_operator(_unique_orders(history, fields), start, end, series=generation)
