#!/usr/bin/env python3
"""Match a regional registration month to TIPMIX's brand and model keys."""

from __future__ import annotations

import argparse
import csv
import json
import math
import re
import sys
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from dataset.updater.update_regional_registration import (
    ASSET_ROOT, RAW_DIR, parse_month, read_source, registration_count, write_csv,
)
from shared.loaders.tp_and_mix_ways_loader import get_parquet_root, load_tp_and_mix_ways_table
from workspace.utils.result_contract import build_error_contract, build_partial_contract, build_success_contract


ROOT = Path(__file__).resolve().parents[2]
SCRIPT = "workspace/utility_scripts/match_regional_registration.py"
ALIASES = ROOT / "workspace" / "configs" / "regional_registration_aliases.csv"
FUEL_NAMES = {
    "纯电动": "BEV", "增程型电动": "EREV", "插电式混合动力": "PHEV", "非插电式混合动力": "HEV",
    "汽油": "Gasoline", "柴油": "Diesel", "CNG": "双燃料", "Gasoline/CNG": "双燃料",
    "Gasoline/Diesel": "双燃料",
}
OUTPUT_FIELDS = (
    "month", "regional_brand", "regional_model", "regional_sales", "regional_fuel_sales",
    "status", "method", "tipmix_brand", "tipmix_model", "tipmix_model_fuel_sales",
    "match_type", "candidates", "review_month", "review_evidence",
)

Key = tuple[str, str]


def normalize(value: str) -> str:
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", value)).casefold()


def strip_brand(key: Key) -> Key:
    brand, name = key
    if name.startswith(brand) and len(name) >= len(brand) + 2:
        name = name[len(brand):]
    return brand, name


@dataclass
class Reference:
    mode: str
    targets: set[Key] = field(default_factory=set)
    review_month: str = ""
    evidence: str = ""


def load_references(path: Path) -> dict[Key, Reference]:
    required = {"regional_brand", "regional_model", "tipmix_brand", "tipmix_model", "mode",
                "review_month", "evidence"}
    reference: dict[Key, Reference] = {}
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, strict=True)
        if not required <= set(reader.fieldnames or ()):
            raise ValueError(f"映射表缺少字段：{path}")
        for row in reader:
            if any(not (row[name] or "").strip() for name in required - {"evidence"}):
                raise ValueError(f"{path} 第 {reader.line_num} 行映射字段为空")
            key = (normalize(row["regional_brand"]), normalize(row["regional_model"]))
            target = (normalize(row["tipmix_brand"]), normalize(row["tipmix_model"]))
            mode = row["mode"]
            if mode not in {"alias", "review"}:
                raise ValueError(f"{path} 第 {reader.line_num} 行不支持 mode={mode}")
            month = parse_month(row["review_month"])
            item = reference.setdefault(key, Reference(mode, review_month=month, evidence=row["evidence"]))
            if mode != item.mode or month != item.review_month or item.evidence != row["evidence"]:
                raise ValueError(f"{path} 第 {reader.line_num} 行的映射结论不一致")
            if target in item.targets or (mode == "alias" and item.targets):
                raise ValueError(f"{path} 第 {reader.line_num} 行有重复或冲突的已确认映射")
            item.targets.add(target)
    return reference


@dataclass
class Model:
    brand: str
    name: str
    fuel: Counter = field(default_factory=Counter)
    sub_models: dict[str, Counter] = field(default_factory=lambda: defaultdict(Counter))


def month_models(tipmix, month: str) -> dict[Key, Model]:
    required = ["date_month", "brand", "model", "sub_model", "fuel_type", "sales"]
    missing = set(required) - set(tipmix.columns)
    if missing:
        raise ValueError(f"TIPMIX model_monthly 缺少字段：{', '.join(sorted(missing))}")
    rows = tipmix.loc[tipmix["date_month"].astype(str).str[:7].eq(month), required[1:]].dropna()
    models: dict[Key, Model] = {}
    for brand, name, sub, fuel, sales in rows.itertuples(index=False, name=None):
        if not all(value.strip() for value in (brand, name, sub, fuel)):
            continue
        if not math.isfinite(sales) or sales < 0:
            raise ValueError("TIPMIX model_monthly 包含无效销量")
        if sales == 0:
            continue
        key = (normalize(brand), normalize(name))
        model = models.setdefault(key, Model(brand, name))
        fuel = FUEL_NAMES.get(fuel, fuel)
        model.fuel[fuel] += sales
        model.sub_models[normalize(sub)][fuel] += sales
    return models


