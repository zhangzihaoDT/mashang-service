"""单代际上市复盘。仅输出汇总，输入为同一次读取的生产表和业务定义。"""
from collections import Counter

import pandas as pd

from operators import launch_review as review
from operators.age_cohort import run_age_cohort_operator
from operators.city_tier import run_city_tier_distribution_operator
from knowledge.rules.config_semantics import get_series_semantics
from knowledge.rules.sales_phase import model_series_of
from operators.orders import filters, launch, presale_funnel
from operators.orders.order_config_mix import scoped_config_mix
from operators.orders.product_names import classify_product_names
from operators.series_group_logic import apply_series_group_logic

LOCK_COVERAGE_GRACE = pd.Timedelta(minutes=30)


class ReviewError(ValueError):
    """可向调用方展示的汇总校验错误，不含生产明细。"""


def _repeat(retail, mapping, opened, end, generation):
    history = retail.merge(mapping[["order_number", "lead_phone_md5", "buyer_one_id"]],
                           on="order_number", how="left", validate="1:1")
    out = review.returning_buyer_rate(history, opened, end, generation=generation)
    return {k: out[k] for k in ("version", "summary", "report", "checks")}


def _duration(frame, op):
    result = op(frame)
    days = result.pop("days_by_order")
    if op is review.lead_to_lock:
        edges = [0, 1, 3, 7, 14, 30, 90]
        bins = pd.cut(list(days.values()), edges + [float("inf")], right=False)
        result["histogram"] = {"lower_days": edges, "counts": bins.value_counts().tolist()}
    return result


def _configuration(target, config, semantics, family, generation):
    """按属性编码归并，每个维度独立计算已知样本占比和排名。"""
    specs = {**get_series_semantics(semantics, family), **get_series_semantics(semantics, generation)}
    dimensions = {}
    for name, code in config[["Attribute", "attribute_code"]].drop_duplicates().itertuples(index=False, name=None):
        if pd.isna(name) or specs.get(name, {}).get("semantic") == "noise":
            continue
        key = f"config:{code}" if pd.notna(code) else name
        dimensions.setdefault(key, name)

    rates, rankings, gaps = [], [], []
    for key, name in sorted(dimensions.items()):
        if not key.startswith("config:") and config.loc[config.Attribute.eq(name), "attribute_code"].notna().any():
            continue  # _attribute_rows 已将无歧义的历史别名并入编码
        result = scoped_config_mix(target, config, key, semantics)
        category = specs.get(name, {}).get("category")
        dimension = "选装包" if category == "选装包" or name == "已选" else name
        result.update(dimension=dimension, attribute=name)
        groups = result["groups"]
        if result["known_orders"] < len(target):
            gaps.append(dimension)
        if groups and all(row["value"] in {"含", "不含"} for row in groups):
            result["included_rate"] = next((row["share_of_known"] for row in groups
                                             if row["value"] == "含"), 0.0)
        rates.append(result)
        rankings.append({"dimension": dimension, "attribute_code": result["attribute_code"],
                         "rows": [dict(rank=i, **row) for i, row in enumerate(groups, 1)]})

    if not rates:
        return None, None, "目标锁单无可分析配置维度"
    reason = "缺失或冲突维度：" + "、".join(gaps) if gaps else None
    return rates, rankings, reason


