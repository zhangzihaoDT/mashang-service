"""库存结构只读 Business Job。

入口：

    python -m jobs.cli --job inventory_distribution \
        --job-param 'request={"scope":"core","model":"LS9","group_by":"model_code"}'

也可以直接调用：

    python -m jobs.inventory_distribution --request '{"scope":"core"}'

request 为 JSON 对象；允许字段：

- ``scope``: all / dc / domestic_dc / core（默认 core）
- ``model``: 字符串或字符串数组，按 Model_Code 的车型段筛选
- ``project``: 字符串或字符串数组，如 ``LS9-M1``
- ``group_by``: 单个维度或数组，可选 model / project / powertrain / trim /
  model_code（默认 model_code）
- ``as_of``: 可选观察日 ``YYYY-MM-DD``，按日终历史快照回放

本 Job 不写生产数据、不改登记表、不发送消息；只读交付-库存与订单快照，返回
标准 Result Contract。数据质量问题（空值、异常编码、VIN 冲突等）放在
``result.quality_rows`` / ``result.exception_rows``，不会被静默修正。
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import pandas as pd

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from jobs.result_contract import build_error_contract, build_success_contract
from operators.inventory_distribution import DIMENSION_ORDER, run_inventory_distribution

REPO_ROOT = Path(__file__).resolve().parents[1]
INVENTORY_PATH = REPO_ROOT / "data" / "production" / "delivery_inventory.parquet"
ORDER_PATH = REPO_ROOT / "data" / "production" / "order_data.parquet"

ALLOWED_REQUEST_FIELDS = frozenset({"scope", "model", "project", "group_by", "as_of"})


def _error_contract(message: str, request: dict[str, Any] | None = None) -> dict[str, Any]:
    return build_error_contract(
        script="jobs/inventory_distribution.py",
        command="python -m jobs.inventory_distribution --request <json>",
        error_message=message,
        scope={
            "data_source": "data/production/delivery_inventory.parquet + data/production/order_data.parquet",
            "filters": request or {},
            "metric_definition": "库存结构查询（见 operators/inventory_distribution.py）",
        },
    )


def _load_frames() -> tuple[pd.DataFrame, pd.DataFrame]:
    inventory = pd.read_parquet(INVENTORY_PATH)
    orders = pd.read_parquet(ORDER_PATH)
    return inventory, orders


def build_inventory_distribution_contract(
    request: dict[str, Any],
    *,
    inventory: pd.DataFrame | None = None,
    orders: pd.DataFrame | None = None,
) -> dict[str, Any]:
    """根据 request 运行库存分布算子并包装成 Result Contract（可注入测试数据）。"""
    if not isinstance(request, dict):
        return _error_contract("request 必须是 JSON 对象。")
    unknown = sorted(set(request) - ALLOWED_REQUEST_FIELDS)
    if unknown:
        return _error_contract(
            f"request 含不支持的字段: {unknown}; 允许: {sorted(ALLOWED_REQUEST_FIELDS)}",
            request,
        )
    if inventory is None or orders is None:
        try:
            default_inventory, default_orders = _load_frames()
        except Exception as exc:
            return _error_contract(f"无法读取库存/订单数据: {exc}")
        inventory = default_inventory if inventory is None else inventory
        orders = default_orders if orders is None else orders

    result = run_inventory_distribution(
        inventory,
        scope=request.get("scope", "core"),
        model=request.get("model"),
        project=request.get("project"),
        group_by=request.get("group_by", "model_code"),
        as_of=request.get("as_of"),
        orders=orders,
    )
    if result.get("error"):
        return _error_contract(
            f"{result.get('error')}: {result.get('message', '')}".strip(),
            request,
        )

    summary = result["summary"]
    result_payload = {
        "summary": summary,
        "model_rows": result["model_rows"],
        "project_rows": result["project_rows"],
        "model_code_rows": result["model_code_rows"],
        "quality_rows": result["quality_rows"],
        "group_rows": result["group_rows"],
        "exception_rows": result.get("exception_rows", []),
    }
    scope = {
        "data_source": "data/production/delivery_inventory.parquet + data/production/order_data.parquet",
        "time_window": {
            "type": "snapshot",
            "as_of": summary.get("as_of"),
            "data_asof": summary.get("data_asof"),
        },
        "filters": {
            "scope": summary.get("scope"),
            "model": summary.get("filters", {}).get("model", []),
            "project": summary.get("filters", {}).get("project", []),
            "group_by": summary.get("group_by", []),
        },
        "metric_definition": (
            f"{summary.get('scope_label', '')}：{summary.get('scope_definition', '')}；"
            "按 VIN 去重；产品维度严格按 Model_Code 分类，VIN 车系只作辅助核查。"
        ),
    }
    followup_context = {
        "metric": "inventory_distribution",
        "scope": summary.get("scope"),
        "as_of": summary.get("as_of"),
        "available_dimensions": list(DIMENSION_ORDER),
        "group_by": summary.get("group_by", []),
        "filters": summary.get("filters", {}),
        "top_entities": [
            {
                "field": "model",
                "value": row["model"],
                "metrics": {"count": row["count"], "share": row["share"]},
            }
            for row in result["model_rows"][:5]
        ],
        "exception_rows_count": len(result.get("exception_rows", [])),
        "quality_row_count": len(result["quality_rows"]),
    }

    warnings: list[str] = []
    quality = {row["check"]: row for row in result["quality_rows"]}
    for check, text in (
        ("model_code_missing", "Model_Code 为空"),
        ("model_code_invalid", "Model_Code 异常编码"),
        ("model_code_partial", "Model_Code 结构不完整"),
    ):
        count = int(quality.get(check, {}).get("count", 0))
        if count:
            warnings.append(f"{text} {count} 台，已保留在 quality_rows 中。")
    mismatch = int(quality.get("vin_series_mismatch", {}).get("count", 0))
    if mismatch:
        warnings.append(
            f"VIN 车系与 Model_Code 不一致 {mismatch} 台，保留在 exception_rows，未自动修正。"
        )

    return build_success_contract(
        script="jobs/inventory_distribution.py",
        command="python -m jobs.inventory_distribution --request <json>",
        scope=scope,
        result=result_payload,
        followup_context=followup_context,
        warnings=warnings,
    )


def parse_request(raw: str | None) -> dict[str, Any]:
    if raw is None or not str(raw).strip():
        return {}
    try:
        value = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError(f"request 不是有效 JSON: {exc}") from exc
    if not isinstance(value, dict):
        raise ValueError("request 必须是 JSON 对象。")
    return value


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="库存结构只读 Business Job")
    parser.add_argument("--request", default="{}", help="JSON 对象字符串")
    args = parser.parse_args(argv)
    try:
        request = parse_request(args.request)
    except ValueError as exc:
        contract = _error_contract(str(exc))
        print(json.dumps(contract, ensure_ascii=False))
        return 1

    contract = build_inventory_distribution_contract(request)
    print(json.dumps(contract, ensure_ascii=False))
    return 0 if contract.get("status") == "success" else 1


if __name__ == "__main__":
    raise SystemExit(main())