def source_profiles(rows: list[dict[str, str]]) -> dict[Key, Counter]:
    profiles: dict[Key, Counter] = defaultdict(Counter)
    for row in rows:
        key = (row["品牌"].strip(), row["车型_CN"].strip())
        fuel = row["燃料种类"].strip()
        profiles[key][FUEL_NAMES.get(fuel, fuel)] += registration_count(row["量"])
    return profiles


def close_fuel_sales(source: Counter, target: Counter) -> bool:
    total = source.total()
    if not total or not (source.keys() & target.keys()):
        return False
    delta = sum(abs(source[fuel] - target[fuel]) for fuel in source.keys() | target.keys())
    return delta <= max(6, total * 0.06)


class MonthMatcher:
    def __init__(self, models: dict[Key, Model], references: dict[Key, Reference]) -> None:
        self.models = models
        self.references = references
        self.by_sub_model: dict[Key, set[Key]] = defaultdict(set)
        self.by_brand_prefix: dict[Key, set[Key]] = defaultdict(set)
        for key, model in models.items():
            for sub in model.sub_models:
                self.by_sub_model[key[0], sub].add(key)
            self.by_brand_prefix[strip_brand(key)].add(key)

    def match(self, key: Key, fuel: Counter) -> tuple[str, str, set[Key], Reference | None]:
        if not self.models:
            return "tipmix_month_missing", "", set(), None
        reference = self.references.get(key)
        if reference:
            available = reference.targets & self.models.keys()
            if not available:
                # An old alias does not hide a newly explicit name in the month's TIPMIX table.
                if reference.mode == "alias" and key in self.models:
                    return "matched", "brand_model", {key}, reference
                return "no_candidate", "reference_not_in_month", set(), reference
            if reference.mode == "review":
                return "needs_review", "reviewed_candidates", available, reference
            return "matched", "reviewed_alias", available, reference
        if key in self.models:
            return "matched", "brand_model", {key}, None
        sub_targets = self.by_sub_model.get(key, set())
        prefix_targets = self.by_brand_prefix.get(strip_brand(key), set())
        candidates = sub_targets | prefix_targets
        if len(candidates) != 1:
            return ("needs_review" if candidates else "no_candidate"), "", candidates, None
        target = next(iter(candidates))
        model = self.models[target]
        sub = model.sub_models.get(key[1])
        evidence = sub if sub is not None else model.fuel
        method = "brand_sub_model" if sub is not None else "brand_prefix"
        status = "matched" if close_fuel_sales(fuel, evidence) else "needs_review"
        return status, method, candidates, None

    def execute(self, profiles: dict[Key, Counter], month: str) -> list[dict]:
        rows = []
        assignments: Counter[Key] = Counter()
        for (brand, name), fuel in profiles.items():
            status, method, keys, reference = self.match((normalize(brand), normalize(name)), fuel)
            target = next(iter(keys)) if status == "matched" else None
            model = self.models[target] if target else None
            if target:
                assignments[target] += 1
            rows.append((target, {
                "month": month,
                "regional_brand": brand,
                "regional_model": name,
                "regional_sales": fuel.total(),
                "regional_fuel_sales": as_json(dict(fuel)),
                "status": status,
                "method": method,
                "tipmix_brand": model.brand if model else "",
                "tipmix_model": model.name if model else "",
                "tipmix_model_fuel_sales": as_json(dict(model.fuel)) if model else "",
                "candidates": as_json([{"brand": self.models[k].brand, "model": self.models[k].name}
                                       for k in sorted(keys)]),
                "review_month": reference.review_month if reference else "",
                "review_evidence": reference.evidence if reference else "",
            }))
        for target, row in rows:
            row["match_type"] = "" if target is None else ("many_to_one" if assignments[target] > 1 else "one_to_one")
        return sorted((row for _, row in rows),
                      key=lambda row: (-row["regional_sales"], row["regional_brand"], row["regional_model"]))


