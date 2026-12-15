#!/usr/bin/env python
"""
当前业务状态排查 — 库存 × Backlog × 风险暴露

对任意观察日（含历史时点）输出三个核心水位指标（分车系 + 合计）:
    1. 库存数        = 国内 DC 在库_未开票（delivery_inventory 快照，排除海外/上汽国际）
    2. 待开票未退订  = 锁单 & 未开票 & 未退订
    3. 风险暴露      = (1 − 有效率) × 待开票未退订 = 悬置池 − ELOE

另补充三项经营水位指标:
    4. 30 日日均下发线索 = 过去 30 日下发线索数 / 30（assign_data，整体口径）
    5. 有效门店数 × 单店日均 = 近 30 日日均下发门店数 × 日均线索/门店（assign_data，整体口径）
    6. 库存覆盖天数 MOS = 库存数 / 近 30 日日均开票销量（零售开票剔除对公）

point-in-time 口径（重要）:
    --as-of 支持任意历史时点；Backlog/风险暴露按 as-of 状态重建（与 backlog_rate_trend_report
    同口径）：观察点之后才开票/退订的订单仍计入当时池子；PIT ELOE 对已知结局取确定值
    （最终开票→1，已退订→0），仅仍悬置订单用模型概率（Age-only / Age×Series）。
    库存快照用 real_in_dc_time / 出库·开票时间戳按观察日重建。

用法:
    python business_scripts/current_state_diagnosis.py                          # 最新数据日
    python business_scripts/current_state_diagnosis.py --as-of 2025-04-17       # 历史时点
    python business_scripts/current_state_diagnosis.py --series LS8
    python business_scripts/current_state_diagnosis.py --format json --output outputs/tables/

依赖:
    dataset/delivery_inventory.parquet, dataset/order_data.parquet
    operators/dealer_unsold_inventory.py, operators/effective_locked_orders.py
"""

import sys, argparse, json
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))
_WS_ROOT = Path(__file__).resolve().parents[1]
if str(_WS_ROOT) not in sys.path:
    sys.path.insert(0, str(_WS_ROOT))

import pandas as pd
import numpy as np
from data.loaders.orders import load_order_data
from jobs.result_contract import build_success_contract, save_contract_json, contract_to_terminal

from operators.assign_conversion import _parse_cn_date  # noqa: E402

INVENTORY_PARQUET = REPO_ROOT / "dataset" / "delivery_inventory.parquet"
ASSIGN_CSV = REPO_ROOT / "dataset" / "assign_data.csv"
from operators.inventory_state import (
    LEAD_WINDOW_DAYS,
    OVERSEAS,
    SERIES_MAP,
    SERIES_ORDER,
    TRAIN_WINDOW,
    MATURITY,
    SHRINKAGE,
    compute_pit_backlog,
    compute_inventory_snapshot,
    compute_leads_metrics,
    compute_sales_30d,
    coverage_days,
)


def parse_args():
    p = argparse.ArgumentParser(description="当前业务状态排查 — 库存 × Backlog × 风险暴露")
    p.add_argument("--as-of", type=str, default=None, help="观察日 (YYYY-MM-DD，默认最新数据日)")
    p.add_argument("--series", type=str, default=None, help="车系过滤 (LS6/L6/LS8/LS9/LS7/L7)")
    p.add_argument("--format", type=str, default="terminal", choices=["terminal", "json", "csv"])
    p.add_argument("--output", type=str, help="输出目录 (csv/json 需要)")
    return p.parse_args()


