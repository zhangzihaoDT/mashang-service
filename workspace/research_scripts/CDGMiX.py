"""生成 CDGMiX 月度车型锁单分布 HTML 报告。

默认按业务定义纳入 LS6 和 L6 全部代际。报告按车系族分区，
并在族内按最新代际到最早代际排序。可用 --series 指定代际，
或用 --family 指定车系族。默认输出到 workspace/outputs/reports/。

从仓库根目录运行：
    python workspace/research_scripts/CDGMiX.py --month 2026-11
    python workspace/research_scripts/CDGMiX.py --month 2026-08 --series CM2 DM1
"""

import argparse
import html
import json
import re
import sys
from datetime import datetime
from pathlib import Path

import pandas as pd

REPO = Path(__file__).resolve().parents[2]
WS = REPO / "workspace"
for path in (REPO, WS):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from utils.monitors.series_group import apply_series_group_logic
from utils.orders.filters import flag_test_orders
from utils.paths import BUSINESS_DEFINITION_PATH
from operators.product_attributes import UNKNOWN, resolve_product_attributes

ORDER_PARQUET = REPO / "dataset" / "order_data.parquet"
DEFAULT_FAMILIES = ["LS6", "L6"]

# split=True 的代际按共享动力解析器分成纯电/增程卡片。
SERIES_DISPLAY = {
    "CM0": {"split": False},
    "CM1": {"split": True},
    "CM2": {"split": True},
    "CM3": {"split": True},
    "DM0": {"split": False},
    "DM1": {"split": False},
    "DM2": {"split": True},
}

POWER_COLORS = {
    "纯电": "#174A7C",
    "增程": "#D79A36",
    UNKNOWN: "#6B7280",
    "合并": "#4F6F82",
}


def resolve_family_series(bd: dict, families: list[str]) -> list[str]:
    """按业务定义解析车系族代际；族内顺序在报告中统一反转为新到旧。"""
    mapping = bd.get("model_series_mapping", {})
    out: list[str] = []
    for family in families:
        if family not in mapping:
            raise SystemExit(
                f"❌ 车系族 {family} 未在 model_series_mapping 登记，可选: {sorted(mapping)}"
            )
        for series in mapping[family]:
            if series not in out:
                out.append(series)
    return out


def order_by_family(
    bd: dict, series_list: list[str], requested_families: list[str] | None
) -> tuple[list[tuple[str, list[str]]], list[str]]:
    """依业务定义分族，并将族内代际按新到旧排序。"""
    mapping = bd.get("model_series_mapping", {})
    selected = set(series_list)
    if requested_families is None:
        family_order = [
            family
            for family, members in mapping.items()
            if any(series in selected for series in members)
        ]
    else:
        family_order = list(dict.fromkeys(requested_families))

    grouped: list[tuple[str, list[str]]] = []
    ordered_series: list[str] = []
    assigned: set[str] = set()
    for family in family_order:
        members = [series for series in reversed(mapping.get(family, [])) if series in selected]
        if members:
            grouped.append((family, members))
            ordered_series.extend(members)
            assigned.update(members)

    # 兼容业务定义中尚未登记族映射、但已登记分组规则的显式代际。
    remaining = [series for series in series_list if series not in assigned]
    if remaining:
        grouped.append(("其他", remaining))
        ordered_series.extend(remaining)
    return grouped, ordered_series


def parse_args(bd: dict | None = None):
    default_series = resolve_family_series(bd, DEFAULT_FAMILIES) if bd else []
    parser = argparse.ArgumentParser(
        description="CDG 月度车型锁单分布报告（按车系族分区、代际倒序）"
    )
    parser.add_argument("--month", type=str, default="2026-08", help="月份 (YYYY-MM)")
    parser.add_argument(
        "--series",
        nargs="+",
        default=None,
        help=f"显式指定代际集合（默认按车系族自动解析: {' '.join(default_series) or 'LS6+L6 全代际'}）",
    )
    parser.add_argument(
        "--family",
        nargs="+",
        default=None,
        help=f"按车系族纳入（默认 {' '.join(DEFAULT_FAMILIES)}），与 --series 互斥",
    )
    parser.add_argument(
        "--output",
        type=str,
        default=None,
        help="输出 HTML 路径（默认 outputs/reports/CDG_<month>_lock.html）",
    )
    parser.add_argument(
        "--keep-empty",
        action="store_true",
        help="保留零单的动力分支卡片（零单代际始终显示）",
    )
    return parser.parse_args()


