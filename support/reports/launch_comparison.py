"""Compare two equal-age launch_review result contracts, without source-table access."""

import argparse
from datetime import date, timedelta
import json
from math import isclose
from pathlib import Path
import re
import sys

from jinja2 import Environment, FileSystemLoader, StrictUndefined, TemplateError

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from operators.launch_review import display_tier_rows
from support.diagram.registry import render_chart
from support.diagram.spec import Metric, number, require
from support.diagram.theme import STATUS, p2_css
from support.reports.render_html_report import TEMPLATE_DIR, report_assets

SKILL = TEMPLATE_DIR.parents[2] / "skills/launch-review/SKILL.md"
ROLES = ("baseline", "current")

# P2 is an opt-in chart-system skin. The report shell keeps the brand/heading
# blue from the shipped report style, as specified in the P2 visual foundation.
P2_REPORT_CSS = (
    "body{" + p2_css() + "}\n"
    """
.rr { color: var(--text-primary); }
.rr h2, .rr h3, .rr summary, .rr nav a { color: var(--brand-primary); }
.rr h2 { border-top-color: var(--brand-primary); }
.rr figcaption { color: var(--text-primary); font-size: 22px; }
.rr figcaption span { color: var(--text-secondary); font-size: 12px; font-weight: 400; }
.rr-note { color: var(--text-secondary); font-size: 12px; }
.rr-summary { color: var(--text-primary); }
.rr-summary strong { color: var(--brand-primary); }
@container (704px <= width < 1040px) {
  .rr .rr-responsive[width="1040"] { width: 704px; height: var(--medium-h); }
  .rr .rr-responsive .rr-small { display: none; }
  .rr .rr-responsive .rr-medium { display: inline; }
}
.rr .rr-matrix :is(th, td) { font-size: 14px; color: var(--text-primary); border-color: var(--grid-default); background: white; }
.rr .rr-matrix thead th { font-weight: 500; letter-spacing: 0; }
.rr .dual-rank { font-family: inherit; color: inherit; }
.rr .dual-rank h4 { font-size: 14px; border-color: var(--grid-default); }
.rr .dual-cell { background: none; box-shadow: none; isolation: isolate; position: relative; }
.rr .dual-cell::before { content: ""; position: absolute; inset: 0 auto 0 0; width: var(--share); z-index: -1;
  background: var(--series-baseline-bg); }
.rr .dual-cell:nth-child(2)::before { background: var(--series-current); opacity: .24; }
.rr .dual-head { border-bottom: 3px solid var(--series-baseline); }
.rr .dual-head:nth-child(2) { border-color: var(--series-current); }
.rr .dual-cell small { color: var(--text-primary); }
.rr :is(.dual-head span, .dual-note) { color: var(--text-secondary); }
"""
)


def metric_names():
    rows = re.findall(r"^\| (\d\d) \| `([\w.]+)` \| ([^|]+) \|$", SKILL.read_text(encoding="utf-8"), re.M)
    require([int(n) for n, _, _ in rows] == list(range(1, 22)), "invalid launch-review metric dictionary")
    return {key: name for _, key, name in rows}


def percent(x):
    return number(x * 100 if x is not None else None, "%")


def change(a, b):
    return number((b / a - 1) * 100 if a and b is not None else None, "%", change=True)


def points(a, b):
    return number((b - a) * 100 if None not in (a, b) else None, "pp", change=True)