def main():
    args = parse_args()
    cmd = "python " + " ".join(sys.argv)

    odf = load_order_data()
    as_of_default = odf["lock_time"].max().normalize()
    as_of = pd.Timestamp(args.as_of) if args.as_of else as_of_default

    # ── 库存 ──
    df_inv = pd.read_parquet(INVENTORY_PARQUET)
    inventory = compute_inventory_snapshot(df_inv, odf, as_of, args.series)

    # ── 下发线索 / 有效门店 / 库存覆盖天数（经营水位指标）──
    assign_df = None
    try:
        _a = pd.read_csv(ASSIGN_CSV)
        _a["_date"] = _parse_cn_date(_a["Assign Time 年/月/日"])
        assign_df = _a[_a["_date"].notna()]
    except Exception:
        assign_df = None
    leads = compute_leads_metrics(assign_df, as_of) if assign_df is not None else None
    sales_30d = compute_sales_30d(odf, as_of, args.series)

    # ── Backlog（待开票未退订）+ ELOE / 风险暴露：point-in-time 重建（任意观察日）──
    roll = compute_pit_backlog(odf, as_of, pool_window="rolling", model="series",
                               series=args.series)
    ytd = compute_pit_backlog(odf, as_of, pool_window="cumulative", model="age",
                              series=args.series)
    if roll is None or ytd is None:
        sys.exit(f"❌ {as_of.date()} 时点训练样本或观察池不足，无法重建")

    pending_by_series = {s: v["pending"] for s, v in roll["by_series"].items()}
    eff_by_series = {s: v["effective"] for s, v in roll["by_series"].items()}
    at_risk_ytd_by_series = {s: v["at_risk"] for s, v in ytd["by_series"].items()}
    at_risk_ytd = ytd["at_risk"]
    pending_ytd = ytd["pending"]
    rate_ytd = ytd["rate"]
    ytd_start = f"{as_of.year}-01-01"

    rows = []
    for m in SERIES_ORDER:
        if args.series and m != args.series:
            continue
        inv_c = inventory["by_series"].get(m, 0)
        pend = pending_by_series.get(m, 0)
        eff = eff_by_series.get(m, 0.0)
        rate = round(eff / pend, 4) if pend else None
        at_risk = round(pend - eff, 1) if pend else None
        sales_c = int(sales_30d.get(m, 0))
        rows.append({
            "series": m,
            "inventory": inv_c,
            "sales_30d": sales_c,
            "coverage_days": coverage_days(inv_c, sales_c),
            "pending": int(pend),
            "effective_rate": rate,
            "at_risk": at_risk,
            "at_risk_ytd": at_risk_ytd_by_series.get(m),
        })

    total_inventory = sum(r["inventory"] for r in rows)
    total_pending = sum(r["pending"] for r in rows)
    total_at_risk = round(sum(r["at_risk"] or 0 for r in rows), 1)
    total_rate = round((total_pending - total_at_risk) / total_pending, 4) if total_pending else None
    total_sales_30d = sum(r["sales_30d"] for r in rows)
    total_coverage = coverage_days(total_inventory, total_sales_30d)

    summary = (f"库存 {total_inventory:,} 台 · 待开票未退订 {total_pending:,} 单 · "
               f"有效率 {total_rate:.1%} · 风险暴露(滚动365d) {total_at_risk:,.0f} 单 · "
               f"风险暴露({as_of.year}当年累计) {at_risk_ytd:,.0f} 单"
               if at_risk_ytd is not None else
               f"库存 {total_inventory:,} 台 · 待开票未退订 {total_pending:,} 单 · "
               f"有效率 {total_rate:.1%} · 风险暴露(滚动365d) {total_at_risk:,.0f} 单")
    if leads:
        summary += (f"\n下发线索(近30日) 日均 {leads['leads_30d_avg']:,.1f} 条 · "
                    f"有效门店日均 {leads['effective_stores_avg']:,.1f} 家 · "
                    f"单店日均 {leads['leads_per_store_daily']:,.1f} 条")
    if total_coverage is not None:
        summary += f"\n库存覆盖天数(近30日开票口径) {total_coverage:,.1f} 天"

    # ── 输出 ──
    if args.format == "terminal":
        print(f"当前业务状态排查（截至 {as_of.date()}）")
        print(f"  {summary}")
        print()
        hdr = (f"{'车型':<5}{'库存数':>8}{'近30日销量':>10}{'覆盖天数':>8}"
               f"{'待开票未退订':>12}{'有效率':>9}{'风险暴露(滚动)':>12}{'风险暴露(当年)':>12}")
        print(hdr)
        print("-" * len(hdr))
        for r in rows:
            rate_s = f"{r['effective_rate']:.1%}" if r["effective_rate"] is not None else "—"
            atr_s = f"{r['at_risk']:,.0f}" if r["at_risk"] is not None else "—"
            atr_ytd_s = f"{r['at_risk_ytd']:,.0f}" if r["at_risk_ytd"] is not None else "—"
            cov_s = f"{r['coverage_days']:,.1f}" if r["coverage_days"] is not None else "—"
            print(f"{r['series']:<5}{r['inventory']:>8,}{r['sales_30d']:>10,}{cov_s:>8}"
                  f"{r['pending']:>12,}{rate_s:>9}{atr_s:>12}{atr_ytd_s:>12}")
        print("-" * len(hdr))
        total_rate_s = f"{total_rate:.1%}" if total_rate is not None else "—"
        total_at_risk_ytd_s = f"{at_risk_ytd:,.0f}" if at_risk_ytd is not None else "—"
        total_cov_s = f"{total_coverage:,.1f}" if total_coverage is not None else "—"
        print(f"{'合计':<5}{total_inventory:>8,}{total_sales_30d:>10,}{total_cov_s:>8}"
              f"{total_pending:>12,}{total_rate_s:>9}{total_at_risk:>12,.0f}{total_at_risk_ytd_s:>12}")
        if at_risk_ytd is not None:
            print(f"\n风险暴露（{as_of.year} 当年累计，Age-only，与 backlog_rate_trend_report 同口径）"
                  f"：{at_risk_ytd:,.0f} 单（待开票未退订 {pending_ytd:,} 单，有效率 {rate_ytd:.1%}）")
        return

    result_data = {
        "as_of": str(as_of.date()),
        "summary": summary,
        "metrics": {
            "inventory_total": total_inventory,
            "pending_total": total_pending,
            "effective_rate": total_rate,
            "at_risk_total": total_at_risk,
            "at_risk_ytd": at_risk_ytd,
            "leads_30d_avg": leads["leads_30d_avg"] if leads else None,
            "effective_stores_avg": leads["effective_stores_avg"] if leads else None,
            "leads_per_store_daily": leads["leads_per_store_daily"] if leads else None,
            "sales_30d_total": total_sales_30d,
            "inventory_coverage_days": total_coverage,
        },
        "inventory": {"total": total_inventory, "by_series": inventory["by_series"]},
        "backlog": {
            "pending_total": total_pending,
            "effective_rate": total_rate,
            "at_risk_total": total_at_risk,
            "ytd": {
                "start": ytd_start,
                "pending": pending_ytd,
                "effective_rate": rate_ytd,
                "at_risk": at_risk_ytd,
                "model": "age",
            },
        },
        "leads": leads,
        "mos": {
            "window_days": LEAD_WINDOW_DAYS,
            "sales_30d_total": total_sales_30d,
            "inventory_coverage_days": total_coverage,
        },
        "rows": rows,
    }
    contract = build_success_contract(
        script="business_scripts/current_state_diagnosis.py",
        command=cmd,
        scope={
            "data_source": f"{INVENTORY_PARQUET}; dataset/order_data.parquet; {ASSIGN_CSV}",
            "time_window": {"as_of": str(as_of.date())},
            "filters": {"series": args.series},
            "metric_definition": (
                "库存=国内DC在库_未开票快照(按观察日时间戳重建); "
                "待开票未退订=锁单&未开票&未退订(point-in-time as-of重建); "
                "风险暴露=(1−有效率)×待开票未退订=悬置池−ELOE; "
                "滚动365d=Age×Series; 当年累计=当年1月1日起+Age-only(与backlog_rate_trend_report同口径); "
                "30日日均下发线索=过去30日下发线索数/30(assign_data整体口径,窗口不跨as-of); "
                "有效门店数=近30日下发门店数日均; 单店日均=30日日均下发线索/有效门店数; "
                "库存覆盖天数=库存数/近30日日均开票销量(零售开票剔除对公)"
            ),
        },
        result=result_data,
        followup_context={
            "metric": "current_state_diagnosis",
            "as_of": str(as_of.date()),
            "available_dimensions": ["series", "city", "model"],
            "top_entities": [{"field": "series", "value": r["series"],
                              "metrics": {"at_risk": r["at_risk"]}} for r in rows],
        },
    )

    if args.format == "json":
        print(json.dumps(contract, ensure_ascii=False, indent=2))
    else:
        out_dir = Path(args.output) if args.output else _WS_ROOT / "outputs" / "tables"
        out_dir.mkdir(parents=True, exist_ok=True)
        out_csv = out_dir / f"current_state_diagnosis_{as_of:%Y%m%d}.csv"
        pd.DataFrame(rows).to_csv(out_csv, index=False, encoding="utf-8-sig")
        print(summary)
        print(f"CSV: {out_csv}")


if __name__ == "__main__":
    main()
