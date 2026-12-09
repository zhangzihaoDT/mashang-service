"""Vehicle Analytics 数据装配：按月预聚合的车型锁单结构。

口径与 `workspace/research_scripts/CDGMiX.py` 完全一致（共享
`utils.orders.monthly_lock`）：COUNTD(order_number)、lock_time 落在窗口、
剔除测试单、按共享代际规则归因、订单维度冲突阻断。

页面支持 2025-01 起的月度范围筛选，因此这里输出**逐月计数**而不是
单月快照：车系族 / 代际 / 配置车型的元数据只发一份 catalog，每个
「范围 × 订单类型口径」只带 `[[配置索引, 锁单数], ...]`，由页面按所选
月份求和。业务口径（测试单、范围、零售过滤）全部在 Python 完成。
"""

from __future__ import annotations

import json
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable

import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[2]
WORKSPACE_ROOT = REPO_ROOT / "workspace"
for _path in (REPO_ROOT, WORKSPACE_ROOT):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

from utils.orders.monthly_lock import load_range_scope  # noqa: E402
from utils.paths import BUSINESS_DEFINITION_PATH  # noqa: E402

APP_NAME = "Vehicle Analytics"
UNCLASSIFIED_GROUP = "其他"
EARLIEST_MONTH = "2025-01"

# 代际展示名：代码保持业务定义原样，仅对英文缩写做可读化。
GENERATION_LABELS = {"LS8Neo": "LS8 NEO", "LS9M1": "LS9 M1"}

POWER_COLORS = {"纯电": "#174A7C", "增程": "#D79A36", "未知": "#9AA3AD"}

# 车系固定配色：跨统计范围保持不变，避免切换范围后颜色漂移。
FAMILY_COLORS = {
    "LS6": "#174A7C",
    "L6": "#D79A36",
    "LS8": "#4F6F82",
    "LS9": "#7A8B76",
    "LS7": "#C06F45",
    "L7": "#7D6A8E",
}
FALLBACK_COLORS = ("#6A93B8", "#9AA3AD", "#B08968")

# 族内代际按「新 → 旧」的明度阶梯：最新代际用基色，越旧越浅。
GENERATION_TINTS = (0.0, 0.20, 0.36, 0.50)

RETAIL_ORDER_TYPE = "用户车"
UNLABELED_ORDER_TYPE = "未标注"

# 订单类型口径：零售只保留用户车；全量保留全部类型（试驾车/大客户/员工/展车…）。
ORDER_MODE_SPECS: tuple[dict[str, Any], ...] = (
    {
        "key": "retail",
        "label": "零售",
        "description": f"仅 order_type = {RETAIL_ORDER_TYPE}",
    },
    {
        "key": "full",
        "label": "全量",
        "description": "不筛订单类型，含试驾车 / 大客户 / 员工等",
    },
)

SCOPE_SPECS: tuple[dict[str, Any], ...] = (
    {
        "key": "all",
        "label": "全部在售车型",
        "families": None,
        "description": "业务定义登记的全部代际（剔除「其他」未归类）",
    },
    {
        "key": "core",
        "label": "LS6 / L6",
        "families": ["LS6", "L6"],
        "description": "LS6 + L6 全代际（CDGMix 报告默认范围）",
    },
)


def load_business_definition() -> dict:
    return json.loads(BUSINESS_DEFINITION_PATH.read_text(encoding="utf-8"))


def generation_label(series: str) -> str:
    return GENERATION_LABELS.get(series, series)


def resolve_series(bd: dict, families: list[str] | None = None) -> list[str]:
    """解析代际集合：给定车系族取族内全代际，否则取全部已登记代际。"""
    mapping = bd.get("model_series_mapping", {})
    registered = [key for key in bd.get("series_group_logic", {}) if key != UNCLASSIFIED_GROUP]

    if families:
        unknown = [family for family in families if family not in mapping]
        if unknown:
            raise SystemExit(
                f"❌ 车系族 {unknown} 未在 model_series_mapping 登记，可选: {sorted(mapping)}"
            )
        ordered: list[str] = []
        for family in families:
            for series in mapping[family]:
                if series in registered and series not in ordered:
                    ordered.append(series)
        return ordered

    mapped = [series for family in mapping.values() for series in family if series in registered]
    extras = [series for series in registered if series not in mapped]
    return mapped + extras


def family_groups(bd: dict, series_list: list[str]) -> list[tuple[str, list[str]]]:
    """按车系族分组，族内代际由新到旧；未登记族的代际各自成组。"""
    mapping = bd.get("model_series_mapping", {})
    family_of = {series: family for family, members in mapping.items() for series in members}

    grouped: dict[str, list[str]] = {}
    for series in series_list:
        family = family_of.get(series, series)
        grouped.setdefault(family, []).append(series)

    groups: list[tuple[str, list[str]]] = []
    for family, members in grouped.items():
        if family in mapping:
            members = [series for series in reversed(mapping[family]) if series in members]
        groups.append((family, members))
    return groups


