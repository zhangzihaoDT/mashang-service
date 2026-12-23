"""Select only the requested orders and normalize optional configuration codes."""
from pathlib import Path

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from data.contracts.order_query import QueryError

CONFIG_COLUMNS = ("Order Number", "Attribute", "value")
CONFIG_CODES = ("attribute_code", "value_code")


def read_config(path: Path, order_ids) -> pd.DataFrame:
    schema = pq.ParquetFile(path).schema_arrow
    if missing := set(CONFIG_COLUMNS) - set(schema.names):
        raise QueryError("INVALID_INPUT_DATA", f"Configuration is missing fields: {sorted(missing)}")
    columns = [*CONFIG_COLUMNS, *(name for name in CONFIG_CODES if name in schema.names)]
    key_type = schema.field("Order Number").type
    filters = [("Order Number", "in", order_ids.tolist())] if (
        pa.types.is_string(key_type) or pa.types.is_large_string(key_type)
    ) else None
    config = pd.read_parquet(path, columns=columns, filters=filters)
    config = config.reindex(columns=[*CONFIG_COLUMNS, *CONFIG_CODES]).astype("string")
    config = config.loc[config["Order Number"].isin(order_ids)].drop_duplicates()
    for column in ("Attribute", "value", *CONFIG_CODES):
        config[column] = config[column].str.strip().replace("", pd.NA)
    return config


def read_inventory_config(path: Path, orders: pd.DataFrame, bdef: dict) -> pd.DataFrame | None:
    """只读本次订单中需要电池佐证的库存商品，路径由调用方指定。"""
    products = bdef.get("delivered_inventory_power", {}).get("products", {})
    names = [name for name, rule in products.items() if rule.get("requires_battery")]
    if not names or not {"product_name", "delivery_date", "order_number"} <= set(orders):
        return None
    mask = orders["product_name"].isin(names) & orders["delivery_date"].notna()
    ids = orders.loc[mask, "order_number"].dropna().unique()
    return read_config(path, pd.Index(ids)) if len(ids) else None