def check_contract(raw):
    if "summary_json" in raw:
        require(raw["status"] == "ok" and raw["job_id"] == "launch_review", "launch_review job failed")
        raw = raw["summary_json"]
    require(
        raw["status"] in ("success", "partial_success") and raw["script"] == "jobs/launch_review.py",
        "invalid launch_review contract",
    )
    scope, result = raw["scope"], raw["result"]
    require(scope["time_window"] == result["window"], "window mismatch")
    window = result["window"]
    start = date.fromisoformat(window["listing"])
    end = date.fromisoformat(window["end_exclusive"])
    days = (end - start).days
    require(
        days >= 2
        and date.fromisoformat(scope["filters"]["as_of"]) == end - timedelta(days=1)
        and days == window["conversion_days"],
        "expected at least two complete launch days",
    )
    series = result["cumulative_locks"]
    require(
        len(series) == days and series == sorted(series) and series[-1] == result["retail_locks"],
        "invalid cumulative locks",
    )
    require(
        [r["offset"] for r in result["daily"]] == list(range(-8, days))
        and all(r["date"] == (start + timedelta(days=r["offset"])).isoformat() for r in result["daily"]),
        "daily window mismatch",
    )
    return raw


def load_period(contract, name, role, names):
    result = contract["result"]
    data, statuses, gaps = {}, {}, []
    for path, title in names.items():
        module, key = path.split(".")
        item = result["modules"][module][key]
        statuses[path] = item["status"]
        require(
            item["status"] in ("PASS", "PARTIAL") and item["data"] is not None,
            f"{name} {title} 不可用，无法生成完整对比",
        )
        if item["reason"]:
            gaps.append(f"{title} · {item['reason']}")
        data[key] = item["data"]
    n = result["retail_locks"]
    require(
        n > 0
        and n == data["locks"]["cumulative_user_car_lock_count"] == sum(data["versions"]["counts"].values()),
        "version or lock totals mismatch",
    )
    counts, shares = data["versions"]["counts"], data["versions"]["shares"]
    require(
        counts.keys() == shares.keys() and all(isclose(counts[k] / n, v) for k, v in shares.items()),
        "invalid version composition",
    )
    Metric("%", "composition", denominator="用户车锁单").check_values({}, [v * 100 for v in shares.values()])
    require(
        [r["name"] for r in data["competitor_tp"]["rows"]]
        == [r["name"] for r in data["competitor_mix"]["rows"]],
        "competitor alignment mismatch",
    )
    p = data["presale"]
    require(
        p["prelaunch_intentions"] + p["launch_day_intentions"]
        == p["cohort_total"]
        == sum(p[k] for k in ("all_type_locks", "deposit_not_locked", "refunded_not_progressed", "pending"))
        and p["prelaunch_intention_locks"] + p["launch_day_intention_locks"] == p["lock_total"]
        and isclose(p["lock_total"] / p["cohort_total"], data["presale_lock_rate"]),
        "presale mismatch",
    )
    for field in ("drives", "leads"):
        require(all(r[field] is not None for r in result["daily"]), f"日汇总缺失 {field}")
        require(
            sum(r[field] for r in result["daily"] if r["offset"] >= 0) == data[field], f"{field} total mismatch"
        )
    require(
        data["leads"] and isclose(data["drives"] / data["leads"], data["drive_rate"]), "drive rate mismatch"
    )
    require(all(r["leads"] for r in result["daily"]), "试驾率日分母为零，无法生成完整折线")
    h = data["lead_to_lock"]
    require(
        sum(h["histogram"]["counts"]) == h["valid"] > 0 and h["valid"] + h["missing"] + h["negative"] == n,
        "histogram mismatch",
    )
    stores = data["store_locks"]
    require(
        sum(r["stores"] for r in data["store_age"]) == data["active_store_count"]["active_store_count"]
        and sum(r["locks"] for r in data["store_age"]) + stores["unassigned_or_inactive_locks"] == n,
        "store age mismatch",
    )
    for profile in ("store_city", "city_tier"):
        require(sum(r["count"] for r in result["profiles"][profile]["rows"]) == n, "city total mismatch")
    require(
        all(
            result["summary"][state] == list(statuses.values()).count(state)
            for state in ("PASS", "PARTIAL", "FAIL")
        ),
        "status totals mismatch",
    )
    return dict(
        data,
        name=name,
        role=role,
        n=n,
        result=result,
        scope=contract["scope"],
        statuses=statuses,
        gaps=gaps,
        warnings=contract["warnings"],
        repeat=data["repurchase"]["summary"],
        age=result["profiles"]["age"],
    )