def _rgb(hex_color: str) -> tuple[int, int, int]:
    value = hex_color.lstrip("#")
    return int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16)


def _relative_luminance(hex_color: str) -> float:
    def linearize(channel: int) -> float:
        value = channel / 255
        return value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4

    red, green, blue = (linearize(channel) for channel in _rgb(hex_color))
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def _contrast_ratio(first: str, second: str) -> float:
    high, low = sorted(
        (_relative_luminance(first), _relative_luminance(second)), reverse=True
    )
    return (high + 0.05) / (low + 0.05)


def text_color_for(background: str) -> str:
    """按对比度选择段内文字颜色，浅色（如金色）用深色字。"""
    white = _contrast_ratio(background, "#FFFFFF")
    dark = _contrast_ratio(background, "#06213D")
    return "#FFFFFF" if white >= dark else "#06213D"


def tint_color(hex_color: str, ratio: float) -> str:
    """把基色向白色混合，用于同族不同代际的明度阶梯。"""
    red, green, blue = _rgb(hex_color)
    mixed = tuple(round(channel + (255 - channel) * ratio) for channel in (red, green, blue))
    return "#" + "".join(f"{channel:02X}" for channel in mixed)


def _family_color(family: str, index: int) -> str:
    return FAMILY_COLORS.get(family, FALLBACK_COLORS[index % len(FALLBACK_COLORS)])


def month_label(month: str) -> str:
    year, month_number = month.split("-")
    return f"{year}年{int(month_number)}月"


def latest_complete_month(today: pd.Timestamp | None = None) -> str:
    """最近一个完整自然月（当月通常未走完）。"""
    current = (today or pd.Timestamp.now()).normalize()
    return (current.replace(day=1) - pd.Timedelta(days=1)).strftime("%Y-%m")


def default_build_months(today: pd.Timestamp | None = None) -> tuple[str, str]:
    """构建默认覆盖 2025-01 至今（含当月）。"""
    current = (today or pd.Timestamp.now()).normalize()
    return EARLIEST_MONTH, current.strftime("%Y-%m")


def build_catalog(
    bd: dict, all_series: list[str]
) -> tuple[dict[str, dict], dict[str, dict]]:
    """车系族与代际的展示元数据（颜色跨页面稳定）。"""
    families: dict[str, dict] = {}
    generations: dict[str, dict] = {}
    for index, (family, members) in enumerate(family_groups(bd, all_series)):
        color = _family_color(family, index)
        families[family] = {"key": family, "label": family, "color": color}
        for position, series in enumerate(members):
            tint = GENERATION_TINTS[position % len(GENERATION_TINTS)]
            generation_color = tint_color(color, tint)
            generations[series] = {
                "key": series,
                "label": generation_label(series),
                "family": family,
                "color": generation_color,
                "text_color": text_color_for(generation_color),
                "order": position,
            }
    return families, generations


def _month_rows(grouped: pd.Series) -> dict[str, list[tuple[str, str, int]]]:
    """把 (月, 订单类型, 车型) 计数拆成按月列表，便于按范围裁剪。"""
    rows: dict[str, list[tuple[str, str, int]]] = defaultdict(list)
    for (month, order_type, product_name), count in grouped.items():
        order_key = order_type if isinstance(order_type, str) else UNLABELED_ORDER_TYPE
        rows[str(month)].append((str(product_name), order_key, int(count)))
    return rows


def _scope_month_rows(
    month_items: Iterable[tuple[str, str, int]],
    product_names: set[str],
    product_index: dict[str, int],
    order_key: str,
) -> list[list[int]]:
    """把某月明细裁剪到目标车系与订单口径，按配置合并为 [索引, 锁单数]。"""
    totals: dict[int, int] = {}
    for product_name, order_type, count in month_items:
        if product_name not in product_names:
            continue
        if order_key == "retail" and order_type != RETAIL_ORDER_TYPE:
            continue
        index = product_index[product_name]
        totals[index] = totals.get(index, 0) + count
    return [[index, totals[index]] for index in sorted(totals)]


