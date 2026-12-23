"""月度锁单口径核心（CDGMix 报告与 Vehicle Analytics 共用同一口径）。

固定口径：
- 统计窗口 `lock_time ∈ [月初, 下月初)`，左闭右开；
- 指标为 `COUNTD(order_number)`，先按订单号去重；
- 剔除测试单（共享 `flag_test_orders`：总部店 + 假身份号、占位身份号）；
- 代际由共享 `series_group_logic` 判定，动力由共享 `product_attributes` 解析；
- 同一订单号跨代际 / 车型 / 动力冲突时阻断，不静默拆分；
- 未限定 `order_type`（非「用户车」订单同样纳入）。

两个消费方都需要「全部车型总量」与「目标代际子集」两套数字，因此
:func:`load_month_scope` / :func:`load_range_scope` 一次性返回窗口、总量、
剔除测试单数量、分月汇总与已归因明细。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field, replace
from pathlib import Path

import pandas as pd

from operators.series_group_logic import apply_series_group_logic
from operators.orders.filters import flag_test_orders
from data.contracts.dataset_registry import DATASET_DIR, DATASETS_BY_KEY
from data.loaders.order_config import read_inventory_config
from operators.product_attributes import resolve_product_attributes

DEFAULT_ORDER_PATH = DATASET_DIR / "order_data.parquet"
MONTH_PATTERN = re.compile(r"\d{4}-(0[1-9]|1[0-2])")


@dataclass(frozen=True)
class MonthlyLockScope:
    """锁单窗口结果；单月与跨月共用，跨月结果带 ``months`` 与分月汇总。"""

    month: str
    month_label: str
    start: pd.Timestamp
    end: pd.Timestamp
    monthly_total: int
    excluded_test_count: int
    locked: pd.DataFrame
    in_scope_total: int
    months: tuple[str, ...] = ()
    monthly_by_month: dict[str, int] = field(default_factory=dict)
    excluded_by_month: dict[str, int] = field(default_factory=dict)

    @property
    def scope_share(self) -> float:
        """目标代际占当月全部车型锁单的比例（百分比）。"""
        return (
            self.in_scope_total / self.monthly_total * 100 if self.monthly_total else 0.0
        )

    @property
    def window_label(self) -> str:
        return f"{self.start.date()} 至 {(self.end - pd.Timedelta(days=1)).date()}"


def validate_month(month: str) -> tuple[pd.Timestamp, pd.Timestamp, str]:
    """校验 YYYY-MM，返回左闭右开窗口与中文月份标签。"""
    if not MONTH_PATTERN.fullmatch(month):
        raise SystemExit(f"❌ 月份格式无效: {month!r}，请使用 YYYY-MM")
    start = pd.Timestamp(f"{month}-01")
    end = start + pd.offsets.MonthBegin(1)
    year, month_number = month.split("-")
    return start, end, f"{year}年{int(month_number)}月"


def default_month(today: pd.Timestamp | None = None) -> str:
    """默认统计月 = 上一个自然月（当月通常未走完，不适合做整月对比）。"""
    current = (today or pd.Timestamp.now()).normalize()
    last_day_prev = current.replace(day=1) - pd.Timedelta(days=1)
    return last_day_prev.strftime("%Y-%m")


def select_monthly_locked_orders(
    order: pd.DataFrame, start: pd.Timestamp, end: pd.Timestamp
) -> pd.DataFrame:
    """按 schema 锁单定义取统计窗口内的订单：lock_time 非空、左闭右开。"""
    return order[
        order["lock_time"].notna()
        & (order["lock_time"] >= start)
        & (order["lock_time"] < end)
    ].copy()


def exclude_test_orders(
    locked: pd.DataFrame, bd: dict
) -> tuple[pd.DataFrame, int]:
    """剔除测试单；按订单号整单剔除，避免多行订单只命中一行。

    返回（剔除后明细, 被剔除的订单数）。
    """
    test_mask = flag_test_orders(locked, bd)
    excluded_order_numbers = set(locked.loc[test_mask, "order_number"].dropna().unique())
    if not excluded_order_numbers:
        return locked, 0
    kept = locked[~locked["order_number"].isin(excluded_order_numbers)].copy()
    return kept, len(excluded_order_numbers)


def prepare_locked_orders(
    locked_month: pd.DataFrame,
    bd: dict,
    series_list: list[str],
    *,
    verbose: bool = True,
    config: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """对月度锁单应用业务分组，并检查订单在分组维度上的唯一归属。"""
    locked = locked_month.copy()
    locked = apply_series_group_logic(locked, bd)
    locked = locked[locked["series_group_logic"].isin(series_list)].copy()

    missing_order_numbers = int(locked["order_number"].isna().sum())
    if missing_order_numbers and verbose:
        print(
            f"⚠️ 目标代际有 {missing_order_numbers:,} 行缺少 order_number；"
            "按 COUNTD 口径不计入锁单数。"
        )
    locked = locked[locked["order_number"].notna()].copy()

    # 同一订单重复行可去重；若其车型/代际/动力属性冲突，则不能安全拆分。
    locked["power_type"] = resolve_product_attributes(locked, bd, config=config).power_type
    for dimension in ("series_group_logic", "product_name", "power_type"):
        conflicts = locked.groupby("order_number", dropna=False)[dimension].nunique(
            dropna=False
        )
        conflict_count = int((conflicts > 1).sum())
        if conflict_count:
            raise SystemExit(
                f"❌ {conflict_count:,} 个订单号对应多个 {dimension} 值；"
                "请先审计订单维度冲突，未生成报告。"
            )

    return locked.drop_duplicates(subset="order_number").copy()


def _month_span(
    month_start: str, month_end: str
) -> tuple[pd.Timestamp, pd.Timestamp, list[str]]:
    """校验月份区间，返回左闭右开时间窗口与逐月列表。"""
    start, _, _ = validate_month(month_start)
    _, end, _ = validate_month(month_end)
    if start >= end:
        raise SystemExit(f"❌ 起始月 {month_start} 不能晚于结束月 {month_end}")
    months = (
        pd.period_range(start=start, end=end - pd.Timedelta(days=1), freq="M")
        .astype(str)
        .tolist()
    )
    return start, end, months


def load_range_scope(
    month_start: str,
    month_end: str,
    bd: dict,
    series_list: list[str],
    *,
    orders: pd.DataFrame | None = None,
    order_path: str | Path | None = None,
    verbose: bool = True,
) -> MonthlyLockScope:
    """读取订单表并返回跨月窗口的锁单口径结果（含分月汇总）。"""
    start, end, months = _month_span(month_start, month_end)
    local_snapshot = orders is None and order_path is None
    if orders is None:
        path = Path(order_path) if order_path is not None else DEFAULT_ORDER_PATH
        if not path.is_file():
            raise SystemExit(f"❌ 订单数据不存在: {path}")
        orders = pd.read_parquet(path)

    window = select_monthly_locked_orders(orders, start, end)
    window["lock_month"] = window["lock_time"].dt.to_period("M").astype(str)

    test_mask = flag_test_orders(window, bd)
    excluded_rows = window.loc[test_mask]
    excluded_order_numbers = set(excluded_rows["order_number"].dropna().unique())
    excluded_by_month = (
        excluded_rows.dropna(subset=["order_number"])
        .drop_duplicates("order_number")
        .groupby("lock_month")
        .size()
        .to_dict()
        if excluded_order_numbers
        else {}
    )
    if excluded_order_numbers:
        window = window[~window["order_number"].isin(excluded_order_numbers)].copy()

    monthly_by_month = (
        window.dropna(subset=["order_number"])
        .drop_duplicates("order_number")
        .groupby("lock_month")
        .size()
        .to_dict()
    )
    monthly_total = int(window["order_number"].nunique())

    config = None
    if local_snapshot:
        config_path = DATASETS_BY_KEY["config_attribute"].path
        if config_path.is_file():
            config = read_inventory_config(config_path, window, bd)
    locked = prepare_locked_orders(window, bd, series_list, verbose=verbose, config=config)
    return MonthlyLockScope(
        month=f"{month_start}~{month_end}",
        month_label=f"{month_start} 至 {month_end}",
        start=start,
        end=end,
        monthly_total=monthly_total,
        excluded_test_count=len(excluded_order_numbers),
        locked=locked,
        in_scope_total=int(locked["order_number"].nunique()),
        months=tuple(months),
        monthly_by_month={str(k): int(v) for k, v in monthly_by_month.items()},
        excluded_by_month={str(k): int(v) for k, v in excluded_by_month.items()},
    )


def load_month_scope(
    month: str,
    bd: dict,
    series_list: list[str],
    *,
    orders: pd.DataFrame | None = None,
    order_path: str | Path | None = None,
    verbose: bool = True,
) -> MonthlyLockScope:
    """单月窗口：``load_range_scope`` 的 month_start = month_end 特例。"""
    scope = load_range_scope(
        month,
        month,
        bd,
        series_list,
        orders=orders,
        order_path=order_path,
        verbose=verbose,
    )
    _, _, month_label = validate_month(month)
    return replace(scope, month=month, month_label=month_label, months=(month,))


__all__ = [
    "MonthlyLockScope",
    "default_month",
    "exclude_test_orders",
    "load_month_scope",
    "load_range_scope",
    "prepare_locked_orders",
    "select_monthly_locked_orders",
    "validate_month",
]