def specifications(pair, names):
    old, new = pair
    days = len(new["result"]["cumulative_locks"])
    title = {k.split(".")[1]: v for k, v in names.items()}
    charts = []

    def add(kind, heading, categories, values, metric, note, layout="standard", **extra):
        series = (
            [{"key": x["name"], "role": x["role"], "values": values(x)} for x in pair]
            if values
            else extra.pop("series")
        )
        charts.append(
            dict(
                chart_type=kind,
                title=heading,
                categories=categories,
                metric=metric,
                series=series,
                source_note=note,
                mode="embedded",
                layout=layout,
                **extra,
            )
        )

    def rate(denominator, kind="composition"):
        return dict(unit="%", metric_type=kind, denominator=denominator)

    def diff(heading, groups, note, key="tier", field="share"):
        a, b = groups if key != "tier" else display_tier_rows(*groups)
        require([r[key] for r in a] == [r[key] for r in b], "unequal categories")
        shares = field == "share"
        metric = dict(unit="pp", metric_type="percentage_point") if shares else dict(unit="家", precision=0)
        vals = [
            (y[field] - x[field]) * (100 if shares else 1) if None not in (x[field], y[field]) else None
            for x, y in zip(a, b)
        ]
        add(
            "diverging_bar",
            heading,
            [r[key] for r in a],
            None,
            metric,
            f"{new['name']} − {old['name']}。" + note,
            "compact",
            series=[dict(key="差值", role="current", values=vals)],
        )

    def detail(fn):
        return "，".join(x["name"] + " " + fn(x) for x in pair) + "。"

    add(
        "indexed_comparison_funnel",
        "各环节相对规模",
        [title[k] for k in ("leads", "drives", "presale", "locks")],
        lambda x: [x["leads"], x["drives"], x["presale"]["cohort_total"], x["n"]],
        dict(unit="%", metric_type="index", base=100),
        f"每行以 {old['name']} 为 100%。线索和试驾为上市起 {days} 个自然日全网量，预售为预售开放至上市当日末的全部非测试小订，锁单为上市开放后的用户车。对象与窗口不同，不能推算逐客转化率。",
    )
    add(
        "compare_line",
        title["locks"],
        [f"D{i + 1}" for i in range(days)],
        lambda x: x["result"]["cumulative_locks"],
        dict(unit="单", precision=0),
        "按上市自然日对齐，D1 开放时刻不同。首日锁单为 "
        + detail(lambda x: number(x["result"]["cumulative_locks"][0], "单", 0)),
    )
    diff(
        "购车人年龄结构",
        [x["age"]["rows"] for x in pair],
        "以已知年龄为分母。" + detail(lambda x: f"{x['age']['known']:,} 单"),
        "cohort",
    )
    add(
        "dumbbell",
        title["gender"],
        ["男", "女"],
        lambda x: [x["gender"]["shares"][k] * 100 for k in ("男", "女")],
        rate("已知车主性别"),
        "按已知性别计算。未知占全部锁单的比例为 " + detail(lambda x: percent(x["gender"]["unknown_rate"])),
        "compact",
    )
    diff(
        "上牌城市等级占比",
        [x["result"]["profiles"]["city_tier"]["rows"] for x in pair],
        "按上牌城市统计，未知计入全部用户车锁单。",
    )
    add(
        "kpi_comparison",
        title["repurchase"],
        [title["repurchase"]],
        lambda x: [x["repeat"]["repeat_rate"] * 100],
        rate("复购 v3 有效样本", "independent_rate"),
        "老用户对锁单的贡献。有效样本、剔除共享手机号及未知身份分别为 "
        + detail(
            lambda x: f"{x['repeat']['valid_base']:,} / {x['repeat']['excluded_shared']} / {x['repeat']['unknown']}"
        ),
        "compact",
    )
    versions = list(dict.fromkeys(k for x in pair for k in x["versions"]["shares"]))
    add(
        "grouped_bar",
        title["versions"],
        versions,
        lambda x: [
            x["versions"]["shares"].get(k) * 100 if k in x["versions"]["shares"] else None for k in versions
        ],
        rate("各期全部用户车锁单", "independent_rate"),
        "按各期全部用户车锁单计算。两期共享零轴和刻度，未返回的版本记为 —。",
    )
    configs = []
    for x in pair:
        for group, rates in zip(x["config_preference_ranking"], x["config_selection_rate"], strict=True):
            require(
                group["attribute_code"] == rates["attribute_code"]
                and group["dimension"] == rates["dimension"]
                and sum(r["count"] for r in group["rows"]) == rates["known_orders"],
                "configuration mismatch",
            )
            for r in group["rows"]:
                require(
                    rates["known_orders"] and isclose(r["count"] / rates["known_orders"], r["share_of_known"]),
                    "inconsistent configuration share",
                )
                configs.append(
                    dict(
                        generation=x["name"],
                        config_type=group["dimension"],
                        config_name=r["value"],
                        order_count=r["count"],
                    )
                )
    charts.append(
        dict(
            chart_type="dual_ranked_bar",
            title=title["config_preference_ranking"],
            data=configs,
            group="generation",
            facet="config_type",
            category="config_name",
            value="order_count",
            groups=[x["name"] for x in pair],
            rank_mode="independent",
            output="html",
            mode="embedded",
            precision=1,
            colors=["#EDEAE4", "#F4D9CC"],
            source_note="每个配置维度以已知订单为分母，剔除缺失与冲突。配置记录无法证明用户主动付费选装。",
        )
    )
    for key, unit in (("leads", "条"), ("drives", "次"), ("drive_rate", "%")):

        def daily(x):
            return [
                r[key] if key != "drive_rate" else r["drives"] / r["leads"] * 100 for r in x["result"]["daily"]
            ]

        add(
            "compare_line",
            title[key],
            [f"{i:+d}" if i else "上市日" for i in range(-8, days)],
            daily,
            rate("当日全网下发线索量", "independent_rate") if unit == "%" else dict(unit=unit, precision=0),
            "全网自然日，横轴为相对上市日的天数。上市前 8 天仅用于观察走势，未计入上市期合计。",
        )
    edges = old["lead_to_lock"]["histogram"]["lower_days"]
    require(edges == new["lead_to_lock"]["histogram"]["lower_days"], "unequal histogram bins")
    bins = [f"{a}–{b} 天" for a, b in zip(edges, edges[1:])] + [f"≥{edges[-1]} 天"]
    add(
        "faceted_frequency_distribution",
        title["lead_to_lock"],
        bins,
        lambda x: [v / x["lead_to_lock"]["valid"] * 100 for v in x["lead_to_lock"]["histogram"]["counts"]],
        rate("有效周期样本"),
        "首次下发到锁单按 24 小时折天，分箱左闭右开，柱高表示各箱占比，虚线为中位数。有效 / 缺失 / 逆序分别为 "
        + detail(lambda x: " / ".join(f"{x['lead_to_lock'][k]:,}" for k in ("valid", "missing", "negative"))),
        bins=edges,
        medians=[x["lead_to_lock"]["median_days"] for x in pair],
        median_unit="天",
        sample_sizes=[x["lead_to_lock"]["valid"] for x in pair],
        x_label="按 24 小时折算的等待天数（分箱）",
    )
    diff(
        title["active_store_count"],
        [x["active_store_count"]["tier_rows"] for x in pair],
        "门店城市分级。观察日已开业且近 30 天有全网零售订单。",
        field="count",
    )
    diff(
        "门店城市等级锁单占比",
        [x["result"]["profiles"]["store_city"]["rows"] for x in pair],
        "按门店城市统计，分母为全部用户车锁单。",
    )
    ages = [r["age_days"] for r in old["store_age"]]
    require(ages == [r["age_days"] for r in new["store_age"]], "unequal store age groups")
    cols = []
    for field, label, metric in (
        ("stores", "门店", dict(unit="家", precision=0)),
        ("locks", "锁单", dict(unit="单", precision=0)),
        ("lock_share", "占比", rate("有效门店内锁单")),
        ("locks_per_store", "店均", dict(unit="单")),
    ):
        for x in pair:
            cols.append(
                dict(
                    key=f"{x['name']} {label}",
                    role=x["role"],
                    metric=metric,
                    values=[
                        r[field] * 100 if field == "lock_share" and r[field] is not None else r[field]
                        for r in x["store_age"]
                    ],
                )
            )
    add(
        "matrix_table",
        title["store_age"],
        ages,
        None,
        dict(unit="天", name="店龄（天）"),
        "按观察日店龄分组，含零锁单门店。占比仅使用有效门店内锁单，未归属或非有效门店另计 "
        + detail(lambda x: number(x["store_locks"]["unassigned_or_inactive_locks"], "单", 0)),
        series=cols,
        output="html",
    )
    return charts


