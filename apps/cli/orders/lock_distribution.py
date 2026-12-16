"""Order lock breakdowns by city, region, family or model."""

import argparse
import json
import sys
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[3]
if not __package__:
    sys.path.insert(0, str(REPO_ROOT))

from data.loaders.orders import ORDER_PARQUET, read_lock_orders
from operators.lock_sample import lock_distribution, lock_sample
from jobs.result_contract import build_success_contract, save_contract_json, contract_to_terminal


def parse_args(mode):
    p = argparse.ArgumentParser(description="按城市、大区、车系或车型拆分锁单")
    if mode is None:
        p.add_argument("dimension", choices=["city", "model"])
    p.add_argument("--date", type=str, help="单日查询 (YYYY-MM-DD)")
    p.add_argument("--start-date", type=str, help="开始日期 (YYYY-MM-DD)")
    p.add_argument("--end-date", type=str, help="结束日期 (YYYY-MM-DD)")
    p.add_argument("--series", type=str, help="车系过滤")
    p.add_argument("--model", type=str, help="具体车型过滤")
    p.add_argument("--city", type=str, help="城市过滤")
    p.add_argument("--output", type=str, help="输出目录")
    p.add_argument("--format", type=str, default="terminal", choices=["terminal", "csv", "json"])
    p.add_argument("--limit", type=int, default=10, help="返回 TopN (默认 10)")
    if mode != "model":
        p.add_argument("--by-region", action="store_true", help="按大区分组")
    args = p.parse_args()
    if mode is None and args.dimension == "model" and args.by_region:
        p.error("--by-region 仅用于 city")
    return args

def resolve_time_range(args):
    if args.date:
        d = pd.Timestamp(args.date)
        return d, d + timedelta(days=1), args.date, "date"
    if args.start_date and args.end_date:
        s = pd.Timestamp(args.start_date)
        e = pd.Timestamp(args.end_date) + timedelta(days=1)
        return s, e, f"{args.start_date}~{args.end_date}", "range"
    yesterday = datetime.now() - timedelta(days=1)
    d = pd.Timestamp(yesterday.date())
    return d, d + timedelta(days=1), yesterday.strftime("%Y-%m-%d"), "date"

def main(mode=None):
    args = parse_args(mode)
    mode = mode or args.dimension
    t_start, t_end, t_label, tw_type = resolve_time_range(args)
    if mode == "city":
        group_by, group_label = (("parent_region_name", "大区") if args.by_region
                                 else ("license_city", "城市"))
        script = "apps/cli/orders/lock_distribution.py"
        metric = "COUNTD(order_number)"
    else:
        group_by, group_label = ("product_name", "车型") if args.series else ("series", "车系")
        script = "apps/cli/orders/lock_distribution.py"
        metric = "COUNTD(order_number WHERE lock_time IS NOT NULL)"
    orders = read_lock_orders(group_by=group_by, series=args.series, model=args.model, city=args.city)
    sample = lock_sample(orders, t_start, t_end, series=args.series, model=args.model, city=args.city)
    grouped = lock_distribution(sample, group_by)
    total = int(grouped.sum())
    top = grouped.head(args.limit)
    cmd = "python " + " ".join(sys.argv)

    items = []
    for name, count in top.items():
        items.append({"value": str(name), "metrics": {"lock_count": int(count), "share": round(count / total, 4)}})

    time_window = {"type": tw_type}
    if tw_type == "date":
        time_window["date"] = t_label; time_window["start_date"] = t_label; time_window["end_date"] = t_label
    else:
        time_window["start_date"] = args.start_date; time_window["end_date"] = args.end_date

    scope = {
        "data_source": str(ORDER_PARQUET),
        "time_window": time_window,
        "filters": {"series": args.series, "model": args.model, "city": args.city},
        "metric_definition": f"lock_count = {metric}, grouped by {group_by}",
    }
    # Published model tables retain their historical row key.
    row_key = "series" if mode == "model" else group_by
    result = {
        "summary": f"{t_label} 锁单数 (按{group_label}): {total}",
        "metrics": {"total_lock_count": total},
        "dimensions": [{"name": group_by, "items": items}],
        "tables": [{"name": f"lock_by_{mode}", "columns": [group_by, "lock_count", "share"],
                     "rows": [{row_key: i["value"], "lock_count": i["metrics"]["lock_count"], "share": i["metrics"]["share"]} for i in items]}],
    }
    artifacts = {}
    out_dir = Path(args.output) if args.output else REPO_ROOT / "outputs" / "tables"
    if args.format == "csv" or (args.output and args.format == "terminal"):
        out_dir.mkdir(parents=True, exist_ok=True)
        fname = f"{t_label}_lock_by_{group_label}.csv"
        grouped.reset_index().to_csv(out_dir / fname, index=False)
        artifacts["csv"] = str(out_dir / fname)

    top_entities = [{"field": group_by, "value": str(v), "metrics": {"lock_count": int(c)}}
                    for v, c in top.head(5).items()]
    ctx = {"metric": "lock_count", "group_by": group_by,
           "available_dimensions": ["series", "product_name", "license_city", "store_city"] + (["parent_region_name"] if mode == "city" else []),
           "top_entities": top_entities}
    if tw_type == "date": ctx["date"] = t_label
    else: ctx.update({"start_date": args.start_date, "end_date": args.end_date})
    if args.series: ctx["series"] = args.series

    contract = build_success_contract(
        script=script, command=cmd, scope=scope,
        result=result, artifacts=artifacts, followup_context=ctx,
    )

    if args.format == "json":
        if args.output:
            save_contract_json(contract, out_dir / f"{t_label}_lock_by_{group_label}.json")
        else:
            print(json.dumps(contract, ensure_ascii=False, indent=2))
    else:
        print(contract_to_terminal(contract))

    return grouped

if __name__ == "__main__":
    main()
