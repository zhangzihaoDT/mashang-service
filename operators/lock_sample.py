"""Lock-event sample used by order totals and breakdowns."""

import pandas as pd

from operators.series_group_logic import apply_series_group_logic


def lock_sample(orders, start, end, *, series=None, selector="family", rules=None,
                model=None, city=None):
    """Select [start, end) by lock time. Keep rows until the counting grain is known."""
    if selector not in {"family", "generation"}:
        raise ValueError(f"Unsupported order selector: {selector}")
    times = pd.to_datetime(orders["lock_time"], errors="coerce")
    selected = orders.loc[times.between(start, end, inclusive="left")].copy()
    if series and selector == "generation":
        if not rules or series not in rules["series_group_logic"]:
            raise ValueError(f"Unknown order generation: {series}")
        selected = apply_series_group_logic(selected, rules)
        selected = selected.loc[selected["series_group_logic"] == series]
    elif series:
        selected = selected.loc[selected["series"] == series]
    if model:
        selected = selected.loc[selected["product_name"].str.contains(model, na=False)]
    if city:
        selected = selected.loc[selected["license_city"] == city]
    return selected


def count_locks(sample):
    return int(sample["order_number"].nunique())


def lock_distribution(sample, dimension, *, include_unknown=False):
    """Legacy shares use known groups only. Reconciliation can retain missing groups."""
    return (sample.groupby(dimension, dropna=not include_unknown)["order_number"]
            .nunique().sort_values(ascending=False))
