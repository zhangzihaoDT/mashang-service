"""
业务定义工具函数

统一从 knowledge/rules/business_definition.json 读取上市时间等业务口径。
"""

from typing import Optional

from utils.business_definition import load_business_definition


from operators.orders.owner import (
    is_corporate_owner,
)


def get_launch_date(series: str) -> Optional[str]:
    """
    返回指定车系/系列分组的上市日期（time_periods.{series}.end）。
    如果未找到则返回 None。

    用法:
        launch_date = get_launch_date("LS9")       # "2025-11-12"
        launch_date = get_launch_date("CM2")       # "2025-09-10"
        launch_date = get_launch_date("LS9Hyper")  # "2026-07-16"
    """
    try:
        bdef = load_business_definition()
        periods = bdef.get("time_periods", {})
        if series not in periods:
            return None
        return periods[series].get("end")
    except Exception:
        return None


def get_launch_date_or_raise(series: str) -> str:
    """
    同 get_launch_date，但未找到时抛出 KeyError。
    """
    date = get_launch_date(series)
    if date is None:
        raise KeyError(
            f"business_definition.json 中未找到 {series!r} 的 time_periods.end"
        )
    return date


def list_all_series() -> list[dict]:
    """
    返回所有已定义车系/系列分组的上市信息列表。
    """
    try:
        bdef = load_business_definition()
        periods = bdef.get("time_periods", {})
        return [
            {"series": k, "start": v.get("start"), "end": v.get("end"), "finish": v.get("finish")}
            for k, v in periods.items()
        ]
    except Exception:
        return []


def classify_product_names(df, series: str, business_definition=None):
    """按共享业务定义返回 product_version / seat_count；保留输入索引。

    调用方传入含 product_name 的 DataFrame；可复用已加载的业务定义。
    版本按 priority 降序、同分按定义顺序首次命中；未知项显式保留。
    """
    import pandas as pd
    from utils.orders.classification import (
        eval_series_group_logic_expr, rule_condition, rule_priority,
    )

    if business_definition is None:
        business_definition = load_business_definition()
    result = pd.DataFrame(index=df.index)
    result['product_version'] = '未分类'
    result['seat_count'] = '未标座位'
    definitions = [
        ('product_version', business_definition.get('product_version_logic', {}).get(series, {}), '未分类'),
        ('seat_count', business_definition.get('seat_count_logic', {}), '未标座位'),
    ]
    for column, rules, unknown in definitions:
        ordered = sorted(rules.items(), key=lambda item: -rule_priority(item[1]))
        for label, rule in ordered:
            mask = eval_series_group_logic_expr(df['product_name'], rule_condition(rule))
            result.loc[mask & result[column].eq(unknown), column] = label
    return result
