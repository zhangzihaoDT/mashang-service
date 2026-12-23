"""库存分布算子（Inventory Distribution）。

本算子直接复用 ``operators.dealer_unsold_inventory.compute`` 的库存判定，只做
分层、筛选和分布展示，不另立一套库存口径。默认口径是「核心库存」：
国内 DC 在库且未开票。

库存范围（``scope``）：

=============  =========================================================
``all``         全量库存表：输入 inventory 按 VIN 去重后的全部记录
``dc``          DC 在库：已到达 DC 且尚未离开
``domestic_dc`` 国内 DC 在库：在 ``dc`` 基础上排除「上汽国际」「海外」
``core``        核心库存（默认）：国内 DC 在库，且订单未上传开票时间
=============  =========================================================

``as_of`` 提供时按当日结束的历史快照回放（与
``operators.inventory_state.compute_inventory_snapshot`` 相同的截止规则）：
到达时间 < as_of + 1 天，离开 DC / 开票时间为空或 >= as_of + 1 天。
``scope="all"`` 不做 as_of 时间过滤。未提供 ``as_of`` 时使用
``dealer_unsold_inventory.compute`` 的当前快照判断。

产品分类维度（默认严格来自 ``Model_Code``）：

=============  =========================================================
``model``      车型：第一段，如 ``LS9``
``project``    车型项目/迭代：前两段，如 ``LS9-M1``
``powertrain`` 动力配置编码：项目段之后的动力 token，如 ``52AWD``
``trim``       配置版本：动力 token 之后的第一个版本 token，如 ``Ultra``
``model_code`` 完整配置原值，如 ``LS9-M1-52AWD-Ultra-Steer``
=============  =========================================================

全量字典中 ``LS6-X3-100-AWD`` / ``LS6-X3-75-RWD`` 的容量与驱动被拆成两个
token，解析时合并为 ``100AWD`` / ``75RWD`` 并记录为结构提示。
``LS9-M0-66Ultra-Hyper`` 没有可确认的动力 token，不猜测补齐；缺项目段或
动力段的编码仍保留在库存总量中，并在 quality_rows 单独披露。

``Model_Code`` 为空的车辆不删除，显示为 ``（空）``；无法识别车型的编码
（如 ``COM``、``DEL``）显示为 ``（异常）``。VIN 车系（``decode_vin`` 的
``series``）只用于 quality_rows 的辅助交叉核查，不参与默认分类、筛选或
回填空值。

调用：

    run_inventory_distribution(
        inventory,
        scope="core",
        model=None,
        project=None,
        group_by="model_code",
        as_of=None,
        orders=None,
    )

``orders`` 用于核心库存的未开票判断，需要 ``vin`` / ``invoice_upload_time``
列（缺少 ``owner_identity_no`` 时本算子会补空列）。也可传入已经由
``dealer_unsold_inventory.compute`` 计算过的 inventory（含
``physical_position`` / ``is_dc_domestic_uninvoiced``），此时可不传 orders。

固定返回五组结果：``summary``、``model_rows``、``project_rows``、
``model_code_rows``、``quality_rows``；另返回 ``group_rows`` 表示
``group_by`` 指定的动态分布，以及 ``exception_rows``（VIN 车系与
Model_Code 车系不一致的逐 VIN 清单，保留 Model_Code 分类、不回填、不自动
修正）。所有分布行都按 ``count`` 降序，``share`` 为占当前筛选后 total 的
比例（0–1）。``summary.classification_coverage`` 给出按车辆数加权的分类
覆盖率（以及未加权的 Model_Code 字典计数）；``quality_rows`` 也包含同样的
按车辆数加权覆盖率。空值/异常编码的行不静默丢弃。
``quality_rows`` 的分母是 scope 范围 ``scope_total``（应用 model/project
筛选之前），因此筛选后也仍能看见数据质量问题。
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from typing import Any

import pandas as pd

from operators.dealer_unsold_inventory import TIME_COLS
from operators.dealer_unsold_inventory import compute as compute_dealer_unsold_inventory
from operators.vin_decoder import decode_vin

TYPE = "inventory_distribution"

SCOPE_ORDER = ("all", "dc", "domestic_dc", "core")

SCOPE_LABELS = {
    "all": "全量库存表",
    "dc": "DC 在库",
    "domestic_dc": "国内 DC 在库",
    "core": "核心库存",
}

SCOPE_DEFINITIONS = {
    "all": "全部车辆记录（按 VIN 去重）",
    "dc": "已到达 DC 且尚未离开（real_in_dc_time 非空，out_delivery_center_time 为空）",
    "domestic_dc": "DC 在库，且 bloc_name 不属于「上汽国际」「海外」",
    "core": "国内 DC 在库，且订单 invoice_upload_time 为空",
}

_SCOPE_ALIASES = {
    **{key: key for key in SCOPE_ORDER},
    "full": "all",
    "全量": "all",
    "全量库存": "all",
    "全量库存表": "all",
    "dc_in": "dc",
    "DC在库": "dc",
    "dc在库": "dc",
    "国内DC在库": "domestic_dc",
    "国内dc在库": "domestic_dc",
    "核心库存": "core",
}

DIMENSION_ORDER = ("model", "project", "powertrain", "trim", "model_code")

DIMENSION_LABELS = {
    "model": "车型",
    "project": "车型项目/迭代",
    "powertrain": "动力配置编码",
    "trim": "配置版本",
    "model_code": "完整配置",
}

_DIMENSION_ALIASES = {
    **{key: key for key in DIMENSION_ORDER},
    "车型": "model",
    "车型项目": "project",
    "车型项目/迭代": "project",
    "项目": "project",
    "动力配置": "powertrain",
    "动力配置编码": "powertrain",
    "配置版本": "trim",
    "完整配置": "model_code",
    "modelcode": "model_code",
}

MISSING_LABEL = "（空）"
INVALID_LABEL = "（异常）"

_VALID_MODELS = frozenset({"LS6", "LS8", "LS9", "L6", "LS7", "L7"})
_OVERSEAS_GROUPS = frozenset({"上汽国际", "海外"})
_PROJECT_TOKEN_RE = re.compile(r"^(?:M\d+|T\d+|X\d+|MY\d+)$")
_POWERTRAIN_RE = re.compile(r"^\d{2,3}(?:AWD|RWD)$")
_DRIVE_VALUES = frozenset({"AWD", "RWD"})

_REQUIRED_CLASSIFICATION_COLUMNS = (
    "real_in_dc_time",
    "out_delivery_center_time",
    "real_out_vdc_time",
    "first_in_inv_time",
    "actual_in_inv_time",
    "actual_waybill_out_time",
    "order_binding_time",
    "attribute_dealer_date",
)

_DERIVED_INVENTORY_COLUMNS = (
    "has_order",
    "order_invoice_upload_time",
    "is_corporate_order",
    "is_locked",
    "has_entered_chain",
    "physical_position",
    "time_sequence_exception",
    "business_classification",
    "is_pure_unmatched",
    "is_dc_showroom_car",
    "is_dc_showroom_domestic",
    "is_dc_domestic_uninvoiced",
)


def _error(code: str, message: str) -> dict[str, Any]:
    """与其它 Operator 一致的错误返回；保留固定五组空结果以便消费。"""
    return {
        "type": TYPE,
        "error": code,
        "message": message,
        "summary": None,
        "model_rows": [],
        "project_rows": [],
        "model_code_rows": [],
        "quality_rows": [],
        "group_rows": [],
        "exception_rows": [],
    }


def _is_missing(value: Any) -> bool:
    try:
        return bool(pd.isna(value))
    except (TypeError, ValueError):
        return False


def _share(count: int, total: int) -> float:
    return round(count / total, 4) if total else 0.0


def _top_counts(values: pd.Series, limit: int = 5) -> list[dict[str, Any]]:
    counts = values.value_counts(dropna=False).head(limit)
    out: list[dict[str, Any]] = []
    for value, count in counts.items():
        out.append(
            {
                "model_code": MISSING_LABEL if _is_missing(value) else str(value),
                "count": int(count),
            }
        )
    return out


def classify_model_code(model_code: Any) -> dict[str, Any]:
    """把单个 Model_Code 拆成五级产品维度。

    返回 ``model`` / ``project`` / ``powertrain`` / ``trim`` / ``suffix`` /
    ``status`` / ``issues``。``status`` 取值：

    - ``missing``：空值或纯空白；
    - ``invalid``：第一段不是有效车型（如 ``COM`` / ``DEL``）；
    - ``partial``：车型有效，但缺 project 或 powertrain（不猜测补齐）；
    - ``ok``：模型、项目、动力段均可解析。

    ``suffix`` 是 trim 之后的剩余 token（如 ``Steer`` / ``5Seat`` / ``UAE``），
    保留原样，不把它们误并入配置版本。解析只依赖 Model_Code，不使用 VIN。
    """
    if _is_missing(model_code) or str(model_code).strip() == "":
        return {
            "model_code": None,
            "model": None,
            "project": None,
            "powertrain": None,
            "trim": None,
            "suffix": None,
            "status": "missing",
            "issues": ("missing_model_code",),
        }

    code = str(model_code).strip()
    upper_tokens = [token.upper() for token in code.split("-")]
    result: dict[str, Any] = {
        "model_code": code,
        "model": None,
        "project": None,
        "powertrain": None,
        "trim": None,
        "suffix": None,
        "status": "ok",
        "issues": (),
    }
    tokens = code.split("-")
    model = upper_tokens[0]
    if model not in _VALID_MODELS:
        result["status"] = "invalid"
        result["issues"] = ("invalid_model_code",)
        return result

    issues: list[str] = []
    result["model"] = model
    index = 1

    if index < len(tokens) and _PROJECT_TOKEN_RE.match(upper_tokens[index]):
        result["project"] = f"{model}-{upper_tokens[index]}"
        index += 1
    else:
        issues.append("missing_project")

    # 全量字典里少量编码把 100AWD 写成 100-AWD，容量与驱动仍属同一个动力 token。
    if index < len(tokens) and _POWERTRAIN_RE.match(upper_tokens[index]):
        result["powertrain"] = upper_tokens[index]
        index += 1
    elif (
        index + 1 < len(tokens)
        and re.fullmatch(r"\d{2,3}", upper_tokens[index])
        and upper_tokens[index + 1] in _DRIVE_VALUES
    ):
        result["powertrain"] = upper_tokens[index] + upper_tokens[index + 1]
        result["powertrain_normalized"] = True
        index += 2
    elif index < len(tokens) and upper_tokens[index] in _DRIVE_VALUES:
        result["powertrain"] = upper_tokens[index]
        index += 1
    else:
        issues.append("missing_powertrain")

    if index < len(tokens):
        result["trim"] = tokens[index]
        index += 1
        if index < len(tokens):
            result["suffix"] = "-".join(tokens[index:])

    result["issues"] = tuple(issues)
    if issues:
        result["status"] = "partial"
    return result


def _normalise_filter(value: Any, label: str) -> tuple[list[str], str | None]:
    """把筛选参数规整成大写字符串列表；错误返回 ( [], message )。"""
    if value is None:
        return [], None
    if isinstance(value, str):
        raw_values: Iterable[Any] = [value]
    elif isinstance(value, Sequence) and not isinstance(value, (bytes, bytearray)):
        raw_values = value
    else:
        raw_values = [value]
    out: list[str] = []
    for raw in raw_values:
        if raw is None:
            continue
        text = str(raw).strip().upper()
        if text:
            out.append(text)
    return out, None if out else f"{label} 筛选不能为空字符串。"


def _normalise_group_by(group_by: Any) -> tuple[list[str] | None, str | None]:
    if group_by is None:
        return ["model_code"], None
    if isinstance(group_by, str):
        raw_values: list[Any] = [part.strip() for part in group_by.split(",") if part.strip()]
    elif isinstance(group_by, Sequence) and not isinstance(group_by, (bytes, bytearray)):
        raw_values = list(group_by)
    else:
        raw_values = [group_by]

    out: list[str] = []
    for raw in raw_values:
        key = _DIMENSION_ALIASES.get(str(raw).strip())
        if key is None:
            return None, (
                f"不支持的 group_by={raw!r}；可选 {', '.join(DIMENSION_ORDER)}，"
                "也可传列表做组合分布。"
            )
        if key not in out:
            out.append(key)
    if not out:
        return None, "group_by 不能为空。"
    return out, None


def _parse_as_of(as_of: Any) -> tuple[pd.Timestamp | None, str | None]:
    if as_of is None:
        return None, None
    try:
        stamp = pd.Timestamp(as_of)
    except (TypeError, ValueError):
        return None, f"as_of 不是有效日期：{as_of!r}"
    if pd.isna(stamp):
        return None, f"as_of 不是有效日期：{as_of!r}"
    return stamp.normalize(), None


def _infer_data_asof(frame: pd.DataFrame) -> tuple[str | None, str | None]:
    """用库存时间字段的最大值标记数据时点（仅在未传 as_of 时使用）。"""
    best = None
    best_column = None
    for column in (*TIME_COLS, "order_invoice_upload_time"):
        if column not in frame.columns:
            continue
        values = pd.to_datetime(frame[column], errors="coerce")
        if values.notna().any():
            latest = values.max()
            if best is None or latest > best:
                best = latest
                best_column = column
    if best is None:
        return None, None
    return best.date().isoformat(), best_column


def _find_column(frame: pd.DataFrame, candidates: Sequence[str]) -> str | None:
    for name in candidates:
        if name in frame.columns:
            return name
    return None


def _orders_from_inventory(inventory: pd.DataFrame) -> pd.DataFrame | None:
    """已计算库存表的开票时间可以直接组成最小的订单输入。"""
    column = None
    for candidate in ("invoice_upload_time", "order_invoice_upload_time"):
        if candidate in inventory.columns:
            column = candidate
            break
    if column is None:
        return None
    orders = pd.DataFrame(
        {
            "vin": inventory["vin"].to_numpy(),
            "invoice_upload_time": inventory[column].to_numpy(),
        }
    )
    return orders


def _prepare_orders(
    orders: pd.DataFrame | None, inventory: pd.DataFrame
) -> tuple[pd.DataFrame | None, str | None]:
    if orders is None:
        orders = _orders_from_inventory(inventory)
    if orders is None:
        return None, None
    if not isinstance(orders, pd.DataFrame):
        return None, "orders 必须是 DataFrame（含 vin / invoice_upload_time）。"
    missing = [column for column in ("vin", "invoice_upload_time") if column not in orders.columns]
    if missing:
        return None, f"orders 缺少字段: {missing}"
    orders = orders.copy()
    if "owner_identity_no" not in orders.columns:
        orders["owner_identity_no"] = pd.NA
    return orders, None


def _prepare_classified(
    inventory: pd.DataFrame,
    scope: str,
    as_of: pd.Timestamp | None,
    orders: pd.DataFrame | None,
) -> tuple[pd.DataFrame | None, str | None]:
    """调用现有库存算子得到 physical_position / is_dc_domestic_uninvoiced。"""
    if scope == "all":
        return inventory.copy(), None

    # 已经由 dealer_unsold_inventory.compute 计算过的表可直接使用；as_of 历史
    # 回放需要原始时间戳，不能直接复用当前的二值标志。
    precomputed = {
        "physical_position",
        "is_dc_domestic_uninvoiced",
    }.issubset(inventory.columns)
    if as_of is None and precomputed:
        return inventory.copy(), None

    if scope in ("domestic_dc", "core") and "bloc_name" not in inventory.columns:
        return None, "国内 DC 在库 / 核心库存需要 inventory.bloc_name 字段。"

    # 历史 as_of 回放需要在原始时间戳上重算；先去掉上一次 compute 的派生列，
    # 否则 order_invoice_upload_time 会在 merge 中变成 _x/_y，导致开票时间丢失。
    work = inventory.drop(
        columns=[column for column in _DERIVED_INVENTORY_COLUMNS if column in inventory.columns]
    ).copy()
    missing_time = [column for column in TIME_COLS if column not in work.columns]
    if any(column in work.columns for column in _REQUIRED_CLASSIFICATION_COLUMNS):
        for column in missing_time:
            work[column] = pd.NaT
    else:
        missing_required = [
            column for column in _REQUIRED_CLASSIFICATION_COLUMNS if column not in work.columns
        ]
        if missing_required:
            return None, f"inventory 缺少复用库存算子所需字段: {missing_required}"

    if scope == "core" and orders is None:
        # 没有开票信息时不能把「国内 DC 在库」误当成「未开票」。
        return None, (
            "scope='core' 需要开票信息：请传入 orders（含 vin、invoice_upload_time），"
            "或在 inventory 中提供 invoice_upload_time / order_invoice_upload_time，"
            "或传入已由 dealer_unsold_inventory.compute 计算过的表。"
        )

    try:
        classified = compute_dealer_unsold_inventory(work, orders)
    except (KeyError, ValueError, TypeError) as exc:
        return None, f"调用 dealer_unsold_inventory.compute 失败: {exc!r}"
    return classified, None


def _scope_mask(classified: pd.DataFrame, scope: str, as_of: pd.Timestamp | None) -> pd.Series:
    """在 compute 结果上选出库存范围；as_of 不为空时按日终快照回放。"""
    if scope == "all":
        return pd.Series(True, index=classified.index, dtype=bool)

    domestic = ~classified["bloc_name"].isin(_OVERSEAS_GROUPS)

    if as_of is None:
        if scope == "dc":
            return classified["physical_position"].eq("DC内")
        if scope == "domestic_dc":
            return classified["physical_position"].eq("DC内") & domestic
        return classified["is_dc_domestic_uninvoiced"].eq(1)

    observation_end = as_of + pd.Timedelta(days=1)
    arrival = pd.to_datetime(classified["real_in_dc_time"], errors="coerce")
    exit_dc = pd.to_datetime(classified["out_delivery_center_time"], errors="coerce")
    invoice = pd.to_datetime(classified["order_invoice_upload_time"], errors="coerce")
    dc = (
        arrival.notna()
        & (arrival < observation_end)
        & (exit_dc.isna() | (exit_dc >= observation_end))
    )
    if scope == "dc":
        return dc
    if scope == "domestic_dc":
        return dc & domestic
    return dc & domestic & (invoice.isna() | (invoice >= observation_end))


def _attach_parsed(inventory: pd.DataFrame) -> pd.DataFrame:
    """把 Model_Code 拆解结果作为内部列附到库存表上。"""
    parsed_rows = [classify_model_code(value) for value in inventory["_model_code"].tolist()]
    parsed = pd.DataFrame(
        [
            {
                "_model": row["model"],
                "_project": row["project"],
                "_powertrain": row["powertrain"],
                "_trim": row["trim"],
                "_trim_suffix": row["suffix"],
                "_parse_status": row["status"],
                "_parse_issues": row["issues"],
                "_powertrain_normalized": bool(row.get("powertrain_normalized", False)),
            }
            for row in parsed_rows
        ],
        index=inventory.index,
    )
    return pd.concat([inventory, parsed], axis=1)


def _dimension_column(dimension: str) -> str:
    return f"_{dimension}"


def _label_series(frame: pd.DataFrame, dimension: str) -> pd.Series:
    """给分布图的分组值补上显式的空值/异常标签（不从分母中删除）。"""
    values = frame[dimension].astype("object").copy()
    if dimension.lstrip("_") == "model_code":
        # 完整配置分布要保留 DEL / COM 这些原始异常编码，不能把两者合并。
        return values.where(values.notna(), MISSING_LABEL).astype(str)
    status = frame["_parse_status"]
    values = values.where(values.notna(), MISSING_LABEL)
    values = values.mask(status.eq("invalid"), INVALID_LABEL)
    values = values.mask(status.eq("missing"), MISSING_LABEL)
    return values.astype(str)


def _distribution_rows(
    frame: pd.DataFrame,
    dimension: str,
    total: int,
) -> list[dict[str, Any]]:
    labelled = _label_series(frame, dimension)
    if frame.empty:
        return []
    counts = labelled.value_counts(dropna=False)
    rows: list[dict[str, Any]] = []
    for value, count in counts.items():
        rows.append(
            {
                dimension: str(value),
                "count": int(count),
                "share": _share(int(count), total),
            }
        )
    rows.sort(key=lambda row: (-row["count"], row[dimension]))
    return rows


def _model_code_rows(frame: pd.DataFrame, total: int) -> list[dict[str, Any]]:
    if frame.empty:
        return []
    work = frame.copy()
    work["_model_code_label"] = _label_series(work, "_model_code")
    work["_model_label"] = _label_series(work, "_model")
    work["_project_label"] = _label_series(work, "_project")
    work["_powertrain_label"] = _label_series(work, "_powertrain")
    work["_trim_label"] = _label_series(work, "_trim")

    grouped = work.groupby("_model_code_label", sort=False)
    rows: list[dict[str, Any]] = []
    for label, group in grouped:
        first = group.iloc[0]
        rows.append(
            {
                "model_code": str(label),
                "model": str(first["_model_label"]),
                "project": str(first["_project_label"]),
                "powertrain": str(first["_powertrain_label"]),
                "trim": str(first["_trim_label"]),
                "classification_status": str(first["_parse_status"]),
                "count": int(len(group)),
                "share": _share(int(len(group)), total),
            }
        )
    rows.sort(key=lambda row: (-row["count"], row["model_code"]))
    return rows


def _combination_rows(frame: pd.DataFrame, dims: list[str], total: int) -> list[dict[str, Any]]:
    if frame.empty:
        return []
    labelled = pd.DataFrame(
        {dimension: _label_series(frame, _dimension_column(dimension)) for dimension in dims}
    )
    grouped = labelled.groupby(dims, sort=False, dropna=False)
    counts = grouped.size().reset_index(name="_count")
    rows: list[dict[str, Any]] = []
    for record in counts.to_dict("records"):
        count = int(record.pop("_count"))
        row = {dimension: str(record[dimension]) for dimension in dims}
        row["count"] = count
        row["share"] = _share(count, total)
        rows.append(row)
    rows.sort(key=lambda row: (-row["count"], tuple(row[d] for d in dims)))
    return rows


def _coverage_row(
    dimension: str,
    covered: int,
    total: int,
    **extra: Any,
) -> dict[str, Any]:
    row = {
        "category": "classification_coverage",
        "category_label": "分类覆盖率",
        "check": f"coverage_{dimension}",
        "dimension": dimension,
        "weighting": "vehicle_count",
        "count": int(covered),
        "total": int(total),
        "share": _share(int(covered), int(total)),
    }
    row.update(extra)
    return row


def _quality_rows(
    frame: pd.DataFrame,
    scope_total: int,
    duplicate_vin_rows: int,
    invalid_vin_rows: int,
) -> list[dict[str, Any]]:
    """质量：空值、异常编码、分类覆盖率、VIN 交叉核查。"""
    rows: list[dict[str, Any]] = []
    if scope_total == 0:
        return rows

    status = frame["_parse_status"]
    missing_mask = status.eq("missing")
    invalid_mask = status.eq("invalid")
    partial_mask = status.eq("partial")
    missing_project = frame["_parse_issues"].map(lambda values: "missing_project" in values)
    missing_powertrain = frame["_parse_issues"].map(lambda values: "missing_powertrain" in values)
    normalised_powertrain = frame["_powertrain_normalized"].astype(bool)

    rows.append(
        {
            "category": "missing",
            "category_label": "空值",
            "check": "model_code_missing",
            "count": int(missing_mask.sum()),
            "total": scope_total,
            "share": _share(int(missing_mask.sum()), scope_total),
        }
    )
    invalid_rows = frame.loc[invalid_mask, "_model_code"]
    rows.append(
        {
            "category": "invalid_code",
            "category_label": "异常编码",
            "check": "model_code_invalid",
            "count": int(invalid_mask.sum()),
            "total": scope_total,
            "share": _share(int(invalid_mask.sum()), scope_total),
            "detail": {"examples": _top_counts(invalid_rows)},
        }
    )
    rows.append(
        {
            "category": "invalid_code",
            "category_label": "异常编码",
            "check": "model_code_partial",
            "count": int(partial_mask.sum()),
            "total": scope_total,
            "share": _share(int(partial_mask.sum()), scope_total),
            "detail": {
                "missing_project": int(missing_project.sum()),
                "missing_powertrain": int(missing_powertrain.sum()),
                "examples": _top_counts(frame.loc[partial_mask, "_model_code"]),
            },
        }
    )
    rows.append(
        {
            "category": "invalid_code",
            "category_label": "异常编码",
            "check": "powertrain_normalized",
            "count": int(normalised_powertrain.sum()),
            "total": scope_total,
            "share": _share(int(normalised_powertrain.sum()), scope_total),
            "detail": {"examples": _top_counts(frame.loc[normalised_powertrain, "_model_code"])},
        }
    )
    if duplicate_vin_rows:
        rows.append(
            {
                "category": "dedupe",
                "category_label": "VIN 去重",
                "check": "duplicate_vin_rows_removed",
                "count": int(duplicate_vin_rows),
                "total": int(scope_total + duplicate_vin_rows),
                "share": _share(int(duplicate_vin_rows), int(scope_total + duplicate_vin_rows)),
                "detail": "按 VIN 去重，保留最后一条；总数以去重后为分母。",
            }
        )
    if invalid_vin_rows:
        rows.append(
            {
                "category": "invalid_vin",
                "category_label": "VIN 空值",
                "check": "invalid_vin_rows",
                "count": int(invalid_vin_rows),
                "total": int(scope_total + invalid_vin_rows),
                "share": _share(int(invalid_vin_rows), int(scope_total + invalid_vin_rows)),
            }
        )

    for dimension in ("model", "project", "powertrain", "trim"):
        covered = frame[f"_{dimension}"].notna().sum()
        rows.append(_coverage_row(dimension, int(covered), scope_total))
    full_structure = frame["_parse_status"].eq("ok").sum()
    rows.append(_coverage_row("model+project+powertrain", int(full_structure), scope_total))
    present_code = (~missing_mask).sum()
    rows.append(_coverage_row("model_code", int(present_code), scope_total))

    vin_series = frame["_vin_series"]
    comparable = frame["_model"].notna() & vin_series.notna()
    match = comparable & frame["_model"].eq(vin_series)
    mismatch = comparable & frame["_model"].ne(vin_series)
    unavailable = vin_series.isna()
    model_unavailable = frame["_model"].isna()

    rows.append(
        {
            "category": "vin_cross_check",
            "category_label": "VIN交叉核查",
            "check": "vin_series_match",
            "count": int(match.sum()),
            "total": int(comparable.sum()),
            "share": _share(int(match.sum()), int(comparable.sum())),
        }
    )
    rows.append(
        {
            "category": "vin_cross_check",
            "category_label": "VIN交叉核查",
            "check": "vin_series_mismatch",
            "count": int(mismatch.sum()),
            "total": int(comparable.sum()),
            "share": _share(int(mismatch.sum()), int(comparable.sum())),
            "detail": {
                "examples": _top_counts(
                    frame.loc[mismatch, "_model_code"],
                ),
                "by_vin_series": {
                    str(key): int(value)
                    for key, value in vin_series[mismatch].value_counts().items()
                },
            },
        }
    )
    rows.append(
        {
            "category": "vin_cross_check",
            "category_label": "VIN交叉核查",
            "check": "vin_series_unavailable",
            "count": int(unavailable.sum()),
            "total": scope_total,
            "share": _share(int(unavailable.sum()), scope_total),
            "detail": "VIN 无法由 vin_decoder 识别车系。",
        }
    )
    rows.append(
        {
            "category": "vin_cross_check",
            "category_label": "VIN交叉核查",
            "check": "model_code_unavailable_for_vin_check",
            "count": int(model_unavailable.sum()),
            "total": scope_total,
            "share": _share(int(model_unavailable.sum()), scope_total),
            "detail": "Model_Code 为空或异常，无法与 VIN 车系比较。",
        }
    )
    return rows


def _attach_vin_series(frame: pd.DataFrame) -> pd.DataFrame:
    """VIN 车系只作交叉核查：一列辅助值，不覆盖 Model_Code 解析结果。"""
    frame = frame.copy()
    frame["_vin_series"] = frame["vin"].map(
        lambda vin: decode_vin(vin).get("series") if isinstance(vin, str) else None
    )
    return frame


def _exception_rows(frame: pd.DataFrame) -> list[dict[str, Any]]:
    """保留 VIN 车系与 Model_Code 车系不一致的逐 VIN 异常清单。

    分类结果仍以 Model_Code 为准；这里只列异常，不做任何回填或自动修正。
    """
    mismatch = (
        frame["_model"].notna()
        & frame["_vin_series"].notna()
        & frame["_model"].ne(frame["_vin_series"])
    )
    if not mismatch.any():
        return []
    out = frame.loc[mismatch, ["vin", "_model_code", "_model", "_vin_series"]].copy()
    out = out.rename(
        columns={
            "_model_code": "model_code",
            "_model": "model_from_model_code",
            "_vin_series": "model_from_vin",
        }
    )
    out["exception_type"] = "vin_series_mismatch"
    out["resolution"] = "kept_model_code_not_auto_corrected"
    out = out.sort_values(["model_code", "vin"], kind="stable")
    return [
        {
            "vin": str(row["vin"]),
            "model_code": str(row["model_code"]),
            "model_from_model_code": str(row["model_from_model_code"]),
            "model_from_vin": str(row["model_from_vin"]),
            "exception_type": str(row["exception_type"]),
            "resolution": str(row["resolution"]),
        }
        for _, row in out.iterrows()
    ]


def _coverage_summary(
    frame: pd.DataFrame,
    quality_rows: list[dict[str, Any]],
    scope_total: int,
) -> dict[str, Any]:
    """按 VIN 去重后的车辆数加权汇总分类覆盖率，并附编码字典的未加权计数。"""
    dimensions: dict[str, dict[str, Any]] = {}
    for row in quality_rows:
        if row.get("category") == "classification_coverage":
            dimensions[row["dimension"]] = {
                "covered": int(row["count"]),
                "total": int(row["total"]),
                "share": float(row["share"]),
            }

    code_frame = frame.loc[frame["_model_code"].notna()].drop_duplicates("_model_code")
    code_status = code_frame["_parse_status"].value_counts()
    unique_total = int(len(code_frame))
    full = int(code_status.get("ok", 0))
    return {
        "weighting": "vehicle_count",
        "total_vehicles": int(scope_total),
        "dimensions": dimensions,
        "unique_model_code_counts": {
            "total": unique_total,
            "fully_parsed": full,
            "partial": int(code_status.get("partial", 0)),
            "invalid": int(code_status.get("invalid", 0)),
            "fully_parsed_share": _share(full, unique_total),
            "vehicle_weighted_fully_parsed_share": dimensions.get(
                "model+project+powertrain", {}
            ).get("share"),
        },
    }


def run_inventory_distribution(
    inventory: pd.DataFrame,
    scope: str = "core",
    model: str | Sequence[str] | None = None,
    project: str | Sequence[str] | None = None,
    group_by: str | Sequence[str] = "model_code",
    as_of: str | pd.Timestamp | None = None,
    *,
    orders: pd.DataFrame | None = None,
) -> dict[str, Any]:
    """按 Model_Code 做库存分布，固定返回 summary + 四类标准行。

    Parameters
    ----------
    inventory:
        ``delivery_inventory`` 的字段结构（vin / Model_Code / bloc_name /
        时间字段）；也可接已由 ``dealer_unsold_inventory.compute`` 计算过的表。
    scope:
        ``all`` / ``dc`` / ``domestic_dc`` / ``core``（默认核心库存）。
    model, project:
        用 Model_Code 解析出的维度筛选，大小写不敏感。不会用 VIN 的车系
        回填空值；``model="LS9"`` 不包含 Model_Code 为空的 VIN-LS9 车辆。
    group_by:
        单个维度或维度列表；维度为 ``model`` / ``project`` / ``powertrain`` /
        ``trim`` / ``model_code``。动态结果在 ``group_rows``。
    as_of:
        可选的观察日（含当日，日终快照）。为 None 时使用当前快照。
    orders:
        可选订单表（vin / invoice_upload_time）用于核心库存的未开票判断；
        也可在 inventory 中自带开票时间或传入已计算库存表。
    """
    if inventory is None or not isinstance(inventory, pd.DataFrame) or inventory.empty:
        return _error("no_inventory_data", "inventory 不能为空，且必须是 DataFrame。")

    scope_key = _SCOPE_ALIASES.get(str(scope).strip())
    if scope_key is None:
        return _error(
            "invalid_scope",
            f"scope={scope!r} 无效；可选 {', '.join(SCOPE_ORDER)}。",
        )

    dims, error = _normalise_group_by(group_by)
    if error:
        return _error("invalid_group_by", error)
    assert dims is not None

    model_values, error = _normalise_filter(model, "model")
    if error:
        return _error("invalid_model_filter", error)
    project_values, error = _normalise_filter(project, "project")
    if error:
        return _error("invalid_project_filter", error)

    as_of_day, error = _parse_as_of(as_of)
    if error:
        return _error("invalid_as_of", error)

    work = inventory.copy()
    vin_column = _find_column(work, ("vin", "VIN", "Vin"))
    if vin_column is None:
        return _error("missing_inventory_fields", "inventory 缺少 vin 字段。")
    if vin_column != "vin":
        work = work.rename(columns={vin_column: "vin"})

    model_code_column = _find_column(work, ("Model_Code", "model_code", "modelcode"))
    if model_code_column is None:
        return _error("missing_inventory_fields", "inventory 缺少 Model_Code 字段。")
    work["_model_code"] = work[model_code_column]

    input_rows = int(len(work))
    vin_key = work["vin"].astype("string").str.strip().str.upper()
    invalid_vin = vin_key.isna() | vin_key.eq("")
    invalid_vin_rows = int(invalid_vin.sum())
    work = work.loc[~invalid_vin].copy()
    work["_vin_key"] = vin_key.loc[~invalid_vin].to_numpy()

    duplicate_vin_rows = int(work.duplicated(subset="_vin_key").sum())
    if duplicate_vin_rows:
        work = work.drop_duplicates(subset="_vin_key", keep="last").reset_index(drop=True)
    else:
        work = work.reset_index(drop=True)

    if work.empty:
        return _error("no_valid_inventory", "inventory 没有可用的 VIN。")

    if as_of_day is not None:
        data_asof = as_of_day.date().isoformat()
        data_asof_column = "as_of_argument"
    else:
        data_asof, data_asof_column = _infer_data_asof(work)

    orders_prepared, error = _prepare_orders(orders, work)
    if error:
        return _error("invalid_orders", error)

    classified, error = _prepare_classified(work, scope_key, as_of_day, orders_prepared)
    if error:
        # 统一把「缺少核心所需的开票数据」暴露为可识别的错误码。
        if scope_key == "core" and orders_prepared is None:
            return _error("invoice_data_required", error)
        return _error("missing_inventory_fields", error)
    assert classified is not None

    mask = _scope_mask(classified, scope_key, as_of_day)
    scope_frame = classified.loc[mask].copy()
    scope_total = int(len(scope_frame))
    if scope_total == 0:
        return {
            "type": TYPE,
            "error": None,
            "summary": {
                "as_of": as_of_day.strftime("%Y-%m-%d") if as_of_day is not None else data_asof,
                "data_asof": data_asof,
                "data_asof_column": data_asof_column,
                "scope": scope_key,
                "scope_label": SCOPE_LABELS[scope_key],
                "scope_definition": SCOPE_DEFINITIONS[scope_key],
                "total": 0,
                "scope_total": 0,
                "unit": "台",
                "dedupe": "vin",
                "input_rows": input_rows,
                "duplicate_vin_rows_removed": duplicate_vin_rows,
                "invalid_vin_rows": invalid_vin_rows,
                "filters": {"model": model_values, "project": project_values},
                "group_by": dims,
                "quality_basis": "scope_total before model/project filters",
                "classification_coverage": {
                    "weighting": "vehicle_count",
                    "total_vehicles": 0,
                    "dimensions": {},
                    "unique_model_code_counts": {
                        "total": 0,
                        "fully_parsed": 0,
                        "partial": 0,
                        "invalid": 0,
                        "fully_parsed_share": 0.0,
                        "vehicle_weighted_fully_parsed_share": None,
                    },
                },
            },
            "model_rows": [],
            "project_rows": [],
            "model_code_rows": [],
            "quality_rows": [],
            "group_rows": [],
            "exception_rows": [],
        }

    scope_frame = _attach_parsed(scope_frame)
    scope_frame = _attach_vin_series(scope_frame)
    quality_rows = _quality_rows(scope_frame, scope_total, duplicate_vin_rows, invalid_vin_rows)
    coverage_summary = _coverage_summary(scope_frame, quality_rows, scope_total)
    exception_rows = _exception_rows(scope_frame)

    filtered = scope_frame
    if model_values:
        filtered = filtered.loc[
            filtered["_model"].notna()
            & filtered["_model"].astype(str).str.upper().isin(model_values)
        ]
    if project_values:
        filtered = filtered.loc[
            filtered["_project"].notna()
            & filtered["_project"].astype(str).str.upper().isin(project_values)
        ]
    total = int(len(filtered))

    model_rows = _distribution_rows(filtered, "_model", total)
    project_rows = _distribution_rows(filtered, "_project", total)
    model_code_rows = _model_code_rows(filtered, total)
    group_rows = _combination_rows(filtered, dims, total)

    # 统一把内部维度名换回对外名称。
    for rows in (model_rows,):
        for row in rows:
            row["model"] = row.pop("_model")
    for rows in (project_rows,):
        for row in rows:
            row["project"] = row.pop("_project")
    for row in group_rows:
        for dimension in dims:
            if dimension == "_model":
                row["model"] = row.pop("_model")

    summary = {
        "as_of": as_of_day.strftime("%Y-%m-%d") if as_of_day is not None else data_asof,
        "data_asof": data_asof,
        "data_asof_column": data_asof_column,
        "scope": scope_key,
        "scope_label": SCOPE_LABELS[scope_key],
        "scope_definition": SCOPE_DEFINITIONS[scope_key],
        "total": total,
        "scope_total": scope_total,
        "unit": "台",
        "dedupe": "vin",
        "input_rows": input_rows,
        "duplicate_vin_rows_removed": duplicate_vin_rows,
        "invalid_vin_rows": invalid_vin_rows,
        "filters": {"model": model_values, "project": project_values},
        "group_by": dims,
        "quality_basis": "scope_total before model/project filters",
        "classification_coverage": coverage_summary,
    }
    return {
        "type": TYPE,
        "error": None,
        "summary": summary,
        "model_rows": model_rows,
        "project_rows": project_rows,
        "model_code_rows": model_code_rows,
        "quality_rows": quality_rows,
        "group_rows": group_rows,
        "exception_rows": exception_rows,
    }
