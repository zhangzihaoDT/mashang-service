"""Read-only views over Service definitions. Never open a dataset or execute a report."""
import json
import shlex
import sys
from collections import Counter

from workspace.utils.paths import PROJECT_ROOT, ensure_shared_on_path
from workspace.utils.result_contract import build_error_contract, build_success_contract

BUSINESS = "shared/schema/business_definition.json"
METRICS = "shared/schema/metrics.json"
LAUNCH = "workspace/registry/vehicle_launch_capabilities.json"
PLAYBOOK = "docs/业务能力/通用业务分析/analysis_playbook.md"
SCRIPT = "workspace/utility_scripts/data_dictionary.py"


def normalize(text):
    return "".join(text.split()).casefold()


def item(kind, name, source, detail, aliases=(), boundary=""):
    return dict(kind=kind, name=name, aliases=list(aliases), source=source,
                detail=detail, boundary=boundary)


def entities(b):
    ensure_shared_on_path()
    from operators.product_attributes import resolve_product_route_terminology

    families = b["model_series_mapping"]
    windows = b["time_periods"]
    routes = b["product_route_terminology_mapping"]
    selectors = {normalize(k): resolve_product_route_terminology(b, k) for k in routes}
    for series, generations in families.items():
        yield item("entity", series + " 车系", f"{BUSINESS}#model_series_mapping.{series}",
                   {"series": series, "generations": generations}, [series],
                   "全车系范围，不能直接用同名代际替代。")
    aliases = {}
    for generation, terms in b["generation_terminology_mapping"].items():
        if generation not in b["series_group_logic"]:
            raise ValueError(f"代际别名指向未知分组 {generation}")
        for term in terms:
            key = normalize(term)
            if aliases.setdefault(key, generation) != generation:
                raise ValueError(f"代际别名冲突 {term}")
            if key in selectors and selectors[key]["generation"] != generation:
                raise ValueError(f"产品路线与代际别名冲突 {term}")
    for gen in b["series_group_logic"]:
        if gen == "其他":
            continue
        terms = b["generation_terminology_mapping"].get(gen, [])
        # An exact product route carries a stricter power filter than the generation.
        names = [gen] + [t for t in terms if normalize(t) not in selectors]
        yield item("entity", gen + " 代际", f"{BUSINESS}#series_group_logic.{gen}",
                   {"generation": gen, "family": [k for k, v in families.items() if gen in v],
                    "period": windows.get(gen), "period_source": f"{BUSINESS}#time_periods.{gen}"
                    if gen in windows else None}, names, "上市日取 period.end，缺失时不得自行推断。")
    for term in routes:
        yield item("entity", term, f"{BUSINESS}#product_route_terminology_mapping.{term}",
                   selectors[normalize(term)], boundary="产品路线须同时保留代际与动力条件。")


def rules(b):
    labels = {
        "time_periods": "上市日期与预售起点", "presale_periods": "集团预售窗口",
        "product_type_logic": "动力类型",
        "series_group_logic": "代际归类", "seat_count_logic": "座位数",
        "product_version_logic": "产品版本", "product_version_series": "版本动力",
        "drive_type_logic": "驱动形式", "battery_capacity_logic": "电池容量",
        "age_limit": "年龄范围", "corporate_order_detection": "对公识别",
        "monitor": "销售监控", "ls9_variant_logic": "LS9 版本",
    }
    for key, label in labels.items():
        note = b.get(key + "_semantics", "")
        if key == "series_group_logic":
            note = b["series_group_logic_priority_semantics"]
        if key == "time_periods":
            note = "上市日期取代际的 end。代际窗口不等于监控开放时刻。"
        value = b[key]
        if key == "monitor":
            value = {"description": value["description"]}
            note = "此处只展示监控说明。具体时刻和测试单判定请核对原始定义。"
        yield item("rule", label, f"{BUSINESS}#{key}", value, [key], note)


def insights(b):
    knowledge = b["business_knowledge"]
    key = "main_selling_models_seats_6"
    record = knowledge[key]
    yield item("insight", "六座主销车型", f"{BUSINESS}#business_knowledge.{key}",
               record, [key, "6座"], f"仅代表 {record['updated_at']} 资料中的名单，不能当作当前排名。")
    for gen, event in knowledge["launch_events"]["events"].items():
        if event["launch_date"] != b["time_periods"][gen]["end"]:
            raise ValueError(f"{gen} 事件与正式上市日期不一致")
        yield item("insight", f"{gen} 上市事件 · {event['event']}",
                   f"{BUSINESS}#business_knowledge.launch_events.events.{gen}",
                   event, [gen, event["event"]], "历史业务备注，限该次事件。不能改写正式上市日或据此推断其他代际因果。")