def validate_month(month: str) -> tuple[pd.Timestamp, pd.Timestamp, str]:
    if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", month):
        raise SystemExit(f"❌ 月份格式无效: {month!r}，请使用 YYYY-MM")
    start = pd.Timestamp(f"{month}-01")
    end = start + pd.offsets.MonthBegin(1)
    year, month_number = month.split("-")
    return start, end, f"{year}年{int(month_number)}月"


def select_monthly_locked_orders(
    order: pd.DataFrame, start: pd.Timestamp, end: pd.Timestamp
) -> pd.DataFrame:
    """按 schema 锁单定义取统计窗口内的订单：lock_time 非空、左闭右开。"""
    return order[
        order["lock_time"].notna()
        & (order["lock_time"] >= start)
        & (order["lock_time"] < end)
    ].copy()


def prepare_locked_orders(
    locked_month: pd.DataFrame, bd: dict, series_list: list[str]
) -> pd.DataFrame:
    """对月度锁单应用业务分组，并检查订单在分组维度上的唯一归属。"""
    locked = locked_month.copy()
    locked = apply_series_group_logic(locked, bd)
    locked = locked[locked["series_group_logic"].isin(series_list)].copy()

    missing_order_numbers = int(locked["order_number"].isna().sum())
    if missing_order_numbers:
        print(
            f"⚠️ 目标代际有 {missing_order_numbers:,} 行缺少 order_number；"
            "按 COUNTD 口径不计入锁单数。"
        )
    locked = locked[locked["order_number"].notna()].copy()

    # 同一订单重复行可去重；若其车型/代际/动力属性冲突，则不能安全拆分。
    locked["power_type"] = resolve_product_attributes(locked, bd).power_type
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


def percentage(value: int, denominator: int) -> float:
    return value / denominator * 100 if denominator else 0.0


def format_percentage(value: int, denominator: int) -> str:
    share = percentage(value, denominator)
    if value > 0 and share < 0.05:
        return "&lt;0.1%"
    return f"{share:.1f}%"


def render_product_table(
    subset: pd.DataFrame, color: str, *, empty_message: str = "当月无锁单"
) -> str:
    if subset.empty:
        return f'<p class="empty-note">{html.escape(empty_message)}</p>'

    products = subset["product_name"].fillna("未标注车型").astype(str)
    counts = products.value_counts(sort=False).sort_values(ascending=False)
    total = int(counts.sum())
    rows = []
    for product_name, count in counts.items():
        share = percentage(int(count), total)
        safe_name = html.escape(str(product_name))
        rows.append(
            "<tr>"
            f"<td>{safe_name}</td>"
            f'<td class="num">{int(count):,}</td>'
            '<td class="bar-cell"><div class="bar-track">'
            f'<div class="bar" style="width:{share:.1f}%;background:{color};"></div>'
            "</div></td>"
            f'<td class="num">{share:.1f}%</td>'
            "</tr>"
        )
    return (
        '<table class="data-table">'
        "<thead><tr><th>车型</th><th class=\"num\">锁单数</th>"
        "<th>占比图示</th><th class=\"num\">占比</th></tr></thead>"
        f"<tbody>{''.join(rows)}</tbody></table>"
    )


