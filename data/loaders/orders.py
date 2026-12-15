"""Local order input for read-only analysis. Managed queries supply their own snapshot."""

import pandas as pd

from dataset.updater.dataset_registry import DATASETS_BY_KEY

ORDER_PARQUET = DATASETS_BY_KEY["order_data"].path


def read_lock_orders(*, group_by=None, series=False, model=False, city=False):
    """Read only the columns needed by the selected lock query."""
    columns = ["order_number", "lock_time"]
    for column, needed in (("series", series), ("product_name", model),
                           ("license_city", city), (group_by, group_by is not None)):
        if needed and column not in columns:
            columns.append(column)
    return pd.read_parquet(str(ORDER_PARQUET), columns=columns)
