"""Local order input for read-only analysis. Managed queries supply their own snapshot."""

import pandas as pd

from data.contracts.dataset_registry import DATASETS_BY_KEY

ORDER_PARQUET = DATASETS_BY_KEY["order_data"].path


def read_lock_orders(*, group_by=None, series=False, model=False, city=False):
    """Read only the columns needed by the selected lock query."""
    columns = ["order_number", "lock_time"]
    for column, needed in (("series", series), ("product_name", model),
                           ("license_city", city), (group_by, group_by is not None)):
        if needed and column not in columns:
            columns.append(column)
    return pd.read_parquet(str(ORDER_PARQUET), columns=columns)


PRESALE_TIME_COLUMNS = [
    "intention_payment_time",
    "intention_refund_time",
    "deposit_payment_time",
    "deposit_refund_time",
    "lock_time",
]


def read_presale_orders() -> pd.DataFrame:
    df = pd.read_parquet(ORDER_PARQUET)
    for col in PRESALE_TIME_COLUMNS:
        if col in df.columns:
            df[col] = pd.to_datetime(df[col], errors="coerce")
    return df


def load_order_data() -> pd.DataFrame:
    """加载 order_data.parquet，并解析核心时间字段为 datetime。

    返回的 DataFrame 可直接用于 operators/effective_locked_orders.py
    的纯函数（build_outcome_frame / score_current_pool 等）。
    """
    df = pd.read_parquet(ORDER_PARQUET)
    for c in ["lock_time", "invoice_upload_time", "apply_refund_time", "actual_refund_time"]:
        df[c] = pd.to_datetime(df[c], errors="coerce")
    return df


def read_order_timeline() -> pd.DataFrame:
    """按订单事件时间读取预售到交付的完整订单。"""
    df = pd.read_parquet(ORDER_PARQUET)
    for column in [
        "intention_payment_time",
        "intention_refund_time",
        "deposit_payment_time",
        "deposit_refund_time",
        "first_assign_time",
        "lock_time",
        "invoice_upload_time",
        "delivery_date",
        "order_create_date",
    ]:
        if column in df.columns:
            df[column] = pd.to_datetime(df[column], errors="coerce")
    return df