def build_payload(
    start_month: str,
    end_month: str,
    bd: dict | None = None,
    *,
    orders: pd.DataFrame | None = None,
    order_path: str | Path | None = None,
    built_at: str | None = None,
    scope_specs: tuple[dict[str, Any], ...] = SCOPE_SPECS,
    order_modes: tuple[dict[str, Any], ...] = ORDER_MODE_SPECS,
) -> dict[str, Any]:
    """构建覆盖 [start_month, end_month] 的逐月聚合页面数据。"""
    bd = bd or load_business_definition()
    all_series = resolve_series(bd)
    scope = load_range_scope(
        start_month,
        end_month,
        bd,
        all_series,
        orders=orders,
        order_path=order_path,
        verbose=False,
    )
    months = list(scope.months)
    locked = scope.locked

    families_catalog, generations_catalog = build_catalog(bd, all_series)
    product_meta = locked.drop_duplicates("product_name")[
        ["product_name", "series_group_logic", "power_type"]
    ].sort_values(["series_group_logic", "product_name"])
    product_index = {
        str(row.product_name): index
        for index, row in enumerate(product_meta.itertuples(index=False))
    }
    product_generation = {
        str(row.product_name): str(row.series_group_logic)
        for row in product_meta.itertuples(index=False)
    }
    products_catalog = [
        {
            "name": str(row.product_name),
            "generation": str(row.series_group_logic),
            "power": str(row.power_type),
        }
        for row in product_meta.itertuples(index=False)
    ]

    grouped = locked.groupby(
        ["lock_month", "order_type", "product_name"], dropna=False
    )["order_number"].nunique()
    month_rows = _month_rows(grouped)

    scopes: dict[str, dict[str, Any]] = {}
    order_types: dict[str, dict[str, dict[str, int]]] = {}
    series_options: list[dict[str, Any]] = []

    for spec in scope_specs:
        families = spec.get("families")
        series_list = all_series if families is None else resolve_series(bd, families)
        series_set = set(series_list)
        product_names = {
            name for name, generation in product_generation.items() if generation in series_set
        }
        if not product_names:
            continue

        series_options.append(
            {"key": spec["key"], "label": spec["label"], "description": spec["description"]}
        )
        order_types[spec["key"]] = {}
        for month in months:
            counts: dict[str, int] = {}
            for product_name, order_type, count in month_rows.get(month, []):
                if product_name not in product_names:
                    continue
                counts[order_type] = counts.get(order_type, 0) + count
            order_types[spec["key"]][month] = dict(
                sorted(counts.items(), key=lambda item: (-item[1], item[0]))
            )

        for mode in order_modes:
            key = f"{spec['key']}:{mode['key']}"
            month_payload: dict[str, list[list[int]]] = {}
            totals: dict[str, int] = {}
            for month in months:
                rows = _scope_month_rows(
                    month_rows.get(month, []),
                    product_names,
                    product_index,
                    mode["key"],
                )
                month_payload[month] = rows
                totals[month] = sum(row[1] for row in rows)
            scopes[key] = {
                "series_key": spec["key"],
                "order_key": mode["key"],
                "label": spec["label"],
                "mode_label": mode["label"],
                "mode_description": mode["description"],
                "description": spec["description"],
                "totals": totals,
                "months": month_payload,
            }

    if not scopes:
        raise SystemExit(f"❌ {start_month}~{end_month} 无任何目标代际锁单，未生成页面")

    full_totals = scopes[f"{scope_specs[0]['key']}:full"]["totals"]
    unclassified = {
        month: max(scope.monthly_by_month.get(month, 0) - full_totals.get(month, 0), 0)
        for month in months
    }
    default_end = latest_complete_month()
    if default_end < months[0]:
        default_end = months[0]
    if default_end > months[-1]:
        default_end = months[-1]

    now = built_at or datetime.now().strftime("%Y-%m-%d %H:%M")
    return {
        "meta": {
            "app": APP_NAME,
            "built_at": now,
            "source": "dataset/order_data.parquet",
            "metric": "COUNTD(order_number)：lock_time 落在统计窗口，剔除测试单；订单类型按所选口径过滤",
            "available_start": months[0],
            "available_end": months[-1],
            "months": months,
            "month_labels": {month: month_label(month) for month in months},
            "latest_complete_month": default_end,
            "default": {
                "start": default_end,
                "end": default_end,
                "series": series_options[0]["key"],
                "order": order_modes[0]["key"],
            },
            "all_models_by_month": {
                month: int(scope.monthly_by_month.get(month, 0)) for month in months
            },
            "excluded_test_orders_by_month": {
                month: int(scope.excluded_by_month.get(month, 0)) for month in months
            },
            "unclassified_by_month": unclassified,
            "registered_series": len(all_series),
            "retail_order_type": RETAIL_ORDER_TYPE,
        },
        "series_options": series_options,
        "order_options": [
            {"key": mode["key"], "label": mode["label"], "description": mode["description"]}
            for mode in order_modes
        ],
        "power_colors": POWER_COLORS,
        "catalog": {
            "families": families_catalog,
            "generations": generations_catalog,
            "products": products_catalog,
        },
        "order_types_by_series": order_types,
        "scopes": scopes,
    }


__all__ = [
    "APP_NAME",
    "EARLIEST_MONTH",
    "ORDER_MODE_SPECS",
    "POWER_COLORS",
    "RETAIL_ORDER_TYPE",
    "SCOPE_SPECS",
    "build_catalog",
    "build_payload",
    "default_build_months",
    "family_groups",
    "generation_label",
    "latest_complete_month",
    "load_business_definition",
    "month_label",
    "resolve_series",
    "text_color_for",
    "tint_color",
]
