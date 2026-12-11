#!/usr/bin/env python3
"""Read-only automotive sales queries over local TP&MIX-ways Parquet files."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shlex
import stat
import sys
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

import duckdb

SCRIPT = "scripts/automotive_query.py"
SCRIPT_DIR = Path(__file__).resolve().parent
CATALOG_PATH = SCRIPT_DIR / "query_catalog.json"
CATALOG = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
LOCAL_ASSET = Path("dataset/TP&MIX-ways")
LOCAL_REGISTRY = LOCAL_ASSET / "registry/tp_and_mix_ways_tables.json"
SERVICE_ROOT = SCRIPT_DIR.joinpath("../../../..").resolve()
LOCAL_SOURCE = {
    "mode": "service-local",
    "dataset": "tp_and_mix_ways",
    "registry_path": LOCAL_REGISTRY.as_posix(),
}
TABLES: dict[str, dict[str, Any]] = CATALOG["tables"]
QUERIES: dict[str, dict[str, Any]] = CATALOG["queries"]
MONTH_PATTERN = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
NUMERIC_TYPES = ("INT", "UINT", "HUGEINT", "FLOAT", "DOUBLE", "DECIMAL")


class QueryFailure(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="automotive-query",
        description="只读查询 Service 本地 TP&MIX-ways 乘用车上险数据。",
    )
    parser.add_argument("--query", required=True, choices=QUERIES)
    parser.add_argument("--month", help="查询月份 YYYY-MM")
    parser.add_argument("--start-month", help="趋势起始月份 YYYY-MM（包含）")
    parser.add_argument("--end-month", help="趋势结束月份 YYYY-MM（包含）")
    parser.add_argument("--topic", help="sales_trend 主题：market/brand/model/geo/price/product")
    parser.add_argument("--brand", help="品牌名称")
    parser.add_argument("--model", help="车型名称")
    parser.add_argument("--energy", help="动力代码：BEV/PHEV/EREV/FCEV/NEV/OTHER")
    parser.add_argument("--region", help="区域名称（region_group）")
    parser.add_argument("--province", help="省份")
    parser.add_argument("--city", help="城市")
    parser.add_argument("--price-band", help="价格带值")
    parser.add_argument("--price-grain", choices=["5w", "10w"], default="5w")
    parser.add_argument("--segment", help="上汽细分市场")
    parser.add_argument("--dimension", help="结果分组字段")
    parser.add_argument("--limit", type=int, default=10, help="排名返回数量，默认 10")
    parser.add_argument("--format", choices=["json", "terminal"], default="json")
    return parser


def _fail(code: str, message: str) -> None:
    raise QueryFailure(code, message)


def _parse_month(value: str, label: str) -> str:
    if not MONTH_PATTERN.fullmatch(value):
        _fail("INVALID_PARAMETER", f"{label} 必须使用 YYYY-MM 格式：{value}")
    return value


def _validate_args(parser: argparse.ArgumentParser, args: argparse.Namespace) -> None:
    if args.limit < 1:
        parser.error("--limit 必须大于 0")
    if args.month and (args.start_month or args.end_month):
        parser.error("--month 不能与 --start-month / --end-month 同时使用")
    if bool(args.start_month) != bool(args.end_month):
        parser.error("--start-month 和 --end-month 必须同时提供")

    try:
        if args.month:
            args.month = _parse_month(args.month, "--month")
        if args.start_month:
            args.start_month = _parse_month(args.start_month, "--start-month")
            args.end_month = _parse_month(args.end_month, "--end-month")
            if args.start_month > args.end_month:
                parser.error("--start-month 不能晚于 --end-month")
    except QueryFailure as exc:
        parser.error(exc.message)

    definition = QUERIES[args.query]
    if args.query == "dataset_status":
        return
    if args.query == "sales_trend":
        topics = definition["topics"]
        if args.topic not in topics:
            parser.error(f"sales_trend 必须提供有效 --topic：{', '.join(topics)}")
    for field in definition.get("required", []):
        if not getattr(args, field, None):
            parser.error(f"{args.query} 必须提供 --{field.replace('_', '-')}")
    required_any = definition.get("required_any", [])
    if required_any and not any(
        all(getattr(args, field, None) for field in option_set)
        for option_set in required_any
    ):
        parser.error(f"{args.query} 缺少必需时间参数：{required_any}")
    if args.query == "market_overview" and args.energy:
        parser.error("market_overview 返回完整动力结构，不接受 --energy 预过滤")


def _parse_datetime(value: Any, label: str) -> datetime:
    if not isinstance(value, str) or not value.strip():
        _fail("DATA_VERSION_UNVERIFIED", f"本地 registry 缺少 {label}")
    normalized = value.strip()
    if normalized.endswith("Z"):
        normalized = normalized[:-1] + "+00:00"
    try:
        return datetime.fromisoformat(normalized)
    except ValueError:
        _fail("DATA_VERSION_UNVERIFIED", f"{label} 不是可识别的 ISO 日期时间：{value}")


def _local_fingerprint(relative: Path, missing_code: str) -> tuple[int, int, int, int, int]:
    path = SERVICE_ROOT / relative
    try:
        metadata = path.stat()
        if path.resolve() != path or not stat.S_ISREG(metadata.st_mode):
            _fail("DATA_VERSION_UNVERIFIED", f"本地资产路径不符合约定：{relative}")
    except OSError:
        _fail(missing_code, f"本地资产不可读：{relative}")
    return (metadata.st_dev, metadata.st_ino, metadata.st_size,
            metadata.st_mtime_ns, metadata.st_ctime_ns)


def _check_local_update() -> None:
    if (SERVICE_ROOT / LOCAL_ASSET / "staging/.update.lock").exists():
        _fail("DATASET_BUSY", "TP&MIX-ways 正在更新，请在更新完成后重试")


def _local_inputs(tables: list[str]) -> tuple[dict[str, Any], dict[str, dict[str, Any]], dict]:
    _check_local_update()
    fingerprints = {LOCAL_REGISTRY: _local_fingerprint(LOCAL_REGISTRY, "DATA_VERSION_UNVERIFIED")}
    try:
        registry_bytes = (SERVICE_ROOT / LOCAL_REGISTRY).read_bytes()
        registry = json.loads(registry_bytes)
    except (OSError, ValueError):
        _fail("DATA_VERSION_UNVERIFIED", "TP&MIX-ways registry 不可读或不是有效 JSON")
    if (not isinstance(registry, dict) or registry.get("dataset_name") != LOCAL_SOURCE["dataset"]
            or not isinstance(registry.get("tables"), list)
            or any(not isinstance(entry, dict) for entry in registry["tables"])):
        _fail("DATA_VERSION_UNVERIFIED", "TP&MIX-ways registry 不符合数据契约")
    build_timestamp = registry.get("build_timestamp")
    _parse_datetime(build_timestamp, "registry.build_timestamp")
    source = {
        **LOCAL_SOURCE,
        "registry_build_timestamp": build_timestamp,
        "registry_sha256": hashlib.sha256(registry_bytes).hexdigest(),
    }
    files = {}
    for table in tables:
        entries = [entry for entry in registry["tables"] if entry.get("table_name") == table]
        filename = TABLES[table]["file_name"]
        if (len(entries) != 1 or entries[0].get("build_status") != "success"
                or entries[0].get("parquet_path") != filename
                or entries[0].get("grain") != TABLES[table]["grain"]):
            _fail("DATA_VERSION_UNVERIFIED", f"{table} 在 registry 中缺少唯一且有效的版本")
        relative = LOCAL_ASSET / "parquet" / filename
        fingerprint = _local_fingerprint(relative, "LOCAL_DATA_UNAVAILABLE")
        fingerprints[relative] = fingerprint
        files[table] = {
            "table": table,
            "file_name": filename,
            "parquet_path": relative.as_posix(),
            "path": SERVICE_ROOT / relative,
            "modified_at": datetime.fromtimestamp(fingerprint[3] / 1e9, timezone.utc).isoformat(),
            "size_bytes": fingerprint[2],
            "registry_entry": entries[0],
            "source": source,
        }
    return source, files, fingerprints


def _check_local_version(fingerprints: dict) -> None:
    _check_local_update()
    for path, before in fingerprints.items():
        if _local_fingerprint(path, "DATA_VERSION_UNVERIFIED") != before:
            _fail("DATA_VERSION_UNVERIFIED", f"查询期间本地资产发生变化：{path}")


def _file_provenance(file_meta: dict[str, Any]) -> dict[str, Any]:
    return {
        "file_name": file_meta["file_name"],
        "file_modified_at": file_meta["modified_at"],
        "parquet_path": file_meta["parquet_path"],
    }


def _quote_identifier(identifier: str) -> str:
    return '"' + identifier.replace('"', '""') + '"'


def _inspect_parquet(
    connection: duckdb.DuckDBPyConnection, file_meta: dict[str, Any]
) -> dict[str, Any]:
    table = file_meta["table"]
    path = str(file_meta["path"])
    expected = TABLES[table]["required_columns"]
    try:
        schema_rows = connection.execute(
            "DESCRIBE SELECT * FROM read_parquet(?)", [path]
        ).fetchall()
    except duckdb.Error as exc:
        _fail("PARQUET_INVALID", f"{file_meta['file_name']} 不是可读取的 Parquet：{exc}")
    schema = {str(row[0]): str(row[1]).upper() for row in schema_rows}
    missing = [column for column in expected if column not in schema]
    if missing:
        _fail(
            "SCHEMA_INVALID",
            f"{table} 缺少契约字段：{', '.join(missing)}",
        )
    date_type = schema["date_month"]
    if not any(token in date_type for token in ("DATE", "TIMESTAMP", "VARCHAR", "CHAR")):
        _fail("SCHEMA_INVALID", f"{table}.date_month 类型不受支持：{date_type}")
    sales_type = schema["sales"]
    if not any(token in sales_type for token in NUMERIC_TYPES):
        _fail("SCHEMA_INVALID", f"{table}.sales 必须为数值类型，实际为 {sales_type}")

    try:
        quality = connection.execute(
            """
            SELECT
              count(*) FILTER (
                WHERE date_month IS NULL OR try_cast(date_month AS DATE) IS NULL
              ),
              count(*) FILTER (
                WHERE sales IS NULL OR try_cast(sales AS DOUBLE) IS NULL
              ),
              count(*) FILTER (WHERE try_cast(sales AS DOUBLE) < 0),
              count(*),
              min(try_cast(date_month AS DATE)),
              max(try_cast(date_month AS DATE)),
              count(DISTINCT strftime(try_cast(date_month AS DATE), '%Y-%m'))
            FROM read_parquet(?)
            """,
            [path],
        ).fetchone()
        invalid_dates, invalid_sales, negative_sales, row_count, date_min, date_max, month_count = quality
        month_rows = connection.execute(
            """
            SELECT DISTINCT strftime(try_cast(date_month AS DATE), '%Y-%m') AS month
            FROM read_parquet(?)
            ORDER BY month
            """,
            [path],
        ).fetchall()
        grain = TABLES[table]["grain"]
        grain_sql = ", ".join(_quote_identifier(column) for column in grain)
        duplicate_grains = connection.execute(
            f"""
            SELECT count(*) FROM (
              SELECT {grain_sql}
              FROM read_parquet(?)
              GROUP BY {grain_sql}
              HAVING count(*) > 1
            )
            """,
            [path],
        ).fetchone()[0]
    except duckdb.Error as exc:
        _fail("PARQUET_INVALID", f"{table} 数据校验失败：{exc}")

    if invalid_dates:
        _fail("DATA_QUALITY_FAILED", f"{table} 有 {invalid_dates} 行日期为空或无法解析")
    if invalid_sales:
        _fail("DATA_QUALITY_FAILED", f"{table} 有 {invalid_sales} 行销量为空或非数值")
    if negative_sales:
        _fail("DATA_QUALITY_FAILED", f"{table} 有 {negative_sales} 行销量为负数")
    if duplicate_grains:
        _fail(
            "DATA_QUALITY_FAILED",
            f"{table} 有 {duplicate_grains} 组重复自然键（grain）",
        )
    if not row_count or not date_min or not date_max or not month_count:
        _fail("DATA_NOT_AVAILABLE", f"{table} 文件中没有可用月度记录")
    entry = file_meta["registry_entry"]
    if (entry.get("row_count"), entry.get("date_min"), entry.get("date_max")) != (
        row_count, date_min.isoformat(), date_max.isoformat()
    ):
        _fail("DATA_VERSION_UNVERIFIED", f"{table} 实际行数或日期范围与 registry 不一致")

    extras = [column for column in schema if column not in expected]
    return {
        "table_name": table,
        "columns": schema,
        "row_count": int(row_count),
        "date_min": date_min.strftime("%Y-%m"),
        "date_max": date_max.strftime("%Y-%m"),
        "month_count": int(month_count),
        "duplicate_grain_count": int(duplicate_grains),
        "available_months": [str(row[0]) for row in month_rows if row[0] is not None],
        "extra_columns": extras,
        "file": file_meta,
    }


def _month_bounds(month: str) -> tuple[str, str]:
    year, month_number = (int(part) for part in month.split("-"))
    start = date(year, month_number, 1)
    if month_number == 12:
        end = date(year + 1, 1, 1)
    else:
        end = date(year, month_number + 1, 1)
    return start.isoformat(), end.isoformat()


def _requested_period(args: argparse.Namespace) -> tuple[str, str, list[str]]:
    if args.month:
        start_month = end_month = args.month
    elif args.start_month and args.end_month:
        start_month, end_month = args.start_month, args.end_month
    else:
        _fail("INVALID_PARAMETER", "查询时间范围缺失")
    start_date, _ = _month_bounds(start_month)
    _, end_exclusive = _month_bounds(end_month)
    months = []
    current = start_month
    while current <= end_month:
        months.append(current)
        year, month_number = (int(part) for part in current.split("-"))
        month_number += 1
        if month_number == 13:
            year += 1
            month_number = 1
        current = f"{year:04d}-{month_number:02d}"
    return start_date, end_exclusive, months


def _filter_values(args: argparse.Namespace, table: str, dimensions: list[str]) -> list[tuple[str, list[str]]]:
    table_dimensions = set(TABLES[table]["dimensions"])
    filters: list[tuple[str, list[str]]] = []

    def add(column: str, values: list[str], label: str) -> None:
        if column not in table_dimensions:
            _fail("INVALID_FILTER", f"{table} 不支持 {label} 筛选字段 {column}")
        filters.append((column, values))

    if args.region:
        add("region_group", [args.region], "区域")
    if args.province:
        add("province", [args.province], "省份")
    if args.city:
        add("city", [args.city], "城市")
    if args.segment:
        add("saic_segment", [args.segment], "产品细分")
    if args.price_band:
        add(f"tp_bucket_{args.price_grain}", [args.price_band], "价格带")
    if args.energy:
        energy_code = args.energy.upper()
        mapping = CATALOG["energy_aliases"].get(energy_code)
        if mapping:
            column, values = mapping["column"], list(mapping["values"])
        else:
            column, values = ("fuel_type", [args.energy])
        add(column, values, "动力类型")
    if args.dimension and args.dimension not in table_dimensions:
        _fail("INVALID_FILTER", f"{table} 不支持分组维度 {args.dimension}")
    return filters


def _month_preflight(
    connection: duckdb.DuckDBPyConnection,
    file_meta: dict[str, Any],
    inspection: dict[str, Any],
    start_date: str,
    end_exclusive: str,
    requested_months: list[str],
) -> None:
    available = set(inspection["available_months"])
    missing = [month for month in requested_months if month not in available]
    if missing:
        _fail(
            "DATA_NOT_AVAILABLE",
            f"{file_meta['file_name']} 实际覆盖 {inspection['date_min']} 至 "
            f"{inspection['date_max']}，请求月份缺少：{', '.join(missing)}",
        )
    try:
        count = connection.execute(
            """
            SELECT count(*) FROM read_parquet(?)
            WHERE try_cast(date_month AS DATE) >= CAST(? AS DATE)
              AND try_cast(date_month AS DATE) < CAST(? AS DATE)
            """,
            [str(file_meta["path"]), start_date, end_exclusive],
        ).fetchone()[0]
    except duckdb.Error as exc:
        _fail("PARQUET_INVALID", f"无法检查请求月份的数据：{exc}")
    if not count:
        _fail("DATA_NOT_AVAILABLE", f"请求月份在 {file_meta['file_name']} 中没有实际记录")


def _distinct_values(
    connection: duckdb.DuckDBPyConnection,
    file_meta: dict[str, Any],
    column: str,
    start_date: str,
    end_exclusive: str,
    extra: list[tuple[str, str]] | None = None,
) -> list[str]:
    table = file_meta["table"]
    if column not in TABLES[table]["dimensions"]:
        _fail("INVALID_FILTER", f"{table} 不支持字段 {column}")
    clauses = [
        "try_cast(date_month AS DATE) >= CAST(? AS DATE)",
        "try_cast(date_month AS DATE) < CAST(? AS DATE)",
    ]
    params: list[Any] = [str(file_meta["path"]), start_date, end_exclusive]
    for extra_column, value in extra or []:
        clauses.append(f"{_quote_identifier(extra_column)} = ?")
        params.append(value)
    sql = (
        f"SELECT DISTINCT CAST({_quote_identifier(column)} AS VARCHAR) "
        f"FROM read_parquet(?) WHERE {' AND '.join(clauses)} "
        f"AND {_quote_identifier(column)} IS NOT NULL ORDER BY 1"
    )
    try:
        return [str(row[0]).strip() for row in connection.execute(sql, params).fetchall()]
    except duckdb.Error as exc:
        _fail("QUERY_FAILED", f"无法匹配 {column} 数据取值：{exc}")


def _resolve_name(
    requested: str,
    candidates: list[str],
    label: str,
    aliases: dict[str, str] | None = None,
    allow_suffix: bool = False,
) -> str:
    if requested in candidates:
        return requested
    canonical = (aliases or {}).get(requested)
    if canonical and canonical in candidates:
        return canonical
    if allow_suffix:
        suffix_matches = [value for value in candidates if value.endswith(requested)]
        if len(suffix_matches) == 1:
            return suffix_matches[0]
        if len(suffix_matches) > 1:
            _fail(
                "AMBIGUOUS_MATCH",
                f"{label}“{requested}”可匹配多个值：{', '.join(suffix_matches[:10])}",
            )
    _fail("NO_MATCH", f"数据中没有匹配的{label}“{requested}”")


def _resolve_entities(
    args: argparse.Namespace,
    connection: duckdb.DuckDBPyConnection,
    file_meta: dict[str, Any],
    start_date: str,
    end_exclusive: str,
) -> list[tuple[str, list[str]]]:
    table = file_meta["table"]
    filters: list[tuple[str, list[str]]] = []
    if args.brand:
        candidates = _distinct_values(
            connection, file_meta, "brand", start_date, end_exclusive
        )
        brand = _resolve_name(
            args.brand,
            candidates,
            "品牌",
            aliases=CATALOG.get("brand_aliases", {}),
        )
        filters.append(("brand", [brand]))
    if args.model:
        scoped = [
            ("brand", values[0])
            for column, values in filters
            if column == "brand" and values
        ]
        candidates = _distinct_values(
            connection, file_meta, "model", start_date, end_exclusive, extra=scoped
        )
        model = _resolve_name(args.model, candidates, "车型", allow_suffix=True)
        filters.append(("model", [model]))
        if not args.brand and "brand" in TABLES[table]["dimensions"]:
            brands = _distinct_values(
                connection,
                file_meta,
                "brand",
                start_date,
                end_exclusive,
                extra=[("model", model)],
            )
            if len(brands) > 1:
                _fail(
                    "AMBIGUOUS_MATCH",
                    f"车型“{args.model}”对应多个品牌：{', '.join(brands[:10])}；请补充 --brand",
                )
    return filters


def _effective_dimensions(args: argparse.Namespace, table: str) -> list[str]:
    if args.query == "sales_trend":
        defaults = QUERIES[args.query]["dimensions"][args.topic]
        return ["date_month", args.dimension] if args.dimension else ["date_month", *defaults]
    defaults = list(QUERIES[args.query].get("dimensions", []))
    if args.query == "price_segment":
        defaults = [f"tp_bucket_{args.price_grain}"]
    return [args.dimension] if args.dimension else defaults


def _run_group_query(
    args: argparse.Namespace,
    connection: duckdb.DuckDBPyConnection,
    file_meta: dict[str, Any],
    inspection: dict[str, Any],
) -> tuple[list[dict[str, Any]], float]:
    start_date, end_exclusive, months = _requested_period(args)
    _month_preflight(
        connection, file_meta, inspection, start_date, end_exclusive, months
    )
    table = file_meta["table"]
    dimensions = _effective_dimensions(args, table)
    table_dimensions = set(TABLES[table]["dimensions"])
    for dimension in dimensions:
        if dimension != "date_month" and dimension not in table_dimensions:
            _fail("INVALID_FILTER", f"{table} 不支持分组维度 {dimension}")

    filters = _filter_values(args, table, table_dimensions)
    filters.extend(
        _resolve_entities(args, connection, file_meta, start_date, end_exclusive)
    )
    clauses = [
        "try_cast(date_month AS DATE) >= CAST(? AS DATE)",
        "try_cast(date_month AS DATE) < CAST(? AS DATE)",
    ]
    params: list[Any] = [str(file_meta["path"]), start_date, end_exclusive]
    for column, values in filters:
        placeholders = ", ".join("?" for _ in values)
        clauses.append(f"{_quote_identifier(column)} IN ({placeholders})")
        params.extend(values)

    select_dimensions = ", ".join(
        f"{_quote_identifier(dimension)} AS {_quote_identifier(dimension)}"
        for dimension in dimensions
    )
    group_by = ", ".join(_quote_identifier(dimension) for dimension in dimensions)
    ordering = (
        f"{_quote_identifier('date_month')} ASC, sales DESC"
        if "date_month" in dimensions
        else "sales DESC"
    )
    sql = (
        f"SELECT {select_dimensions}, SUM(try_cast(sales AS DOUBLE)) AS sales "
        f"FROM read_parquet(?) WHERE {' AND '.join(clauses)} "
        f"GROUP BY {group_by} ORDER BY {ordering}"
    )
    try:
        cursor = connection.execute(sql, params)
        names = [str(column[0]) for column in cursor.description]
        all_rows = [
            {name: _json_value(value) for name, value in zip(names, row)}
            for row in cursor.fetchall()
        ]
    except duckdb.Error as exc:
        _fail("QUERY_FAILED", f"销量查询失败：{exc}")
    if not all_rows:
        _fail("NO_MATCH", "当前品牌、车型、动力或筛选条件无匹配记录")

    total_sales = sum(float(row.get("sales") or 0) for row in all_rows)
    if args.query.endswith("ranking"):
        return all_rows[: args.limit], total_sales
    return all_rows, total_sales


def _json_value(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Decimal):
        numeric = float(value)
        return int(numeric) if numeric.is_integer() else numeric
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return value


def _build_success(
    command: str,
    scope: dict[str, Any],
    result: dict[str, Any],
    warnings: list[str] | None = None,
) -> dict[str, Any]:
    return {
        "status": "success",
        "script": SCRIPT,
        "command": command,
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "scope": scope,
        "result": result,
        "artifacts": {},
        "followup_context": {},
        "warnings": warnings or [],
        "errors": [],
    }


def _build_error(command: str, failure: QueryFailure, scope: dict[str, Any] | None = None) -> dict[str, Any]:
    return {
        "status": "error",
        "script": SCRIPT,
        "command": command,
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "scope": scope or {
            "data_source": LOCAL_SOURCE,
            "time_window": {},
            "filters": {},
            "metric_definition": None,
        },
        "result": {},
        "artifacts": {},
        "followup_context": {},
        "warnings": [],
        "errors": [{"code": failure.code, "message": failure.message}],
    }


def _safe_command(args: argparse.Namespace) -> str:
    parts = ["python", SCRIPT, "--query", args.query]
    for flag, value in (
        ("--month", args.month),
        ("--start-month", args.start_month),
        ("--end-month", args.end_month),
        ("--topic", args.topic),
        ("--brand", args.brand),
        ("--model", args.model),
        ("--energy", args.energy),
        ("--region", args.region),
        ("--province", args.province),
        ("--city", args.city),
        ("--price-band", args.price_band),
        ("--price-grain", args.price_grain if args.query == "price_segment" else None),
        ("--segment", args.segment),
        ("--dimension", args.dimension),
        ("--limit", args.limit if args.query.endswith("ranking") else None),
        ("--format", args.format),
    ):
        if value is not None:
            parts.extend([flag, str(value)])
    return shlex.join(parts)


def _coverage_result(
    files: dict[str, dict[str, Any]],
    inspections: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    rows = []
    common_months: set[str] | None = None
    for table in TABLES:
        file_meta = files[table]
        inspection = inspections[table]
        months = set(inspection["available_months"])
        common_months = months if common_months is None else common_months & months
        rows.append(
            {
                "table_name": table,
                **_file_provenance(file_meta),
                "size_bytes": file_meta["size_bytes"],
                "row_count": inspection["row_count"],
                "date_min": inspection["date_min"],
                "date_max": inspection["date_max"],
                "month_count": inspection["month_count"],
                "duplicate_grain_count": inspection["duplicate_grain_count"],
                "available_months": inspection["available_months"],
                "extra_columns": inspection["extra_columns"],
            }
        )
    common = sorted(common_months or set())
    return {
        "summary": (
            f"已核验数据：{len(rows)} 张表；共同覆盖 "
            f"{common[0] if common else '未知'} 至 {common[-1] if common else '未知'}"
        ),
        "metrics": {
            "table_count": len(rows),
            "common_month_count": len(common),
            "common_date_min": common[0] if common else None,
            "common_date_max": common[-1] if common else None,
            "common_available_months": common,
        },
        "dimensions": [],
        "tables": [
            {
                "name": "dataset_status",
                "columns": list(rows[0]) if rows else [],
                "rows": rows,
            }
        ],
    }


def _query_result(
    args: argparse.Namespace,
    connection: duckdb.DuckDBPyConnection,
    file_meta: dict[str, Any],
    inspection: dict[str, Any],
) -> tuple[dict[str, Any], dict[str, Any], list[str]]:
    table = file_meta["table"]
    if args.query == "dataset_status":
        raise AssertionError("dataset_status is built for all verified files")

    start_date, end_exclusive, requested_months = _requested_period(args)
    rows, total_sales = _run_group_query(args, connection, file_meta, inspection)
    dimensions = _effective_dimensions(args, table)
    metrics: dict[str, Any] = {"total_sales": _json_value(total_sales)}
    warnings: list[str] = []

    if args.query == "market_overview":
        new_energy_sales = sum(
            float(row["sales"] or 0) for row in rows if row.get("fuel_type_group") == "新能源"
        )
        metrics["new_energy_sales"] = _json_value(new_energy_sales)
        metrics["new_energy_penetration"] = (
            round(new_energy_sales / total_sales, 6) if total_sales else None
        )
        if args.month:
            previous = f"{int(args.month[:4]) - 1:04d}-{args.month[5:]}"
            previous_start, previous_end = _month_bounds(previous)
            try:
                previous_sales = connection.execute(
                    """
                    SELECT SUM(try_cast(sales AS DOUBLE))
                    FROM read_parquet(?)
                    WHERE try_cast(date_month AS DATE) >= CAST(? AS DATE)
                      AND try_cast(date_month AS DATE) < CAST(? AS DATE)
                    """,
                    [str(file_meta["path"]), previous_start, previous_end],
                ).fetchone()[0]
            except duckdb.Error as exc:
                _fail("QUERY_FAILED", f"无法计算去年同期销量：{exc}")
            if previous_sales is None or float(previous_sales) == 0:
                metrics["year_over_year"] = None
                warnings.append(f"去年同月 {previous} 无有效基数，无法计算同比")
            else:
                metrics["year_over_year"] = round(total_sales / float(previous_sales) - 1, 6)

    result = {
        "summary": f"{args.query} 查询完成，共 {len(rows)} 条结果",
        "metrics": metrics,
        "dimensions": [
            {
                "name": name,
                "items": [
                    {"value": row.get(name), "metrics": {"sales": row.get("sales")}}
                    for row in rows
                ],
            }
            for name in dimensions
        ],
        "tables": [
            {
                "name": args.query,
                "columns": [*dimensions, "sales"],
                "rows": rows,
            }
        ],
    }
    scope = _query_scope(args, file_meta, inspection)
    return result, scope, warnings


def _query_scope(
    args: argparse.Namespace, file_meta: dict[str, Any], inspection: dict[str, Any]
) -> dict[str, Any]:
    table = file_meta["table"]
    start_month, end_month = (
        (args.month, args.month)
        if args.month
        else (args.start_month, args.end_month)
    )
    return {
        "data_source": {
            **file_meta["source"],
            "table": table,
            **_file_provenance(file_meta),
        },
        "time_window": {
            "start_month": start_month,
            "end_month": end_month,
            "available_month_count": len(inspection["available_months"]),
            "data_coverage": {
                "start_month": inspection["date_min"],
                "end_month": inspection["date_max"],
            },
        },
        "filters": {
            key: value
            for key, value in {
                "brand": args.brand,
                "model": args.model,
                "energy": args.energy,
                "region": args.region,
                "province": args.province,
                "city": args.city,
                "price_band": args.price_band,
                "segment": args.segment,
                "dimension": args.dimension,
            }.items()
            if value is not None
        },
        "metric_definition": (
            "sales 为乘用车上险销量（辆）；按所用月度表的 grain 对 sales 求和"
            if args.query != "market_overview"
            else "总销量为互斥 fuel_type 类别求和；渗透率=新能源销量/总销量；同比=本月/去年同月-1"
        ),
    }


def _required_tables(args: argparse.Namespace) -> list[str]:
    if args.query == "dataset_status":
        return list(TABLES)
    if args.query == "sales_trend":
        return [QUERIES[args.query]["topics"][args.topic]]
    return [QUERIES[args.query]["table"]]


def run_query(args: argparse.Namespace) -> dict[str, Any]:
    command = _safe_command(args)
    source = LOCAL_SOURCE
    try:
        tables = _required_tables(args)
        source, verified_files, fingerprints = _local_inputs(tables)
        with duckdb.connect(":memory:") as connection:
            inspections = {
                table: _inspect_parquet(connection, file_meta)
                for table, file_meta in verified_files.items()
            }
            if args.query == "dataset_status":
                result = _coverage_result(verified_files, inspections)
                scope = {
                    "data_source": source,
                    "time_window": {
                        "start_month": result["metrics"]["common_date_min"],
                        "end_month": result["metrics"]["common_date_max"],
                    },
                    "filters": {},
                    "metric_definition": "Parquet 实际 date_month 覆盖、行数、Schema 和版本校验",
                }
                _check_local_version(fingerprints)
                return _build_success(command, scope, result)

            table = tables[0]
            file_meta = verified_files[table]
            inspection = inspections[table]
            try:
                result, scope, warnings = _query_result(args, connection, file_meta, inspection)
            except QueryFailure as exc:
                _check_local_version(fingerprints)
                return _build_error(command, exc, _query_scope(args, file_meta, inspection))
            _check_local_version(fingerprints)
            return _build_success(command, scope, result, warnings)
    except QueryFailure as exc:
        failure = exc
    except (OSError, ValueError, TypeError, KeyError) as exc:
        failure = QueryFailure("QUERY_FAILED", f"查询执行失败：{exc}")
    except duckdb.Error as exc:
        failure = QueryFailure("PARQUET_INVALID", f"DuckDB 读取失败：{exc}")
    return _build_error(command, failure, {
        "data_source": source,
        "time_window": {},
        "filters": {},
        "metric_definition": None,
    })


def _print_terminal(contract: dict[str, Any]) -> None:
    print(f"[Summary]\n  {contract['status']}")
    if contract["status"] == "error":
        for error in contract["errors"]:
            print(f"[Error]\n  {error['code']}: {error['message']}")
        return
    print(f"[Scope]\n  {contract['scope']['data_source']}")
    print(f"[Result]\n  {contract['result']['summary']}")
    for table in contract["result"].get("tables", []):
        for row in table.get("rows", []):
            print("  " + json.dumps(row, ensure_ascii=False))


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    _validate_args(parser, args)
    contract = run_query(args)
    if args.format == "json":
        print(json.dumps(contract, ensure_ascii=False, indent=2, default=_json_value))
    else:
        _print_terminal(contract)
    return 0 if contract["status"] == "success" else 1


if __name__ == "__main__":
    raise SystemExit(main())