def overview(x):
    p = x["presale"]
    top = max(x["versions"]["shares"], key=x["versions"]["shares"].get)
    d, h = x["lock_to_delivery"], x["lead_to_lock"]
    cities = x["city_coverage"]
    return {
        "presale": f"{p['cohort_total']:,}",
        "locks": f"{x['n']:,}",
        "presale_lock_rate": percent(x["presale_lock_rate"]),
        "launch_day_intention_share": percent(x["launch_day_intention_share"]),
        "launch_day_intention_locks": f"{x['launch_day_intention_locks']:,}",
        "gender": f"女性 {percent(x['gender']['shares']['女'])} · 已知 {x['gender']['known']:,}",
        "repurchase": percent(x["repeat"]["repeat_rate"]),
        "versions": top + " · " + percent(x["versions"]["shares"][top]),
        "config_selection_rate": f"{len(x['config_selection_rate'])} 个维度",
        "config_preference_ranking": "见图 07",
        "competitor_tp": x["competitor_tp"]["month"] + " · 见竞品表",
        "competitor_mix": x["competitor_mix"]["month"] + " · 见竞品表",
        "leads": f"{x['leads']:,}",
        "drives": f"{x['drives']:,}",
        "drive_rate": percent(x["drive_rate"]),
        "lead_to_lock": f"均值 {number(h['mean_days'], '天')} · 中位 {number(h['median_days'], '天')}",
        "active_store_count": f"{x['active_store_count']['active_store_count']:,}",
        "city_coverage": f"{percent(cities['coverage'])} · {cities['covered']}/{cities['total']}",
        "store_locks": number(x["store_locks"]["locks_per_store"]),
        "store_age": "366+ 天占 " + percent(x["store_age"][-1]["lock_share"]),
        "lock_to_delivery": f"有效 {d['valid']:,} · 均值 {number(d['mean_days'], '天')} · 中位 {number(d['median_days'], '天')}",
    }