def render_generation(
    series: str, family_df: pd.DataFrame, keep_empty: bool
) -> str:
    series_df = family_df[family_df["series_group_logic"].eq(series)]
    total = int(series_df["order_number"].nunique())
    safe_series = html.escape(series)
    config = SERIES_DISPLAY.get(series, {"split": False})

    if total == 0:
        body = '<p class="empty-note">当月无锁单，仍保留该代际以呈现完整统计范围。</p>'
    elif config["split"]:
        branches = ["纯电", "增程", UNKNOWN]
        branch_cards = []
        present_types = set(series_df["power_type"].dropna().astype(str))
        unexpected_types = present_types - {"纯电", "增程", UNKNOWN}
        if unexpected_types:
            raise SystemExit(
                f"❌ {series} 存在未配置动力分类 {sorted(unexpected_types)}，未生成报告"
            )
        for power_type in branches:
            branch_df = series_df[series_df["power_type"].eq(power_type)]
            branch_total = int(branch_df["order_number"].nunique())
            if branch_total == 0 and not keep_empty:
                continue
            display_power = "动力未知" if power_type == UNKNOWN else power_type
            branch_cards.append(
                '<div class="power-branch">'
                f'<div class="branch-heading"><strong>{html.escape(display_power)}</strong>'
                f'<span>{branch_total:,} 单 · {percentage(branch_total, total):.1f}%</span></div>'
                f'{render_product_table(branch_df, POWER_COLORS.get(power_type, POWER_COLORS[UNKNOWN]))}'
                "</div>"
            )
        # 解析器返回未识别动力时，确保未知项不会静默丢失。
        body = f'<div class="branch-grid">{"".join(branch_cards)}</div>'
    else:
        body = render_product_table(series_df, POWER_COLORS["合并"])

    return (
        '<article class="generation-card">'
        f'<div class="generation-heading"><h3>{safe_series}</h3>'
        f'<strong>{total:,} 单</strong></div>'
        f"{body}</article>"
    )


def render_family_summary(
    family_groups: list[tuple[str, list[str]]], df: pd.DataFrame, monthly_total: int
) -> str:
    rows = []
    report_total = int(df["order_number"].nunique())
    rows.append(
        "<tr><td><strong>全部车型</strong></td>"
        f'<td class="num">{monthly_total:,}</td>'
        f'<td class="num">{format_percentage(monthly_total, monthly_total)}</td></tr>'
    )
    rows.append(
        '<tr class="generation-summary"><td>本报告纳入范围</td>'
        f'<td class="num">{report_total:,}</td>'
        f'<td class="num">{format_percentage(report_total, monthly_total)}</td></tr>'
    )
    for family, series_list in family_groups:
        family_df = df[df["series_group_logic"].isin(series_list)]
        family_total = int(family_df["order_number"].nunique())
        rows.append(
            f"<tr><td><strong>{html.escape(family)}</strong></td>"
            f'<td class="num">{family_total:,}</td>'
            f'<td class="num">{format_percentage(family_total, monthly_total)}</td></tr>'
        )
        for series in series_list:
            series_total = int(
                family_df.loc[
                    family_df["series_group_logic"].eq(series), "order_number"
                ].nunique()
            )
            rows.append(
                f'<tr class="generation-summary"><td>↳ {html.escape(series)}</td>'
                f'<td class="num">{series_total:,}</td>'
                f'<td class="num">{format_percentage(series_total, monthly_total)}</td></tr>'
            )
    return (
        '<section class="summary-card">'
        '<div class="section-heading"><h2>总览</h2>'
        f'<strong class="grand-total">当月总锁单 {monthly_total:,} 单</strong></div>'
        '<table class="data-table"><thead><tr><th>车系 / 代际</th>'
        '<th class="num">锁单数</th><th class="num">占全部车型总计</th></tr></thead>'
        f"<tbody>{''.join(rows)}</tbody></table></section>"
    )


