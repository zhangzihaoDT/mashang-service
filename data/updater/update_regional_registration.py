#!/usr/bin/env python3
"""Publish monthly Regional Registration exports from Tableau or a local CSV."""

from __future__ import annotations

import argparse
import csv
import os
import re
import sys
from datetime import date
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from connectors.tableau import tableau_export


ROOT = Path(__file__).resolve().parents[2]
ASSET_ROOT = ROOT / "data/production" / "regional_registration"
RAW_DIR = ASSET_ROOT / "raw_csv"
VIEW = "_17942928090430/1"
FIELDS = (
    "分级别", "品牌", "日期 年/月", "燃料种类", "燃料种类 (组)", "细分市场", "车型_CN", "车身形式", "量",
)


def parse_month(value: str) -> str:
    match = re.fullmatch(r"([0-9]{4})-([0-9]{2})", value)
    if match is None:
        raise ValueError(f"月份必须为 YYYY-MM：{value}")
    return date(int(match[1]), int(match[2]), 1).isoformat()[:7]


def source_month(value: str) -> str:
    match = re.fullmatch(r"([0-9]{4})年([0-9]{1,2})月", value.strip())
    if match:
        return parse_month(f"{match[1]}-{int(match[2]):02d}")
    return parse_month(value.strip())


def registration_count(value: str) -> int:
    value = value.strip()
    if not re.fullmatch(r"(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)", value):
        raise ValueError(f"量必须为非负整数：{value!r}")
    return int(value.replace(",", ""))


def read_source(path: Path) -> dict[str, list[dict[str, str]]]:
    """Validate the entire export before using any rows."""
    with path.open("rb") as stream:
        prefix = stream.read(4)
    encoding = "utf-16" if prefix.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8-sig"
    months: dict[str, list[dict[str, str]]] = {}
    with path.open(encoding=encoding, newline="") as stream:
        first_line = stream.readline()
        stream.seek(0)
        reader = csv.DictReader(stream, delimiter="\t" if "\t" in first_line else ",", strict=True)
        if not reader.fieldnames or len(set(reader.fieldnames)) != len(reader.fieldnames):
            raise ValueError(f"{path} 缺少有效表头")
        missing = set(FIELDS) - set(reader.fieldnames)
        if missing:
            raise ValueError(f"{path} 缺少字段：{', '.join(sorted(missing))}")
        for row in reader:
            if None in row or any(row[field] is None for field in reader.fieldnames):
                raise ValueError(f"{path} 第 {reader.line_num} 行字段数异常")
            if any(not row[field].strip() for field in ("品牌", "车型_CN", "燃料种类")):
                raise ValueError(f"{path} 第 {reader.line_num} 行缺少品牌、车型或燃料种类")
            try:
                month = source_month(row["日期 年/月"])
                registration_count(row["量"])
            except ValueError as error:
                raise ValueError(f"{path} 第 {reader.line_num} 行：{error}") from error
            months.setdefault(month, []).append(row)
    if not months:
        raise ValueError(f"{path} 未返回数据行")
    return months


def write_csv(path: Path, rows: list[dict], fields: list[str] | tuple[str, ...]) -> None:
    """Publish a complete file atomically, including when a month is re-run."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, prefix=f".{path.name}.", delete=False) as stream:
        staged = Path(stream.name)
    try:
        with staged.open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=fields)
            writer.writeheader()
            writer.writerows(rows)
        os.replace(staged, path)
    finally:
        staged.unlink(missing_ok=True)


def publish_months(source: Path, output_dir: Path, month: str | None = None) -> dict[str, int]:
    months = read_source(source)
    if month is not None:
        if month not in months:
            raise ValueError(f"导出未覆盖 {month}，可用月份：{', '.join(sorted(months))}")
        months = {month: months[month]}
    for period, rows in sorted(months.items()):
        write_csv(output_dir / f"{period}.csv", rows, list(rows[0]))
    return {period: len(rows) for period, rows in sorted(months.items())}


def refresh(output_dir: Path, month: str | None, *, mobile: bool, timeout: int) -> dict[str, int]:
    tableau_export.load_env_file(ROOT / ".env")
    token_name = os.getenv("TABLEAU_TOKEN_NAME")
    token_value = os.getenv("TABLEAU_TOKEN_VALUE")
    if not token_name or not token_value:
        raise ValueError("缺少 Tableau PAT，请在项目 .env 中配置")
    with TemporaryDirectory(prefix="regional_registration_") as staging:
        export = Path(staging) / "tableau.csv"
        ok = tableau_export.export_tableau_csv_to_original(
            view=VIEW, output_path=export, token_name=token_name, token_value=token_value,
            timeout=timeout, mobile=tableau_export.select_tableau_mobile(mobile),
        )
        if not ok:
            raise ValueError("区域上险量 Tableau 导出失败")
        return publish_months(export, output_dir, month)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="独立更新区域上险量月度原始 CSV")
    parser.add_argument("--month", help="只发布指定月份 YYYY-MM，默认发布本次导出覆盖的各月")
    parser.add_argument("--input", type=Path, help="从已有 Tableau 导出导入，省略时在线下载")
    parser.add_argument("--output-dir", type=Path, default=RAW_DIR)
    parser.add_argument("--mobile", action="store_true", help="使用 Tableau 移动链路")
    parser.add_argument("--timeout", type=int, default=600, help="Tableau 请求超时秒数")
    args = parser.parse_args(argv)
    try:
        month = parse_month(args.month) if args.month else None
        if args.input:
            months = publish_months(args.input, args.output_dir, month)
        else:
            months = refresh(args.output_dir, month, mobile=args.mobile, timeout=args.timeout)
    except (ValueError, OSError, csv.Error) as error:
        print(f"区域上险量更新失败：{error}", file=sys.stderr)
        return 1
    for period, count in months.items():
        print(f"{period}：{count} 行 → {args.output_dir / (period + '.csv')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
