"""产品属性解析 —— product_name → 代际 → 版本 → 动力类型。

设计原则（knowledge/rules/business_definition.json）：

  LS8 / LS8Neo：product_name → series_group_logic（代际）
                            → product_version_logic（版本）
                            → product_version_series.power_type（动力类型）
  其他车系：    product_name → series_group_logic → model_series_mapping（车系）
                            → product_type_logic 的明确规格 token
  无命中时按 product_power_fallback 或已交付库存规则补充动力。
  座位、电池容量独立识别，不参与动力判定。

为什么不再各自猜测动力类型：
  历史实现用 product_type_logic 的「含 52/66 ⇒ 增程，否则纯电」模糊匹配，
  与 product_version_logic 的版本串两套规则并存，容易互相打架（如 93 RWD 被判成纯电
  纯属"没有 52/66"，NEO 103 Max+ 同理）。本模块让版本成为动力分类的事实来源：
  新增纯电版本只需在 product_version_series 补一行，不必再改多处 SQL/正则。

对生产口径的守护：
  product_version_series 未覆盖且未批准补充的 LS8/LS8Neo product_name 不是静默猜一个动力，
  而是返回 动力=未知 并在 warnings 中列出，避免新名字悄悄改变增程/纯电拆分。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

import pandas as pd

UNKNOWN = "未知"
NO_SEAT = "未标座位"
UNCLASSIFIED = "未分类"
KWH_NOT_CONFIRMED = "未证实"

# 由 product_version_series 管理动力的车系（版本即事实来源）
SERIES_WITH_VERSION_POWER: tuple[str, ...] = ("LS8", "LS8Neo")


def _strip_ws(value) -> str:
    return "".join(str(value).split())


def resolve_product_route_terminology(bdef: dict, token: str) -> dict | None:
    """Resolve an exact business product-route alias to generation + power filters.

    Unlike a generation alias, a route alias can narrow a lifecycle generation to
    one powertrain (for example LS6 M2/T1 both resolve to CM2, but to different
    power types). Matching is whitespace-insensitive and case-insensitive; no
    substring or prefix guessing is performed.

    Returns a copy of the configured selector, or ``None`` for an unknown token.
    Invalid or conflicting configuration raises ``ValueError``.
    """
    raw = (bdef or {}).get("product_route_terminology_mapping") or {}
    if not isinstance(raw, dict):
        raise ValueError("product_route_terminology_mapping 必须是对象")

    generations = set(((bdef or {}).get("series_group_logic") or {}).keys())
    periods = set(((bdef or {}).get("time_periods") or {}).keys())
    family_generations = (bdef or {}).get("model_series_mapping") or {}
    known_series = set(family_generations)
    valid_power_types = {"纯电", "增程"}
    index: dict[str, dict] = {}

    for alias, selector in raw.items():
        if not isinstance(selector, dict):
            raise ValueError(f"product_route_terminology_mapping.{alias} 必须是对象")
        series = selector.get("series")
        generation = selector.get("generation")
        power_type = selector.get("power_type")
        if series not in known_series:
            raise ValueError(
                f"product_route_terminology_mapping.{alias}.series 未登记: {series}"
            )
        if generation not in generations:
            raise ValueError(
                f"product_route_terminology_mapping.{alias}.generation 未登记: {generation}"
            )
        if generation not in periods:
            raise ValueError(
                f"product_route_terminology_mapping.{alias}.generation 缺 time_periods: "
                f"{generation}"
            )
        if generation not in family_generations.get(series, []):
            raise ValueError(
                f"product_route_terminology_mapping.{alias}: "
                f"{generation} 不属于车系 {series}"
            )
        if power_type not in valid_power_types:
            raise ValueError(
                f"product_route_terminology_mapping.{alias}.power_type 无效: {power_type}"
            )

        normalized = _strip_ws(alias).upper()
        if not normalized:
            raise ValueError("product_route_terminology_mapping 存在空别名")
        current = {"series": series, "generation": generation, "power_type": power_type}
        prior = index.get(normalized)
        if prior is not None:
            raise ValueError(f"产品路线别名归一化后重复: {alias} → {prior} / {current}")
        index[normalized] = current

    selector = index.get(_strip_ws(token).upper())
    return dict(selector) if selector is not None else None


def _rule_condition(rule) -> str:
    if isinstance(rule, dict):
        return str(rule.get("condition", ""))
    return str(rule)


def _rule_priority(rule, default: int = 0) -> int:
    if isinstance(rule, dict):
        try:
            return int(rule.get("priority", default))
        except (TypeError, ValueError):
            return default
    return default


def _eval_expr(product_name: pd.Series, expr: str) -> pd.Series:
    """复用 series_group_logic 的 LIKE/NOT LIKE/AND/OR/括号语义（空格不敏感）。"""
    from operators.series_group_logic import _eval_series_group_logic_expr

    return _eval_series_group_logic_expr(product_name, expr)


def _first_match(product_name: pd.Series, rules: dict, unknown: str) -> pd.Series:
    out = pd.Series([unknown] * len(product_name), index=product_name.index, dtype="object")
    ordered = sorted(rules.items(), key=lambda kv: (-_rule_priority(kv[1]), 0))
    for label, rule in ordered:
        mask = _eval_expr(product_name, _rule_condition(rule))
        if mask.any():
            out = out.where(~(mask & out.eq(unknown)), other=label)
    return out


@dataclass
class ProductAttributes:
    """解析结果（列与 df 同索引）。"""

    generation: pd.Series
    version: pd.Series
    power_type: pd.Series
    seat_count: pd.Series
    battery_kwh: pd.Series
    warnings: list[str] = field(default_factory=list)

    def to_frame(self) -> pd.DataFrame:
        return pd.DataFrame(
            {
                "series_group_logic": self.generation,
                "product_version": self.version,
                "product_type": self.power_type,
                "seat_count": self.seat_count,
                "battery_kwh": self.battery_kwh,
            }
        )


def _series_table(series_key: str, bdef: dict) -> dict:
    """版本字典按车系（model_series_mapping 的族）组织；代际组（如 LS8Neo）回退到所属车系。

    LS8 族下 LS8 / LS8Neo 两个代际组共用同一张版本表，避免同一版本在两个代际重复维护。
    """
    series_map = (bdef.get("product_version_series") or {}).get("series") or {}
    if series_key in series_map:
        return series_map[series_key] or {}
    for series_name, groups in (bdef.get("model_series_mapping") or {}).items():
        if series_key in groups:
            return series_map.get(series_name) or {}
    return {}


def _approved_power(df: pd.DataFrame, generation: pd.Series, bdef: dict) -> pd.Series:
    """按批准的代际与完整商品名限定范围，再读取对应粒度的动力。"""
    rules = bdef.get("product_power_fallback") or {}
    result = pd.Series(UNKNOWN, index=df.index, dtype="object")
    for gen, scope in rules.get("approved_products", {}).items():
        family = scope["series"]
        label = (
            rules.get("exact_version", {}).get(gen)
            or rules.get("generation", {}).get(gen)
            or rules.get("series", {}).get(family)
        )
        if label not in ("纯电", "增程"):
            continue
        mask = generation.eq(gen) & df["product_name"].isin(scope["names"])
        if "series" in df:
            mask &= df["series"].eq(family).fillna(False)
        result.loc[mask] = label
    return result


def _inventory_power(df, generation, bdef, config, fallback):
    """仅用当前订单快照和显式提供的选配。缺失或相互矛盾的电池记录不采信。"""
    rules = bdef.get("delivered_inventory_power") or {}
    if not rules or not {"order_number", "delivery_date", "series"} <= set(df):
        return fallback
    products = rules["products"]
    eligible = (
        df["product_name"].isin(products)
        & pd.to_datetime(df["delivery_date"], errors="coerce").notna()
        & df["order_number"].astype("string").str.strip().ne("").fillna(False)
    )
    if not eligible.any():
        return fallback
    battery = rules["battery"]
    confirmed = []
    fields = ["Order Number", "Attribute", "attribute_code", "value_code", "value"]
    if config is not None and set(fields) <= set(config):
        rows = config.loc[config["Order Number"].isin(df.loc[eligible, "order_number"]), fields]
        named = rows["Attribute"].eq(battery["attribute"]).fillna(False)
        coded = rows["attribute_code"].eq(battery["attribute_code"]).fillna(False)
        rows = rows.loc[named | coded].drop_duplicates()
        expected = rows["value_code"].map(battery["values"])
        valid = (
            rows["Attribute"].eq(battery["attribute"])
            & rows["attribute_code"].eq(battery["attribute_code"])
            & expected.notna() & rows["value"].eq(expected)
            & ~rows["Order Number"].duplicated(keep=False)
        )
        confirmed = rows.loc[valid.fillna(False), "Order Number"]
    for name, rule in products.items():
        match = (eligible & df["product_name"].eq(name) & df["series"].eq(rule["series"])
                 & generation.eq(rule["generation"]) & fallback.eq(UNKNOWN))
        if rule.get("requires_battery"):
            fallback.loc[match & df["order_number"].isin(confirmed)] = battery["power_type"]
        else:
            fallback.loc[match] = rule["power_type"]
    return fallback


def _power_for_series(
    series_key: str, version: pd.Series, bdef: dict, fallback: pd.Series
) -> tuple[pd.Series, list[str]]:
    table = _series_table(series_key, bdef)
    out = pd.Series([UNKNOWN] * len(version), index=version.index, dtype="object")
    for version_name, meta in table.items():
        power = (meta or {}).get("power_type")
        if power:
            out = out.where(~version.eq(version_name), other=power)
    out = out.where(~version.eq(UNCLASSIFIED), fallback)
    unmatched = sorted(version[out.eq(UNKNOWN)].dropna().unique().tolist())
    warnings = []
    if unmatched:
        warnings.append(
            f"{series_key} 有版本未在 product_version_series 登记动力类型：{unmatched}"
            f"（{int(out.eq(UNKNOWN).sum())} 行），已标记为未知；请在版本字典补登记"
        )
    return out, warnings


def _battery_for_series(series_key: str, version: pd.Series, bdef: dict) -> pd.Series:
    table = _series_table(series_key, bdef)
    out = pd.Series([KWH_NOT_CONFIRMED] * len(version), index=version.index, dtype="object")
    for version_name, meta in table.items():
        kwh = (meta or {}).get("battery_kwh")
        label = f"{kwh}kwh" if kwh not in (None, "") else KWH_NOT_CONFIRMED
        out = out.where(~version.eq(version_name), other=label)
    return out


def _spec_token_match(product_name: pd.Series, token: object) -> pd.Series:
    """明确规格 token：数字按完整数字段匹配，文字去空白后匹配。

    数字段前后不能再是数字，避免 52 命中 152/520；后面紧跟中文词的（如「66周年」）
    不算规格。例如 52/66/93/103 都是完整数字 token，而不是 `LIKE '%52%'` 子串。
    """
    value = str(token).strip()
    if not value:
        return pd.Series(False, index=product_name.index)
    if value.isdigit():
        pattern = rf"(?<!\d){re.escape(value)}(?!\d)(?!\s*[\u4e00-\u9fff])"
        return product_name.str.contains(pattern, regex=True, na=False)
    compact = product_name.str.replace(r"\s+", "", regex=True)
    return compact.str.contains(value, case=False, regex=False, na=False)


def _power_type_from_specs(
    product_name: pd.Series,
    generation: pd.Series,
    bdef: dict,
    fallback: pd.Series,
) -> pd.Series:
    """明确规格优先，冲突保留未知，只有无命中才使用审批结果。"""
    family_by_generation = {
        gen: family
        for family, generations in (bdef.get("model_series_mapping") or {}).items()
        for gen in generations
    }
    family = generation.map(family_by_generation).fillna("")
    names = product_name.astype("string").fillna("").astype(str)
    out = pd.Series([UNKNOWN] * len(names), index=names.index, dtype="object")
    matched = pd.Series(False, index=names.index)
    ambiguous = pd.Series(False, index=names.index)
    logic = bdef.get("product_type_logic") or {}

    for family_key, labels in logic.items():
        family_mask = family.eq(family_key)
        if not family_mask.any():
            continue
        for label, tokens in labels.items():
            if isinstance(tokens, str) or not isinstance(tokens, (list, tuple)):
                tokens = [tokens]
            for token in tokens:
                hit = family_mask & _spec_token_match(names, token)
                conflict = hit & matched & out.ne(label)
                ambiguous |= conflict
                newly = hit & ~matched
                out = out.where(~newly, other=label)
                matched |= hit

    return out.where(matched, fallback).mask(ambiguous, UNKNOWN)


def product_type_of(product_name: str, bdef: dict) -> str:
    """单个 product_name 的动力类型（增程/纯电/未知）。无法解析返回「未知」，不默认纯电。"""
    if product_name is None:
        return UNKNOWN
    name = str(product_name).strip()
    if not name or name.lower() in {"nan", "none", "null"}:
        return UNKNOWN
    frame = pd.DataFrame({"product_name": [name]})
    return str(resolve_product_attributes(frame, bdef).power_type.iloc[0])


def resolve_product_attributes(
    df: pd.DataFrame, bdef: dict, *, config: pd.DataFrame | None = None
) -> ProductAttributes:
    """解析整表产品归属：代际 / 版本 / 动力 / 座位 / 电池。

    config 为同快照选配长表，仅已交付库存商品使用。
    输入 df 需含 product_name；若已含 series_group_logic 列则直接复用（避免重复分类）。
    """
    if "product_name" not in df.columns:
        raise ValueError("resolve_product_attributes 需要 product_name 列")

    unknown_cols = pd.Series([UNCLASSIFIED] * len(df), index=df.index, dtype="object")
    if "series_group_logic" in df.columns:
        generation = df["series_group_logic"].fillna(UNCLASSIFIED).astype("object")
    else:
        from operators.series_group_logic import apply_series_group_logic

        generation = apply_series_group_logic(df.copy(), bdef)["series_group_logic"].astype("object")

    product_name = df["product_name"]
    version_rules = bdef.get("product_version_logic") or {}
    seat_rules = bdef.get("seat_count_logic") or {}

    version = pd.Series([UNCLASSIFIED] * len(df), index=df.index, dtype="object")
    seat = _first_match(product_name, seat_rules, NO_SEAT) if seat_rules else pd.Series(
        [NO_SEAT] * len(df), index=df.index, dtype="object"
    )
    if not version_rules:
        version = unknown_cols
    else:
        for gen_key, rules in version_rules.items():
            mask = generation.eq(gen_key)
            if mask.any():
                version = version.where(~mask, other=_first_match(product_name[mask], rules, UNCLASSIFIED))

    fallback = _approved_power(df, generation, bdef)
    fallback = _inventory_power(df, generation, bdef, config, fallback)
    power = pd.Series([UNKNOWN] * len(df), index=df.index, dtype="object")
    battery = pd.Series([KWH_NOT_CONFIRMED] * len(df), index=df.index, dtype="object")
    warnings: list[str] = []
    for gen_key in version_rules:
        mask = generation.eq(gen_key)
        if not mask.any():
            continue
        if gen_key not in SERIES_WITH_VERSION_POWER:
            continue
        p, w = _power_for_series(gen_key, version[mask], bdef, fallback[mask])
        power = power.where(~mask, other=p)
        battery = battery.where(~mask, other=_battery_for_series(gen_key, version[mask], bdef))
        warnings.extend(w)

    # 非版本字典管理车系（LS6 / L6 / LS9…）：按车系 + 明确规格 token 匹配，不猜。
    rest = ~generation.isin(SERIES_WITH_VERSION_POWER)
    if rest.any():
        rest_power = _power_type_from_specs(
            product_name[rest],
            generation[rest],
            bdef,
            fallback[rest],
        )
        power = power.where(~rest, other=rest_power)

    return ProductAttributes(
        generation=generation,
        version=version,
        power_type=power,
        seat_count=seat,
        battery_kwh=battery,
        warnings=warnings,
    )