def records(kind):
    if kind in ("all", "entity", "rule", "insight"):
        b = json.loads((PROJECT_ROOT / BUSINESS).read_text(encoding="utf-8"))
        for category, reader in (("entity", entities), ("rule", rules), ("insight", insights)):
            if kind in ("all", category):
                yield from reader(b)
    if kind in ("all", "metric"):
        metrics = json.loads((PROJECT_ROOT / METRICS).read_text(encoding="utf-8"))
        for group in ("metrics", "derived_metrics"):
            for name, cfg in metrics[group].items():
                yield item("metric", name, f"{METRICS}#{group}.{name}", cfg, cfg.get("aliases", []),
                           "去重、过滤和算子条件优先于单独的 agg。按 dataset 回查粒度。")
    if kind in ("all", "methodology"):
        playbook = (PROJECT_ROOT / PLAYBOOK).read_text(encoding="utf-8")
        for section in playbook.split("\n## ")[1:]:
            title, _, body = section.partition("\n")
            if title not in {"锁单分析", "异常分析", "释放曲线分析 (Cohort Release Curve)"}:
                continue
            # The first code block contains the analysis outline, not historical CLI examples.
            outline = body.split("```")
            if len(outline) < 3 or outline[1].lstrip().startswith(("bash", "python")):
                raise ValueError(f"分析方法摘要格式已变化 {title}")
            yield item("methodology", title, f"{PLAYBOOK}#{title}",
                       {"outline": outline[1].strip()},
                       boundary="用于选择分析视角。文档中的历史工具名不代表当前可调用入口。")
        launch = json.loads((PROJECT_ROOT / LAUNCH).read_text(encoding="utf-8"))
        for entry in launch["report_entries"]:
            detail = {k: entry[k] for k in ("business_question", "stage", "anchor", "data_sources", "script")}
            yield item("methodology", entry["name"], f"{LAUNCH}#report_entries[id={entry['id']}]",
                       detail, [entry["id"]], entry["metric_boundary"])


def lookup(kind, query=None):
    rows = list(records(kind))
    if query is None:
        return rows
    token = normalize(query)
    if not token:
        raise ValueError("查询词不能为空")
    matches = []
    for row in rows:
        names = [normalize(v) for v in [row["name"], *row["aliases"]]]
        if token in names:
            matches.append(row)
        elif row["kind"] != "entity" and any(token in n for n in names):
            matches.append(row)
    if not matches:
        raise ValueError(f"未找到 {kind} 知识 {query!r}。实体须使用完整名称或已登记别名。")
    return matches


def run(args):
    scope = {"filters": {"knowledge": args.knowledge, "query": args.query},
             "metric_definition": "查询定义和来源，不计算业务数值。"}
    command = shlex.join(sys.argv)
    try:
        rows = lookup(args.knowledge, args.query)
        scope["data_source"] = sorted({r["source"].split("#")[0] for r in rows})
        counts = dict(Counter(r["kind"] for r in rows))
        result = {"summary": f"找到 {len(rows)} 条业务知识", "metrics": counts, "dimensions": [],
                  "tables": [{"name": "knowledge", "columns": list(rows[0]), "rows": rows}]}
        warnings = []
        if args.query and counts.get("entity", 0) > 1:
            warnings.append("同名实体存在多种范围，需按上下文区分车系和代际。")
        payload = build_success_contract(SCRIPT, command, scope, result, warnings=warnings,
                                         followup_context=scope["filters"])
    except (KeyError, ValueError, OSError) as exc:
        payload = build_error_contract(SCRIPT, command, str(exc), scope)
    if args.format == "json":
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    elif payload["status"] == "error":
        print(payload["errors"], file=sys.stderr)
    else:
        print(result["summary"])
        for warning in warnings:
            print(warning)
        for row in rows:
            print(f"[{row['kind']}] {row['name']}  {row['source']}")
            if args.query:
                print(json.dumps(row["detail"], ensure_ascii=False))
                if row["boundary"]:
                    print(row["boundary"])
    return int(payload["status"] != "success")