def compute(frames, definition, generation, day):
    period = definition["time_periods"][generation]
    listing = pd.Timestamp(period["end"])
    end = day + pd.Timedelta(days=1)
    cutoff = end - pd.Timedelta(seconds=1)
    raw = frames["order_data"]
    if raw.order_number.isna().any() or raw.order_number.duplicated().any():
        raise ReviewError("订单号缺失或重复，无法确认订单粒度")
    last_lock_time = raw.lock_time.max()
    if pd.isna(last_lock_time) or last_lock_time < end - LOCK_COVERAGE_GRACE:
        raise ReviewError("锁单数据未覆盖完整观察日")
    orders = apply_series_group_logic(raw.copy(), definition)
    retail_orders = orders.loc[orders.order_type.eq("用户车")]
    retail = filters.filter_test_orders(retail_orders, definition)
    info = launch.compute(retail_orders, definition, day, generation, include_checks=True)
    opened = pd.Timestamp(info["launch_open_at"])
    if pd.isna(opened) or opened >= end or info["launch_open_source"] != "first_qualifying_lock":
        raise ReviewError("截至观察日无可确认的上市开放时刻")
    target = retail.loc[retail.series_group_logic.eq(generation) &
                        retail.lock_time.between(opened, cutoff)].copy()
    n = len(target)
    if not n or n != info["cumulative_user_car_lock_count"]:
        raise ReviewError("用户车锁单为空或与上市算子不一致")

    modules = {key: {} for key in ("launch", "product", "conversion", "channel", "delivery")}
    warnings = []

    def add(module, key, data, reason=None):
        status = "FAIL" if data is None else "PARTIAL" if reason else "PASS"
        modules[module][key] = {"status": status, "data": data, "reason": reason}
        if reason:
            warnings.append(f"{key}: {reason}")

    def optional(fn):
        try:
            return fn()
        except (KeyError, ValueError, TypeError):
            return None

    funnel = optional(lambda: presale_funnel.compute_funnel(
        orders, definition, generation, day, False, include_launch_day=True, retail_conversion=True))
    add("launch", "presale", funnel, None if funnel else "未配置有效预售窗口")
    locks = {key: info[key] for key in (
        "cumulative_lock_count", "cumulative_user_car_lock_count", "daily_lock_count",
        "cumulative_intention_conv", "cumulative_direct_lock", "test_orders_excluded")}
    add("launch", "locks", locks)
    rate = funnel["lock_total_rate"] if funnel and funnel["cohort_total"] else None
    add("launch", "presale_lock_rate", rate, "预售池为空或不可用" if rate is None else
        "用户车锁单早于小订支付，已剔除" if funnel["reversed_retail_locks"] else None)

    share = (funnel or {}).get("launch_day_intention_share")
    converted = (funnel or {}).get("launch_day_intention_locks") if share is not None else None
    gap = "预售池为空或不可用" if share is None else None
    add("launch", "launch_day_intention_share", share, gap)
    add("launch", "launch_day_intention_locks", converted,
        gap or ("锁单早于小订支付，已剔除" if funnel["launch_day_reversed_locks"] else None))

    gender = optional(lambda: review.gender_distribution(target))
    add("product", "gender", gender, "缺少车主性别字段" if not gender else "存在未知车主性别" if gender["known"] < n else None)
    repeat = optional(lambda: _repeat(retail, frames["order_phone_map"], opened, end, generation))
    if repeat and (repeat["summary"]["n"] != n or not all(repeat["checks"].values())):
        raise ReviewError("复购母集核对失败")
    add("product", "repurchase", repeat, "身份映射不可用" if not repeat else
        "身份覆盖不足" if repeat["summary"]["unknown"] or not repeat["summary"]["valid_base"] else None)
    counts = classify_product_names(target, generation, definition).product_version.value_counts()
    add("product", "versions", {"counts": counts.to_dict(), "shares": (counts / n).to_dict()},
        "存在未分类版本" if counts.get("未分类", 0) else None)
    try:
        config = frames["config_attribute"](pd.Index(target.order_number))
        if config.empty:
            rates, rankings, reason = None, None, "目标锁单未匹配配置记录"
        else:
            rates, rankings, reason = _configuration(
                target, config, frames["config_semantics"], model_series_of(definition, generation),
                generation)
    except (KeyError, OSError, ValueError):
        rates, rankings, reason = None, None, "配置表或配置语义不可用"
    add("product", "config_selection_rate", rates, reason)
    add("product", "config_preference_ranking", rankings, reason)

    for key, op in (("competitor_tp", review.core_competitor_tp),
                    ("competitor_mix", review.core_competitor_mix)):
        data = optional(lambda: op(frames["tp_mix_model_monthly"], definition, generation, as_of=day))
        missing = [row["name"] for row in data["rows"] if row["status"] != "ok"] if data else []
        add("product", key, data, "竞品映射或月度数据不可用" if not data else
            "缺少有效结果：" + "、".join(missing) if missing else None)

    dates = listing.date().isoformat(), end.date().isoformat()
    profiles = {
        "age": run_age_cohort_operator(target, "年龄分布", *dates, None, "buyer_age"),
        "city_tier": run_city_tier_distribution_operator(
            target, *dates, None, "license_city", granularity="official"
        ),
    }
    city_profile = profiles["city_tier"]
    if "rows" in city_profile:
        city_profile["display_rows"], = review.display_tier_rows(city_profile["rows"])
    for name, profile in profiles.items():
        if profile.get("error"):
            warnings.append(f"{name}: {profile['error']}")

    totals = review.period_drive_rate(frames.get("test_drive_data"), frames.get("assign_data"),
                                      listing, end, allow_partial=True)
    for key in ("leads", "drives"):
        add("conversion", key, totals[key], "缺表、日期不完整或计数异常" if totals[key] is None else None)
    drive_rate = totals["drive_rate"]
    add("conversion", "drive_rate", drive_rate, "同期数据缺失或线索为零" if drive_rate is None else None)
    if "delivery_date" in target:
        target.loc[target.delivery_date.ge(end), "delivery_date"] = pd.NaT
    for module, key, op in (("conversion", "lead_to_lock", review.lead_to_lock),
                            ("delivery", "lock_to_delivery", review.lock_to_delivery)):
        duration = optional(lambda: _duration(target, op))
        add(module, key, duration, "缺少周期字段" if not duration else "存在缺失或逆序日期" if duration["valid"] < n else None)

    cities = optional(lambda: review.active_city_coverage(retail, day))
    network = None
    if cities:
        network = {"active_store_count": cities["active_stores"], "standard": cities["standard"],
                   "city_field": "store_city", "tier_rows": cities.pop("tier_rows"),
                   "window_start": (day - pd.Timedelta(days=29)).date().isoformat(),
                   "as_of": day.date().isoformat()}
        network["display_rows"], = review.display_tier_rows(network["tier_rows"])
        cities.pop("cities")
        cities["unresolved_stores"] = len(cities["unresolved_stores"])
    network_gap = ("门店网络不可用" if not cities else
                   "存在未解析门店" if cities["unresolved_stores"] else None)
    add("channel", "active_store_count", network, network_gap)
    add("channel", "city_coverage", cities, network_gap)
    stores = optional(lambda: review.launch_store_locks(retail, generation, launch_open=opened, as_of=cutoff))
    if stores and network and stores["active_stores"] != network["active_store_count"]:
        raise ReviewError("活跃门店数与店均锁单分母不一致")
    if stores and stores["locks"] != n:
        raise ReviewError("店效锁单母集核对失败")
    rows = stores.pop("age_rows") if stores else None
    add("channel", "store_locks", stores, None if stores else "有效门店不可用")
    add("channel", "store_age", rows, "有效门店不可用" if not stores else
        "存在非有效或未归属锁单" if stores["unassigned_or_inactive_locks"] else None)
    # 同一母集的日末累计与门店城市分布，禁止输出逐单信息。
    days = pd.date_range(listing, end, inclusive="left")
    cumulative = target.lock_time.dt.normalize().value_counts().reindex(days, fill_value=0).cumsum()
    if int(cumulative.iloc[-1]) != n:
        raise ReviewError("日末累计与上市锁单不一致")
    daily = []
    for start, stop in ((listing - pd.Timedelta(days=8), listing), (listing, end)):
        drives, leads = review.daily_drive_counts(
            frames.get("test_drive_data"), frames.get("assign_data"), start, stop, allow_partial=True)
        for date in pd.date_range(start, stop, inclusive="left"):
            daily.append({"offset": (date - listing).days, "date": date.date().isoformat(),
                          "drives": (drives or {}).get(date), "leads": (leads or {}).get(date)})
    profiles["store_city"] = run_city_tier_distribution_operator(
        target, *dates, None, "store_city", granularity="official")
    if profiles["store_city"].get("error"):
        warnings.append("store_city: 门店城市锁单分布不可用")
    statuses = Counter(item["status"] for group in modules.values() for item in group.values())
    if last_lock_time < end:
        warnings.append(
            f"锁单数据最大时间为 {last_lock_time.isoformat()}，"
            f"距观察日结束少 {(end - last_lock_time).total_seconds() / 60:.1f} 分钟，"
            "在 30 分钟完整性容差内"
        )
    return {
        "window": {"listing": dates[0], "launch_open": opened.isoformat(), "end_exclusive": dates[1],
                   "conversion_scope": "全网自然日", "conversion_days": (end - listing).days,
                   "lock_observation_end": info.get("lock_cutoff")},
        "daily": daily, "cumulative_locks": cumulative.tolist(),
        "retail_locks": n, "modules": modules, "profiles": profiles,
        "summary": {key: statuses[key] for key in ("PASS", "PARTIAL", "FAIL")},
    }, warnings