def build_report(
    baseline, current, output, *, build="distribution", baseline_name=None, current_name=None, p2=False
):
    contracts = [check_contract(x) for x in (baseline, current)]
    scopes = [x["scope"] for x in contracts]
    for key in (
        "definition_sha256",
        "config_semantics_sha256",
        "registry_generated_at",
        "data_source",
        "order_scope",
    ):
        require(scopes[0][key] and scopes[0][key] == scopes[1][key], f"snapshot mismatch: {key}")
    names = metric_names()
    pair = [
        load_period(c, label or c["scope"]["filters"]["generation"], role, names)
        for c, label, role in zip(contracts, (baseline_name, current_name), ROLES)
    ]
    a, b = pair
    require(
        a["name"] != b["name"] and a["scope"]["filters"]["generation"] != b["scope"]["filters"]["generation"],
        "expected two different generations",
    )
    days = len(b["result"]["cumulative_locks"])
    require(days == len(a["result"]["cumulative_locks"]), "different observation windows")
    charts = specifications(pair, names)
    graphics = [render_chart(responsive=True, p2=p2, **s) for s in charts]
    env = Environment(loader=FileSystemLoader(TEMPLATE_DIR), undefined=StrictUndefined, autoescape=True)
    env.globals.update(num=number, pct=percent, change=change, pp=points)
    heading = f"{b['name']} 上市 {days} 日复盘"
    assets = report_assets(output, build)
    if p2:
        assets["report_css"] = assets.get(
            "report_css", (TEMPLATE_DIR / "report_style.css").read_text(encoding="utf-8")
        ) + "\n" + P2_REPORT_CSS
    html = env.get_template("launch_comparison.html").render(
        **assets,
        title=heading,
        hero_title=heading,
        hero_subtitle=f"对比 {a['name']}   /   上市自然日 D1–D{days}   /   用户车锁单",
        meta=f"上市研究   /   {b['scope']['filters']['as_of']}",
        pair=pair,
        a=a,
        b=b,
        names=names,
        status_colors=STATUS,
        charts=charts,
        graphics=graphics,
        rows=[overview(x) for x in pair],
        days=days,
    )
    output = Path(output)
    require(output.suffix == ".html", "expected HTML output")
    output.parent.mkdir(parents=True, exist_ok=True)
    manifest = {"scopes": scopes, "charts": charts}
    receipt = {
        "status": "success",
        "business_status": [c["status"] for c in contracts],
        "warnings": [c["warnings"] for c in contracts],
        "build": build,
        "theme": "p2" if p2 else "default",
        "snapshot": scopes[0]["registry_generated_at"],
        "periods": [
            {
                "generation": x["scope"]["filters"]["generation"],
                "label": x["name"],
                "window": x["result"]["window"],
                "metrics": x["result"]["summary"],
            }
            for x in pair
        ],
        "output": str(output),
        "figures": len(charts),
        "metrics": len(names),
        "checks": [
            "snapshot",
            "window",
            "locks",
            "presale",
            "daily",
            "histogram",
            "city",
            "stores",
            "configuration",
            "chart_spec",
            "svg_xml",
        ],
    }
    output.with_suffix(".charts.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8"
    )
    output.write_text(html, encoding="utf-8")
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for role in ROLES:
        parser.add_argument("--" + role, required=True, type=Path)
        parser.add_argument("--" + role + "-name")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--build", choices=("distribution", "development"), default="distribution")
    parser.add_argument(
        "--p2",
        action="store_true",
        help="apply the Diagram V2.0-P2 orange/grey chart theme to the report",
    )
    parser.add_argument(
        "--check",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="offline Chromium layout and asset checks (default on)",
    )
    args = vars(parser.parse_args())
    check = args.pop("check")
    try:
        for role in ROLES:
            args[role] = json.loads(args[role].read_text(encoding="utf-8"))
        receipt = build_report(**args)
        if check:
            from support.diagram.quality import check_report

            receipt["layout"] = check_report(args["output"], receipt["figures"], args["build"])
        else:
            receipt["layout"] = {"status": "unchecked"}
        print(json.dumps(receipt, ensure_ascii=False))
        return 0
    except (ValueError, TypeError, KeyError, OSError, ArithmeticError, RuntimeError, TemplateError) as exc:
        print(
            json.dumps(
                {
                    "status": "error",
                    "errors": [{"code": getattr(exc, "code", "REPORT_INVALID"), "message": str(exc)}],
                },
                ensure_ascii=False,
            )
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