def main():
    bd = json.loads(BUSINESS_DEFINITION_PATH.read_text(encoding="utf-8"))
    args = parse_args(bd)

    if args.series and args.family:
        raise SystemExit("❌ --series 与 --family 互斥，请只指定其一")

    if args.series:
        series_list = list(dict.fromkeys(args.series))
        requested_families = None
        scope_desc = "显式指定代际"
    else:
        requested_families = list(args.family) if args.family else list(DEFAULT_FAMILIES)
        series_list = resolve_family_series(bd, requested_families)
        scope_desc = f"车系族 {' + '.join(requested_families)} 全代际（自动解析）"

    unknown_series = [
        series for series in series_list if series not in bd.get("series_group_logic", {})
    ]
    if unknown_series:
        raise SystemExit(f"❌ 未在 series_group_logic 登记的代际: {unknown_series}")

    family_groups, series_list = order_by_family(bd, series_list, requested_families)
    start, end, month_cn = validate_month(args.month)

    order = pd.read_parquet(ORDER_PARQUET)
    monthly_locked = select_monthly_locked_orders(order, start, end)
    test_mask = flag_test_orders(monthly_locked, bd)
    excluded_test_order_numbers = set(
        monthly_locked.loc[test_mask, "order_number"].dropna().unique()
    )
    excluded_test_count = len(excluded_test_order_numbers)
    # 按订单号剔除，避免同一订单存在多行时只过滤命中的那一行。
    if excluded_test_order_numbers:
        monthly_locked = monthly_locked[
            ~monthly_locked["order_number"].isin(excluded_test_order_numbers)
        ].copy()
    monthly_total = int(monthly_locked["order_number"].nunique())
    df = prepare_locked_orders(monthly_locked, bd, series_list)
    grand_total = int(df["order_number"].nunique())
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    title_short = " / ".join(series_list)

    family_sections = []
    for family, members in family_groups:
        family_df = df[df["series_group_logic"].isin(members)]
        family_total = int(family_df["order_number"].nunique())
        generation_cards = "".join(
            render_generation(series, family_df, args.keep_empty) for series in members
        )
        family_sections.append(
            '<section class="family-section">'
            '<div class="family-heading">'
            f'<h2>{html.escape(family)}</h2>'
            f'<span>{family_total:,} 单 · 占全部车型 {format_percentage(family_total, monthly_total)}</span>'
            "</div>"
            f'<div class="generation-list">{generation_cards}</div>'
            "</section>"
        )

    output = Path(args.output) if args.output else None
    if output is not None:
        if not output.is_absolute():
            output = WS / output
    else:
        if args.family or series_list != ["CM2", "DM1"]:
            suffix = f"_{'-'.join(series_list)}"
        else:
            suffix = ""
        output = WS / "outputs" / "reports" / f"CDG_{args.month}_lock{suffix}.html"

    safe_title = html.escape(title_short)
    source = f"dataset/order_data.parquet"
    html_report = f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1.0">
