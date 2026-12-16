#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
上市以来零售锁单的配置分布报告（默认代际 DM2；--gen 可指定任意 series_group_logic 代际）

数据源：
  - data/production/order_data.parquet（锁单：<gen> series_group，上市日 time_periods.<gen>.end 起）
  - data/production/config_attribute.parquet（选配：order_config_to_parquet.py 增量更新后含最新代际）

口径：
  - 锁单 = lock_time 落在上市窗口 [<gen>.end, as-of) 的 <gen> 订单（order_number 去重）
  - 默认零售口径 = order_type ∈ {用户车, NaN}；--include-test-drive 时含试驾车
  - 剔除测试单（总部主理店 + 假身份号，flag_test_orders），与上市监控口径一致
  - 配置归属 = config_attribute.parquet 中 (Order Number) 匹配锁单且 value 非空的 Attribute/value
  - 核心配置 = 内饰 / 外饰 / 轮毂 / 方向盘 / 超远距高精度激光雷达（5 大核心属性，每单 1 值）
  - 分布 = 各 Attribute 下 value(显示名) 的计数与占锁单比例

用法：
  python research_scripts/lock_config_distribution.py                       # 默认 DM2
  python research_scripts/lock_config_distribution.py --gen CM3
  python research_scripts/lock_config_distribution.py --include-test-drive
  python research_scripts/lock_config_distribution.py --gen CM3 --format json --output outputs/tables/
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime
from pathlib import Path

import pandas as pd
from jinja2 import Environment, FileSystemLoader

REPO_ROOT = Path(__file__).resolve().parents[2]
_WS = REPO_ROOT / "workspace"
for p in (str(REPO_ROOT), str(_WS)):
    if p not in sys.path:
        sys.path.insert(0, p)

from knowledge.rules.definitions import load_business_definition  # noqa: E402
from operators.orders.filters import flag_test_orders  # noqa: E402
from operators.series_group_logic import apply_series_group_logic  # noqa: E402
from jobs.result_contract import build_success_contract  # noqa: E402

_BUSINESS_DEF = REPO_ROOT / "knowledge/rules/business_definition.json"
_ORDER_DATA = REPO_ROOT / "data/production" / "order_data.parquet"
_CONFIG_DATA = REPO_ROOT / "data/production" / "config_attribute.parquet"
_DEFAULT_TABLE = _WS / "outputs" / "tables"
_DEFAULT_REPORT = _WS / "outputs" / "reports"
_TEMPLATE_DIR = _WS.parent / "support/reports/templates"
_HTML_TEMPLATE = "config_distribution.html"
NON_RETAIL = {"试驾车", "大客户", "员工", "集团员工", "经销商员工", "享道", "仅批售", "项目", "展车", "海外"}
DEFAULT_GEN = "DM2"
# 核心 5 属性槽位 → 属性名别名集合（同一槽位不同代际命名不同，如 CM3 用「激光雷达」）
CORE_ATTR_ALIASES: dict[str, set[str]] = {
    "内饰": {"内饰"},
    "外饰": {"外饰"},
    "轮毂": {"轮毂"},
    "方向盘": {"方向盘"},
    "激光雷达": {"激光雷达", "超远距高精度激光雷达", "超远距高精度双激光雷达"},
}
CORE_ATTRS = list(CORE_ATTR_ALIASES)  # 核心槽位（顺序保留）
_ATTR_TO_SLOT = {alias: slot for slot, aliases in CORE_ATTR_ALIASES.items() for alias in aliases}


def is_core_attribute(attribute: str) -> bool:
    """属性名是否属于核心 5 属性槽位（按别名归一，如 激光雷达 / 超远距高精度激光雷达）。"""
    return attribute in _ATTR_TO_SLOT


def _retail_mask(order_type: pd.Series) -> pd.Series:
    ot = order_type.fillna("").astype("string")
    return ot.isin(["", "用户车"]) & ~ot.isin(NON_RETAIL)


def load_order(gen: str = DEFAULT_GEN) -> tuple[pd.DataFrame, pd.Timestamp]:
    bd = load_business_definition(_BUSINESS_DEF)
    periods = bd.get("time_periods", {})
    if gen not in periods:
        raise ValueError(f"代际 {gen!r} 未在 business_definition.time_periods 中定义")
    end = pd.Timestamp(periods[gen]["end"]).normalize()
    df = pd.read_parquet(_ORDER_DATA)
    df["lock_time"] = pd.to_datetime(df["lock_time"], errors="coerce")
    df = apply_series_group_logic(df, bd)
    return df, end


