#!/usr/bin/env python
"""
每日锁单数统计

用法:
    python apps/cli/orders/daily_lock_count.py                                        # 昨天
    python apps/cli/orders/daily_lock_count.py --date 2026-06-01                      # 指定日期
    python apps/cli/orders/daily_lock_count.py --start-date 2026-06-01 --end-date 2026-06-10
    python apps/cli/orders/daily_lock_count.py --series LS8                           # 指定车系
    python apps/cli/orders/daily_lock_count.py --format csv --output outputs/tables/
"""

import sys, argparse, json
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT))
import pandas as pd
from datetime import datetime, timedelta

from data.loaders.orders import ORDER_PARQUET, read_lock_orders
from knowledge.rules.order_scope import daily_selector, launch_day, local_rules
from operators.lock_sample import count_locks, lock_sample
from workspace.utils.result_contract import build_success_contract, save_contract_json, contract_to_terminal

def parse_args():
    p = argparse.ArgumentParser(description="每日锁单数统计")
    p.add_argument("--date", type=str, help="单日查询 (YYYY-MM-DD)")
    p.add_argument("--start-date", type=str, help="开始日期 (YYYY-MM-DD)")
    p.add_argument("--end-date", type=str, help="结束日期 (YYYY-MM-DD)")
    p.add_argument("--series", type=str, help="车系过滤 (LS6/L6/LS8/LS9)")
    p.add_argument("--model", type=str, help="具体车型过滤")
    p.add_argument("--city", type=str, help="城市过滤 (license_city)")
    p.add_argument("--output", type=str, help="输出目录 (默认 outputs/tables/)")
    p.add_argument("--since-launch", type=str, default=None,
                   help="从 business_definition 中该车系的上市日开始计算，覆盖 --start-date")
    p.add_argument("--format", type=str, default="terminal", choices=["terminal", "csv", "json"])
    return p.parse_args()

def resolve_time_range(args, rules):
    if args.since_launch:
        series = args.since_launch
        ld = launch_day(rules, series)
        if ld is None:
            print(f"错误: business_definition 中未找到 {series} 的上市时间", file=sys.stderr)
            sys.exit(1)
        s = pd.Timestamp(ld)
        e = pd.Timestamp(datetime.now().date()) + timedelta(days=1)
        return s, e, f"{ld}~now", "range"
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


def main():
    args = parse_args()
    series_filter = args.series or args.since_launch
    rules = local_rules() if series_filter else None
    t_start, t_end, t_label, tw_type = resolve_time_range(args, rules)
    selector = daily_selector(series_filter, rules)
    orders = read_lock_orders(series=series_filter and selector == "family",
                              model=args.model or selector == "generation", city=args.city)
    sample = lock_sample(orders, t_start, t_end, series=series_filter, selector=selector,
                         rules=rules, model=args.model, city=args.city)
    total = count_locks(sample)
    cmd = "python " + " ".join(sys.argv)

    time_window = {"type": tw_type}
    if tw_type == "date":
        time_window["date"] = t_label
        time_window["start_date"] = t_label
        time_window["end_date"] = t_label
    elif args.since_launch:
        time_window["start_date"] = t_start.strftime("%Y-%m-%d")
        time_window["end_date"] = (t_end - timedelta(days=1)).strftime("%Y-%m-%d")
        time_window["since_launch"] = args.since_launch
    else:
        time_window["start_date"] = args.start_date
        time_window["end_date"] = args.end_date

    scope = {
        "data_source": str(ORDER_PARQUET),
        "time_window": time_window,
        "filters": {"series": series_filter, "model": args.model, "city": args.city},
        "metric_definition": "lock_count = COUNTD(order_number WHERE lock_time IS NOT NULL)",
    }
    result = {
        "summary": f"{t_label} 锁单数: {total}",
        "metrics": {"total_lock_count": total},
    }
    artifacts = {}
    out_dir = Path(args.output) if args.output else REPO_ROOT / "outputs" / "tables"
    if args.format == "csv" or (args.output and args.format == "terminal"):
        out_dir.mkdir(parents=True, exist_ok=True)
        fname = f"{t_label}_daily_lock_count.csv"
        pd.DataFrame([{"time": t_label, "lock_count": total}]).to_csv(out_dir / fname, index=False)
        artifacts["csv"] = str(out_dir / fname)

    ctx = {"metric": "lock_count", "available_dimensions": ["series", "product_name", "license_city", "store_city"]}
    if tw_type == "date": ctx["date"] = t_label
    elif args.since_launch: ctx.update({"since_launch": args.since_launch})
    else: ctx.update({"start_date": args.start_date, "end_date": args.end_date})
    if series_filter: ctx["series"] = series_filter

    contract = build_success_contract(
        script="scripts/daily_lock_count.py", command=cmd, scope=scope,
        result=result, artifacts=artifacts, followup_context=ctx,
    )

    if args.format == "json":
        if args.output:
            save_contract_json(contract, out_dir / f"{t_label}_daily_lock_count.json")
        else:
            print(json.dumps(contract, ensure_ascii=False, indent=2))
    else:
        print(contract_to_terminal(contract))

    return total

if __name__ == "__main__":
    main()
