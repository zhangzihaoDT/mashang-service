"""上市复盘纯计算入口。调用方传同版快照、业务定义及零售订单，详见 docs/launch_review.md。"""
from __future__ import annotations

from collections import Counter
import math
import re

import pandas as pd

from operators.active_store import _to_day_series, get_active_store_names
from operators.city_tier import (
    CITY_TIER_STANDARD, OFFICIAL_TIER_ORDER, UNKNOWN_TIER,
    _load_city_registry, _normalize_city, classify_city,
)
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


def _competitor_month(monthly, definition, generation, as_of, aliases):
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
    matches = []
    sources = definition.get("core_competitor_tp_mix_sources", {}).get(generation, {})
    for name in names:
        source = sources.get(name, {})
        if aliases and name in aliases:
            b, m = aliases[name]
            mask = brand.eq(_key(b)) & model.eq(_key(m))
        elif source:
            mask = brand.eq(_key(source["brand"])) & model.eq(_key(source["model"]))
        else:
            mask = model.eq(_key(name)) | ((brand + model).eq(_key(name)) & model.ne(""))
        if "fuel_type" in source:
            if "fuel_type" not in data:
                matches.append((name, data.iloc[:0], "missing_fuel_type"))
                continue
            mask &= data.fuel_type.eq(source["fuel_type"]).fillna(False)
        selected = data.loc[mask]
        status = "ok"
        if selected.empty:
            status = "unmatched"
        elif len(set(zip(brand[mask], model[mask]))) != 1:
            status = "ambiguous"
        matches.append((name, selected, status))
    return str(month), matches


def core_competitor_tp(monthly, definition, generation, *, as_of, aliases=None):
    """同月逐车销量加权成交价。"""
    month, matches = _competitor_month(monthly, definition, generation, as_of, aliases)
    rows = []
    for name, selected, status in matches:
        row = {"name": name, "tp_yuan": None, "status": status}
        rows.append(row)
        if status != "ok":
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
    """上市复盘按订单首次下发至锁单的实际时间差折天。"""
    if assign_field not in orders:
        raise ValueError(f"缺少线索下发时间列 {assign_field}")
    return _duration(orders, assign_field, "lock_time")


def lock_to_delivery(orders, *, timestamp_field=None):
    """默认按实际交付日期计算自然日差。存在精确交付时刻时显式传字段名。"""
    return _duration(orders, "lock_time", timestamp_field or "delivery_date",
                     calendar=timestamp_field is None)


def display_tier_rows(*groups):
    """输入各期完整城市分级行。仅在每期未知数均明确为零时隐藏未知行。"""
    hide = all(any(row["tier"] == UNKNOWN_TIER and row["count"] == 0 for row in rows)
               for rows in groups)
    return tuple([row for row in rows if not hide or row["tier"] != UNKNOWN_TIER]
                 for rows in groups)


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
    tiers = Counter()
    cities = set()
    unresolved = []
    for name, group in window.groupby("store_name", observed=True):
        values = {_normalize_city(c) for c in group.store_city.dropna() if str(c).strip()}
        if len(values) == 1 and None not in values:
            cities.update(values)
            tiers[classify_city(next(iter(values)))] += 1
        else:
            unresolved.append(str(name))
            tiers[UNKNOWN_TIER] += 1
    tier_rows = [{"tier": tier, "count": tiers[tier], "share": tiers[tier] / len(active)}
                 for tier in (*OFFICIAL_TIER_ORDER, UNKNOWN_TIER)]
    if sum(row["count"] for row in tier_rows) != len(active):
        raise ValueError("门店分级合计与有效门店数不一致")
    total = len(_load_city_registry()[0])
    return {"standard": CITY_TIER_STANDARD, "active_stores": len(active),
            "tier_rows": tier_rows, "unresolved_stores": unresolved, "cities": sorted(cities),
            "covered": len(cities) or None, "total": total, "coverage": len(cities) / total if cities else None}