def compute_lock_config_distribution(
    as_of: pd.Timestamp | None = None,
    include_test_drive: bool = False,
    gen: str = DEFAULT_GEN,
) -> dict:
    """<gen> 上市以来锁单配置分布（可复用；供 CLI 与 launch 报告模块 7 引用）。

    gen = series_group_logic 代际标签（默认 DM2；可为任意 business_definition.time_periods
    中的代际，如 CM1/CM2/CM3）。计算层通用，不含车型特有配置语义
    （后者见 ls8_configuration_selection_report.py）。

    返回结构：
      - gen / n / covered / core_complete / core_total_orders
      - attrs: 各 Attribute 值分布（选择型，量度 = count/share per 锁单）
      - option_attrs: 是/否型选装项（拥有率 = yes / n）
      - launch / hi: 窗口起止
    """
    df, launch = load_order(gen)
    bd = load_business_definition(_BUSINESS_DEF)
    lo = launch
    max_lock = pd.to_datetime(df["lock_time"], errors="coerce").max()
    if as_of is None:
        as_of = pd.Timestamp(datetime.now().date()).normalize()
    hi = min(pd.Timestamp(as_of).normalize(), pd.Timestamp(max_lock).normalize())

    d2 = df[df["series_group_logic"].eq(gen) & df["lock_time"].notna()
            & (df["lock_time"] >= lo) & (df["lock_time"] < hi)].copy()
    if not include_test_drive:
        d2 = d2[_retail_mask(d2["order_type"])]
    # 剔除测试单（总部主理店 + 假身份号），与上市监控/上市报告锁单口径一致
    d2 = d2[~flag_test_orders(d2, bd)]
    locks = d2.drop_duplicates(subset=["order_number"])
    lock_ids = set(locks["order_number"].astype(str).str.strip())
    n = len(lock_ids)

    cfg = pd.read_parquet(_CONFIG_DATA)
    cfg["Order Number"] = cfg["Order Number"].astype(str).str.strip()
    sub = cfg[cfg["Order Number"].isin(lock_ids) & cfg["value"].notna()].copy()
    covered = int(sub["Order Number"].nunique())

    # 核心 5 属性完整覆盖（属性名按别名归一到槽位：激光雷达 / 超远距高精度激光雷达 视为同一槽位）
    sub["_slot"] = sub["Attribute"].map(_ATTR_TO_SLOT)
    per_order_slots = (sub.dropna(subset=["_slot"])
                       .groupby("Order Number")["_slot"].apply(set).to_dict())
    core_slots = set(CORE_ATTR_ALIASES)
    core_complete = sum(1 for o in lock_ids
                        if core_slots <= per_order_slots.get(o, set()))

    # 各 Attribute 值分布（value 去空后计数）
    attrs = []
    option_attrs = []
    core_total_orders = {
        slot: int(sub.loc[sub["Attribute"].isin(aliases), "Order Number"].nunique())
        for slot, aliases in CORE_ATTR_ALIASES.items()
    }
    for attr, grp in sub.groupby("Attribute"):
        vc = grp["value"].value_counts()
        vset = {str(v) for v in vc.index}
        is_binary = vset <= {"是", "否"} and "是" in vset
        if is_binary:
            yes = int(vc.get("是", 0))
            items = [{"value": "是（选装）", "count": yes,
                      "share": round(yes / n, 4)},
                     {"value": "否 / 未选", "count": int(n - yes),
                      "share": round(1 - yes / n, 4)}]
            option_attrs.append({"attribute": attr,
                                 "orders_with_value": int(grp["Order Number"].nunique()),
                                 "yes_count": yes, "items": items})
        else:
            items = [{"value": str(v), "count": int(cnt),
                      "share": round(int(cnt) / n, 4)} for v, cnt in vc.items()]
            attrs.append({"attribute": attr,
                          "orders_with_value": int(grp["Order Number"].nunique()),
                          "items": items})
    attrs.sort(key=lambda a: CORE_ATTRS.index(_ATTR_TO_SLOT[a["attribute"]])
               if a["attribute"] in _ATTR_TO_SLOT else len(CORE_ATTRS) + 1)

    return {
        "gen": gen,
        "launch": launch.date().isoformat(),
        "hi": hi.date().isoformat(),
        "include_test_drive": include_test_drive,
        "n": n, "covered": covered, "core_complete": core_complete,
        "core_total_orders": core_total_orders,
        "attrs": attrs, "option_attrs": option_attrs,
    }


def _resolve_attr_filter(raw: str | None) -> set[str] | None:
    """把 --attrs 的逗号分隔输入（属性名/别名）归一为核心槽位集合；None = 不过滤。"""
    if not raw:
        return None
    wanted: set[str] = set()
    unknown: list[str] = []
    for token in raw.replace("，", ",").split(","):
        name = token.strip()
        if not name:
            continue
        slot = _ATTR_TO_SLOT.get(name)
        if slot:
            wanted.add(slot)
        else:
            unknown.append(name)
    if unknown:
        print(f"⚠️ 未识别的属性（已忽略）: {', '.join(unknown)}；可选: {', '.join(CORE_ATTRS)}")
    return wanted or None