<title>{safe_title} {html.escape(month_cn)}锁单分布</title>
<link rel="stylesheet" href="../../templates/report_style.css">
<style>
  .container{{max-width:1120px;padding:0 24px;margin:0 auto;}}
  .hero{{padding:36px 0 24px;}}
  .hero h1{{font-size:28px;}}
  .summary-card,.family-section,.scope-card{{
    background:#fff;border-radius:12px;padding:20px 24px;margin:0 0 24px;
    box-shadow:0 1px 4px rgba(6,33,61,.06);
  }}
  .section-heading,.family-heading,.generation-heading,.branch-heading{{
    display:flex;align-items:center;justify-content:space-between;gap:12px;
  }}
  .section-heading h2,.family-heading h2{{margin:0;color:#06213D;}}
  .grand-total{{font-size:22px;color:#174A7C;}}
  .family-heading{{padding-bottom:14px;border-bottom:1px solid #E5EAF0;margin-bottom:16px;}}
  .family-heading span,.generation-heading strong,.branch-heading span{{color:#6B7280;}}
  .generation-list{{display:grid;grid-template-columns:1fr;gap:14px;}}
  .generation-card{{border:1px solid #E5EAF0;border-radius:10px;padding:16px 18px;}}
  .generation-heading{{margin-bottom:12px;}}
  .generation-heading h3{{font-size:17px;color:#174A7C;margin:0;}}
  .branch-grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:14px;}}
  .power-branch{{background:#FAFBFC;border-radius:8px;padding:12px;min-width:0;}}
  .branch-heading{{margin-bottom:8px;font-size:14px;}}
  .data-table{{width:100%;}}
  .data-table th,.data-table td{{padding:9px 10px;}}
  .data-table .num{{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap;}}
  .generation-summary td{{color:#6B7280;}}
  .bar-cell{{width:25%;}}
  .bar-track{{height:14px;background:#F3F6F8;border-radius:4px;overflow:hidden;}}
  .bar{{height:100%;min-width:2px;border-radius:4px;}}
  .empty-note{{padding:10px 0;color:#6B7280;font-size:14px;}}
  .scope-card{{font-size:13px;color:#6B7280;line-height:1.9;}}
  .scope-card strong{{color:#1F2D3D;}}
  footer{{text-align:center;padding:24px 0 36px;color:#6B7280;font-size:13px;}}
  @media(max-width:600px){{
    .container{{padding:0 14px;}}
    .summary-card,.family-section{{padding:16px;}}
    .branch-grid{{grid-template-columns:1fr;}}
    .family-heading{{align-items:flex-start;flex-direction:column;}}
    .data-table th,.data-table td{{padding:8px 6px;font-size:12px;}}
    .bar-cell{{width:20%;}}
  }}
</style>
</head>
<body>
<header><div class="container">
  <div class="brand"><span class="brand-name">Raccoon Research</span></div>
  <span class="header-meta">mashang | {now[:10]}</span>
</div></header>
<main class="container">
  <section class="hero">
    <h1>{safe_title} 车型锁单分布</h1>
    <p>{html.escape(month_cn)} · 按车系族分区，代际由新到旧</p>
  </section>
  {render_family_summary(family_groups, df, monthly_total)}
  {''.join(family_sections)}
  <section class="scope-card">
    <strong>数据来源</strong>：{html.escape(source)}<br>
    <strong>时间窗口</strong>：{start.date()} 至 {(end - pd.Timedelta(days=1)).date()}（含首尾日期）<br>
    <strong>锁单口径</strong>：COUNTD(order_number)，筛选 lock_time 非空且落在统计窗口；未限定 order_type（非“用户车”订单亦纳入）<br>
    <strong>测试单</strong>：按共享 flag_test_orders 规则剔除 {excluded_test_count:,} 单<br>
    <strong>代际范围</strong>：{html.escape(scope_desc)} · {html.escape(title_short)}<br>
    <strong>代际分类</strong>：共享业务定义 series_group_logic；车系族映射自动解析，族内按新到旧排序<br>
    <strong>动力分类</strong>：共享产品属性解析器；拆分代际按纯电/增程展示，动力未识别订单单列；合并代际不拆动力<br>
    <strong>订单唯一性</strong>：先按 order_number 去重；同一订单跨代际、车型或动力属性冲突时阻断生成<br>
    <strong>当月全部车型锁单</strong>：{monthly_total:,} 单；<strong>本报告纳入范围</strong>：{grand_total:,} 单<br>
    <strong>生成时间</strong>：{now}
  </section>
</main>
<footer>用数据、AI 和一点点常识，研究复杂世界。</footer>
</body>
</html>"""

    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(html_report, encoding="utf-8")
    print(f"  HTML: {output.resolve()}")
    print(f"  时间窗口: {start.date()} 至 {(end - pd.Timedelta(days=1)).date()}")
    print(f"  剔除测试单: {excluded_test_count:,} 单")
    print(f"  全部车型锁单: COUNTD(order_number) = {monthly_total:,}")
    print(f"  本报告纳入范围: {grand_total:,} 单")
    for family, members in family_groups:
        family_total = int(
            df.loc[df["series_group_logic"].isin(members), "order_number"].nunique()
        )
        print(f"  {family}: {family_total:,} 单")
        for series in members:
            series_df = df[df["series_group_logic"].eq(series)]
            series_total = int(series_df["order_number"].nunique())
            print(f"    {series}: {series_total:,} 单")
            if SERIES_DISPLAY.get(series, {}).get("split"):
                for power_type in ("纯电", "增程", UNKNOWN):
                    count = int(
                        series_df.loc[
                            series_df["power_type"].eq(power_type), "order_number"
                        ].nunique()
                    )
                    if count or args.keep_empty:
                        print(f"      {power_type}: {count:,} 单")
    print(f"  {'合计':<18}: {grand_total:,} 单")


if __name__ == "__main__":
    main()