def gender_distribution(orders, *, field="owner_gender"):
    """传目标锁单群体，按单计数，男女占比仅以已知性别为分母，未知单列。"""
    if field not in ("order_gender", "owner_gender"):
        raise ValueError("请选择购车人或车主性别")
    rows = _unique_orders(orders, [field])
    labels = rows[field].astype("string").str.strip().str.lower().map(
        {"男": "男", "男性": "男", "m": "男", "male": "男",
         "女": "女", "女性": "女", "f": "女", "female": "女"}
    ).fillna("未知")
    counts = labels.value_counts().reindex(["男", "女", "未知"], fill_value=0).to_dict()
    known = counts["男"] + counts["女"]
    shares = {k: counts[k] / known if known else None for k in ("男", "女")}
    shares["未知"] = None
    return {"field": field, "total": len(rows), "known": known, "counts": counts,
            "shares": shares, "unknown_rate": counts["未知"] / len(rows) if len(rows) else None}


def returning_buyer_rate(history, start, end, *, generation=None):
    """传全量已关联身份的零售订单，历史跨代际，目标锁单限定 [start, end)。"""
    fields = ["lock_time", "delivery_date", "invoice_upload_time", "lead_phone_md5",
              "buyer_one_id", "owner_identity_no"]
    if generation is not None:
        fields.append("series_group_logic")
    return run_repurchase_operator(_unique_orders(history, fields), start, end, series=generation, exact_window=True)


def core_competitor_mix(monthly, definition, generation, *, as_of, aliases=None):
    """按 sub_model 汇总各车版本份额，同月按销量排名横向比较。"""
    month, matches = _competitor_month(monthly, definition, generation, as_of, aliases)
    rows = []
    for name, selected, status in matches:
        row = {"name": name, "status": status, "sales": None, "versions": []}
        rows.append(row)
        if status != "ok":
            continue
        sales = pd.to_numeric(selected.sales, errors="coerce").astype(float)
        if not sales.map(math.isfinite).all() or sales.lt(0).any():
            row["status"] = "invalid_sales"
            continue
        total = float(sales.sum())
        row["sales"] = total
        if not total:
            row["status"] = "no_sales"
            continue
        labels = selected.sub_model.astype("string").str.strip().replace("", pd.NA).fillna("未知")
        counts = sales.groupby(labels, sort=True).sum().sort_values(ascending=False, kind="stable")
        row["versions"] = [
            {"sub_model": label, "sales": float(count), "share": float(count / total)}
            for label, count in counts.items()
        ]
    comparison = []
    for i in range(max(len(row["versions"]) for row in rows)):
        comparison.append({
            "rank": i + 1,
            "models": {r["name"]: r["versions"][i] if i < len(r["versions"]) else None
                       for r in rows},
        })
    return {"generation": generation, "month": month, "rows": rows, "comparison": comparison}


def _period_counts(df, date_col, count_col, days):
    raw = df[date_col].astype("string").str.strip()
    dates = pd.to_datetime(raw.str.replace("年", "-").str.replace("月", "-").str.replace("日", ""),
                           format="mixed", errors="raise").dt.normalize()
    mask = dates.isin(days)
    if dates.isna().any() or dates[mask].duplicated().any() or mask.sum() != len(days):
        raise ValueError(f"{date_col} 日期缺失或重复，须覆盖整个统计期")
    values = df.loc[mask, count_col].astype("string").str.replace(r"[,，]", "", regex=True)
    counts = pd.to_numeric(values, errors="coerce").astype(float)
    if not counts.map(math.isfinite).all() or counts.lt(0).any() or counts.mod(1).ne(0).any():
        raise ValueError(f"{count_col} 有缺失或非法数量")
    return dict(zip(dates[mask], map(int, counts)))