def _static_prefix(out_path: Path) -> str:
    try:
        return os.path.relpath(_WS.parent / "support/reports", out_path.resolve().parent)
    except ValueError:
        return ".."


def render_html(rc: dict, scope: dict, attrs: list[dict], option_attrs: list[dict],
                out_path: Path) -> None:
    env = Environment(loader=FileSystemLoader(str(_TEMPLATE_DIR)))
    template = env.get_template(_HTML_TEMPLATE)
    n = rc["n"]

    def _decorate(a: dict) -> dict:
        items = [{
            "value": str(it["value"]),
            "count": int(it["count"]),
            "share_pct": round(it["share"] * 100, 1),
            "bar_pct": round(it["share"] * 100, 2),
        } for it in a["items"]]
        return {
            "attribute": a["attribute"],
            "core": is_core_attribute(a["attribute"]),
            "orders_with_value": a["orders_with_value"],
            "coverage_pct": round(a["orders_with_value"] / n * 100, 1) if n else 0,
            "rows": items,
        }

    html = template.render(
        static_prefix=_static_prefix(out_path),
        title=f"{rc['gen']} 上市以来锁单配置分布",
        meta=f"{rc['gen']} · {rc['launch']} ~ {rc['hi']}",
        hero_title=f"{rc['gen']} 上市以来锁单配置分布",
        hero_subtitle=f"{rc['launch']} ~ {rc['hi']} · 零售锁单 {n} 单",
        kpis=[
            {"label": "锁单总数", "value": f"{n:,}", "hint": "零售口径，剔除测试单"},
            {"label": "配置可关联", "value": f"{rc['covered']:,}",
             "hint": f"{round(rc['covered'] / n * 100, 1) if n else 0}% 覆盖"},
            {"label": "核心配置完整", "value": f"{rc['core_complete']:,}",
             "hint": "5 核心属性齐备"},
        ],
        summary=rc.get("summary", ""),
        attrs=[_decorate(a) for a in attrs],
        option_attrs=[{
            "attribute": a["attribute"],
            "yes_count": a["yes_count"],
            "ownership_pct": round(a["yes_count"] / n * 100, 1) if n else 0,
        } for a in option_attrs],
        n=n,
        scope=scope,
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(html, encoding="utf-8")
    print(f"  HTML: {out_path.resolve()}")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="上市以来零售锁单配置分布（默认 DM2；--gen 指定代际）")
    p.add_argument("--gen", type=str, default=DEFAULT_GEN,
                   help=f"代际（series_group_logic 标签，默认 {DEFAULT_GEN}），如 DM2 / CM1 / CM2 / CM3")
    p.add_argument("--as-of", type=str, default=None, help="锁单截止日 YYYY-MM-DD（默认含数据最新完整日）")
    p.add_argument("--include-test-drive", action="store_true",
                   help="含试驾车锁单（默认零售口径：用户车/NaN）")
    p.add_argument("--format", choices=["terminal", "json"], default="terminal")
    p.add_argument("--output", type=str, default=None, help="JSON 输出目录")
    p.add_argument("--attrs", type=str, default=None,
                   help="仅看指定核心属性（逗号分隔），如 内饰,外饰；缺省=全部 5 核心属性")
    p.add_argument("--html", action="store_true", help="输出品牌化 HTML 报告")
    p.add_argument("--output-report", type=str, default=None, help="HTML 报告输出目录（默认 outputs/reports）")
    args = p.parse_args(argv)

    gen = args.gen
    try:
        rc = compute_lock_config_distribution(
            as_of=pd.Timestamp(args.as_of) if args.as_of else None,
            include_test_drive=args.include_test_drive,
            gen=gen,
        )
    except ValueError as exc:
        print(f"❌ {exc}")
        return 2
    n, covered, core_complete = rc["n"], rc["covered"], rc["core_complete"]
    launch = pd.Timestamp(rc["launch"])
    hi = pd.Timestamp(rc["hi"])
    if n == 0:
        print(f"无 {gen} 锁单（检查数据与窗口）")
        return 1

    attrs = rc["attrs"]
    option_attrs = rc["option_attrs"]
    core_total_orders = rc["core_total_orders"]

    attr_filter = _resolve_attr_filter(args.attrs)
    if attr_filter is not None:
        attrs = [a for a in attrs if _ATTR_TO_SLOT.get(a["attribute"]) in attr_filter]
        option_attrs = [a for a in option_attrs if _ATTR_TO_SLOT.get(a["attribute"]) in attr_filter]

    scope = {
        "data_source": "data/production/order_data.parquet + data/production/config_attribute.parquet",
        "time_window": {"type": "since_launch", "series": gen,
                        "start": launch.date().isoformat(), "end": hi.date().isoformat()},
        "filters": {"order_type": "用户车/NaN（零售）" if not args.include_test_drive
                    else "含试驾车（全口径）",
                    "test_orders": "剔除测试单（总部主理店 + 假身份号）",
                    "metric_definition": "配置分布 = config_attribute 中锁单订单的 Attribute/value 显示名分布；核心 5 属性 = 内饰/外饰/轮毂/方向盘/超远距高精度激光雷达；是/否型选装项按「是」占锁单比例计拥有率"},
    }
    result = {
        "summary": f"{gen} 上市以来锁单 {n} 单（{launch.date()} 起，至 {hi.date()}），"
                   f"配置可关联 {covered} 单；核心 5 配置完整 {core_complete} 单。",
        "metrics": {"lock_orders": n, "config_covered_orders": covered,
                    "core_complete_orders": core_complete,
                    "core_orders_with_value": core_total_orders,
                    "option_attrs": {a["attribute"]: a["yes_count"] for a in option_attrs}},
        "dimensions": [
            {"name": "attribute", "label": "配置属性",
             "items": [{"value": a["attribute"],
                        "metrics": {"orders_with_value": a["orders_with_value"]}} for a in attrs]}
        ],
        "tables": [
            {"name": f"{gen}_lock_core_config_distribution",
             "columns": ["attribute", "value", "count", "share"],
             "rows": [{"attribute": a["attribute"], "value": it["value"],
                       "count": it["count"], "share": it["share"]}
                      for a in attrs for it in a["items"]]},
            {"name": f"{gen}_lock_option_ownership",
             "columns": ["attribute", "yes_count", "total", "ownership"],
             "rows": [{"attribute": a["attribute"], "yes_count": a["yes_count"],
                       "total": n, "ownership": round(a["yes_count"] / n, 4)}
                      for a in option_attrs]},
        ],
    }
    contract = build_success_contract(
        script="research_scripts/lock_config_distribution.py",
        command="python research_scripts/lock_config_distribution.py" +
                (f" --gen {gen}" if gen != DEFAULT_GEN else "") +
                (" --include-test-drive" if args.include_test_drive else "") +
                (f" --attrs {args.attrs}" if args.attrs else "") +
                (" --html" if args.html else "") +
                (" --format json" if args.format == "json" else ""),
        scope=scope, result=result,
    )

    if args.html:
        report_scope = {
            "data_source": scope["data_source"],
            "time_window": f"{launch.date()} ~ {hi.date()}（{gen} 上市以来，零售锁单）",
            "filters": "零售口径（order_type = 用户车/NaN），剔除测试单（总部主理店 + 假身份号）；"
                       f"配置分布 = config_attribute 中锁单订单的 Attribute/value 显示名分布，占锁单总数 {n} 单比例",
        }
        out_dir = Path(args.output_report) if args.output_report else _DEFAULT_REPORT
        suffix = "_" + "_".join(s for s in CORE_ATTRS if attr_filter and s in attr_filter) if attr_filter else ""
        render_html(rc, report_scope, attrs, option_attrs,
                    out_dir / f"{gen}_lock_config_distribution{suffix}.html")

    if args.format == "json":
        out_dir = Path(args.output) if args.output else _DEFAULT_TABLE
        out_dir.mkdir(parents=True, exist_ok=True)
        out = out_dir / f"{gen}_lock_config_distribution.json"
        out.write_text(json.dumps(contract, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"已输出: {out}")
        return 0

    # terminal
    print(f"[Summary]")
    print(f"  {gen} 上市以来锁单 {n} 单；配置可关联 {covered} 单；核心 5 配置完整 {core_complete} 单。")
    print()
    for a in attrs:
        tag = "核心" if is_core_attribute(a["attribute"]) else ""
        print(f"[{a['attribute']}{(' · ' + tag) if tag else ''}] 关联 {a['orders_with_value']}/{n} 单")
        for it in a["items"]:
            bar = "#" * int(round(it["share"] * 60))
            print(f"  {str(it['value'])[:28]:<30} {it['count']:>4} ({it['share'] * 100:>5.1f}%) {bar}")
        print()
    if option_attrs:
        print("[选装项拥有率 · 是/锁单]")
        for a in option_attrs:
            own = a["yes_count"] / n if n else 0
            bar = "#" * int(round(own * 60))
            print(f"  {a['attribute']:<28} 是={a['yes_count']:>4} 单 ({own * 100:>5.1f}%) {bar}")
        print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