def as_json(value: dict | list) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def summarize(rows: list[dict]) -> dict:
    totals: Counter[str] = Counter()
    counts: Counter[str] = Counter()
    targets = set()
    for row in rows:
        counts[row["status"]] += 1
        totals[row["status"]] += row["regional_sales"]
        if row["status"] == "matched":
            targets.add((row["tipmix_brand"], row["tipmix_model"]))
    total = totals.total()
    matched = totals["matched"]
    return {
        "total_sales": total,
        "matched_sales": matched,
        "unmatched_sales": total - matched,
        "unmatched_rate": (total - matched) / total if total else None,
        "regional_model_count": len(rows),
        "matched_regional_model_count": counts["matched"],
        "tipmix_matched_model_count": len(targets),
        "sales_by_status": dict(totals),
        "models_by_status": dict(counts),
    }


def run(month: str, source: Path, aliases: Path, output: Path) -> dict:
    scope = {
        "data_source": {"regional_registration": str(source), "tipmix": str(get_parquet_root() / "model_monthly.parquet"),
                        "aliases": str(aliases)},
        "time_window": {"month": month},
        "filters": {"month": month},
        "metric_definition": "以区域上险量原表的量为权重，未映射至单一 TIPMIX 品牌和 model 的量 / 当月区域上险总量",
    }
    if output.resolve() in {source.resolve(), aliases.resolve()}:
        raise ValueError("输出路径必须与源 CSV 和映射表不同")
    months = read_source(source)
    if month not in months:
        raise ValueError(f"区域上险量输入未覆盖 {month}")
    tipmix = load_tp_and_mix_ways_table("model_monthly")
    if tipmix is None:
        raise ValueError("本地 TIPMIX model_monthly 不可读，请先准备 TIPMIX 数据")
    models = month_models(tipmix, month)
    matcher = MonthMatcher(models, load_references(aliases))
    rows = matcher.execute(source_profiles(months[month]), month)
    metrics = summarize(rows)
    rate = metrics["unmatched_rate"]
    rate_text = f"{rate:.4%}" if rate is not None else "无销量"
    write_csv(output, rows, OUTPUT_FIELDS)
    command = f"{SCRIPT} --month {month}"
    result = {
        "summary": f"{month} 未匹配 {metrics['unmatched_sales']:,} / {metrics['total_sales']:,} 辆，未匹配率 {rate_text}",
        "metrics": metrics,
    }
    artifacts = {"csv": str(output)}
    if not models:
        return build_partial_contract(SCRIPT, command, scope, result,
                                      ["TIPMIX 未覆盖该月，全部销量标记为缺少同期 TIPMIX。"], artifacts)
    return build_success_contract(SCRIPT, command, scope, result, artifacts)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="按月匹配区域上险量与 TIPMIX 车型，输出明细与未匹配率")
    parser.add_argument("--month", required=True, help="统计月份 YYYY-MM")
    parser.add_argument("--input", type=Path, help="区域上险量 CSV，默认读取对应月份的管道产物")
    parser.add_argument("--aliases", type=Path, default=ALIASES, help="已复核映射表路径")
    parser.add_argument("--output", type=Path, help="匹配明细 CSV，默认写到区域上险量资产目录")
    parser.add_argument("--format", choices=("terminal", "json"), default="terminal", help="汇总输出格式")
    args = parser.parse_args(argv)
    command = f"{SCRIPT} --month {args.month}"
    try:
        month = parse_month(args.month)
        contract = run(month, args.input or RAW_DIR / f"{month}.csv", args.aliases,
                       args.output or ASSET_ROOT / "matches" / f"{month}.csv")
    except (ValueError, OSError, csv.Error) as error:
        contract = build_error_contract(SCRIPT, command, str(error))
    if args.format == "json":
        print(json.dumps(contract, ensure_ascii=False, indent=2))
    elif contract["status"] == "error":
        print(contract["errors"][0]["message"], file=sys.stderr)
    else:
        print(contract["result"]["summary"])
        for warning in contract["warnings"]:
            print(warning)
        print(f"匹配表：{contract['artifacts']['csv']}")
    return int(contract["status"] == "error")


if __name__ == "__main__":
    raise SystemExit(main())