def drive_total_field(drives, drive_field=None):
    if drive_field is None:
        fields = [c for c in ("试驾量", "试驾数", "试驾次数") if c in drives]
        if len(fields) != 1:
            raise ValueError("请指定试驾表总量列 drive_field")
        drive_field = fields[0]
    if drive_field == "下发线索当日试驾数":
        raise ValueError("请使用独立试驾表的统计期试驾量")
    return drive_field


def daily_drive_counts(drives, assignments, start, end, *, drive_field=None, allow_partial=False):
    """两个独立日汇总表在 [start, end) 各自校验。"""
    days = pd.date_range(pd.Timestamp(start).normalize(), pd.Timestamp(end).normalize(),
                         inclusive="left")
    if days.empty or pd.Timestamp(start).normalize() >= pd.Timestamp(end).normalize():
        raise ValueError("统计期结束日须晚于开始日")
    def total(table, date, field=None):
        try:
            if table is None:
                raise ValueError("缺少日汇总表")
            return _period_counts(table, date, field or drive_total_field(table, drive_field), days)
        except (KeyError, ValueError):
            if not allow_partial:
                raise
            return None

    count = total(drives, "create_date 年/月/日")
    leads = total(assignments, "Assign Time 年/月/日", "下发线索数")
    return count, leads


def period_drive_rate(drives, assignments, start, end, *, drive_field=None, allow_partial=False):
    """两个独立日汇总表在 [start, end) 各自求和。"""
    daily, assigned = daily_drive_counts(drives, assignments, start, end,
                                         drive_field=drive_field, allow_partial=allow_partial)
    count = sum(daily.values()) if daily is not None else None
    leads = sum(assigned.values()) if assigned is not None else None
    return {"drives": count, "leads": leads, "drive_rate": count / leads if leads and count is not None else None}


def launch_store_locks(all_orders, generation, *, launch_open, as_of):
    """新老门店分析，按观察日开业天数分组统计目标车型累计锁单和店效。时刻含首尾。"""
    start, end = pd.Timestamp(launch_open), pd.Timestamp(as_of)
    if pd.isna(start) or pd.isna(end) or start > end or not generation:
        raise ValueError("请指定有效代际、上市开放时刻与观察时刻")
    day = end.normalize()
    dates = _to_day_series(all_orders)
    source = all_orders.loc[dates.le(day)]
    active = get_active_store_names(source, day)
    if active.empty:
        raise ValueError("未取得全网有效门店母集")
    opened = pd.to_datetime(source.store_create_date, errors="coerce").groupby(
        source.store_name, observed=True
    ).min().reindex(active).dt.normalize()
    ages = (day - opened).dt.days
    times = pd.to_datetime(all_orders.lock_time, errors="raise", format="mixed")
    target = all_orders.series_group_logic.eq(generation) & times.between(start, end)
    locks = _unique_orders(all_orders.loc[target], ["store_name", "lock_time"])
    counts = locks.store_name.value_counts().reindex(active, fill_value=0)
    active_total = int(counts.sum())
    rows = []
    for label, lower, upper in (("0–30", 0, 30), ("31–60", 31, 60),
                                ("61–90", 61, 90), ("91–365", 91, 365),
                                ("366+", 366, None)):
        mask = ages.ge(lower) if upper is None else ages.between(lower, upper)
        stores = int(mask.sum())
        n = int(counts[mask].sum())
        rows.append({"age_days": label, "stores": stores, "store_share": stores / len(active),
                     "locks": n, "lock_share": n / active_total if active_total else None,
                     "locks_per_store": n / stores if stores else None})
    if (sum(row["stores"] for row in rows) != len(active)
            or sum(row["locks"] for row in rows) != active_total):
        raise ValueError("店龄分档与有效门店数或锁单数不一致")
    return {"generation": generation, "active_stores": len(active), "locks": len(locks),
            "locks_per_store": len(locks) / len(active), "active_store_locks": active_total, "zero_lock_stores": int(counts.eq(0).sum()),
            "unassigned_or_inactive_locks": len(locks) - active_total, "age_rows": rows}
