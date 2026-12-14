"""Join existing dataset, metric and TP definitions on demand, without sampling rows."""
import json
import shlex
import sys
from pathlib import Path

from dataset.updater.dataset_registry import DATASETS_BY_KEY, _columns
from shared.schema import MetricRegistry
from shared.schema.tp_and_mix_ways_schema import get_table_def
from workspace.utils.result_contract import (
    build_error_contract, build_partial_contract, build_success_contract,
)

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = "workspace/utility_scripts/data_dictionary.py"


def physical_fields(metric):
    fields = set(metric.get("source_fields") or [metric["field"]])
    fields.update(metric.get("distinct_by", []))
    fields.update(f["field"] for f in metric.get("extra_filters", []))
    if metric.get("time_field"):
        fields.add(metric["time_field"])
    return fields


def describe(spec, definitions, check_schema):
    tp = get_table_def(spec.path.stem) if spec.step_id == "tp_mix" else None
    grain = " × ".join(tp.grain) if tp else spec.grain
    purpose = tp.purpose if tp else spec.purpose
    if not grain or not purpose:
        raise ValueError(f"{spec.key} 缺少业务粒度或用途")
    fields = set(spec.key_fields + spec.date_columns)
    if tp:
        fields.update(tp.grain + tp.dimensions + tp.metrics)
    for metric in definitions.values():
        fields.update(physical_fields(metric))
    row = {
        "dataset": spec.key, "label": spec.label,
        "path": spec.display_path if spec.path.is_relative_to(ROOT) else "external",
        "grain": grain, "purpose": purpose, "note": spec.note,
        "update_step": spec.step_id, "required": spec.required,
        "key_fields": spec.key_fields, "date_candidates": spec.date_columns,
        "metrics": definitions, "measures": tp.metrics if tp else [],
        "declared_fields": sorted(fields), "schema_status": "unchecked",
    }
    if check_schema:
        columns = _columns(spec.path)
        row["columns"] = columns
        row["missing_fields"] = sorted(fields - set(columns)) if columns else []
        row["schema_status"] = ("unavailable" if not columns else
                                "missing_fields" if row["missing_fields"] else "ok")
    return row


def lookup(dataset=None, metric=None, check_schema=False):
    registry = MetricRegistry()
    definitions = registry.definitions()
    if metric is not None:
        name = registry.resolve(metric)
        if name is None:
            raise ValueError(f"未知指标或别名 {metric!r}")
        definitions = {name: definitions[name]}
        owner = definitions[name]["dataset"]
        if dataset is not None and dataset != owner:
            raise ValueError(f"{name} 属于 {owner}，与指定数据集不符")
        dataset = owner
    if dataset is not None and dataset not in DATASETS_BY_KEY:
        raise ValueError(f"未登记数据集 {dataset!r}")
    unknown = {m["dataset"] for m in definitions.values()} - DATASETS_BY_KEY.keys()
    if unknown:
        raise ValueError(f"指标指向未登记数据集 {sorted(unknown)}")
    return [
        describe(spec, {k: v for k, v in definitions.items() if v["dataset"] == key}, check_schema)
        for key, spec in DATASETS_BY_KEY.items() if dataset is None or dataset == key
    ]


def run(args):
    scope = {
        "data_source": ["dataset/updater/dataset_registry.py", "shared/schema/metrics.json",
                        "shared/schema/tp_and_mix_ways_schema.py"],
        "filters": {"dataset": args.dataset, "metric": args.metric, "check_schema": args.check_schema},
        "references": ["shared/schema/schema.md", "shared/schema/reference/metric_definitions.md",
                       "shared/schema/business_definition.json", "shared/operators/registry.json"],
        "metric_definition": "元数据查询。字段存在不代表数据完整或最新。算子指标应按 operator 解释。",
    }
    command = shlex.join(sys.argv)
    try:
        rows = lookup(args.dataset, args.metric, args.check_schema)
        warnings = [f"{r['dataset']} {r['schema_status']} {', '.join(r['missing_fields'])}".strip()
                    for r in rows if r["schema_status"] not in ("unchecked", "ok")]
        count = sum(len(r["metrics"]) for r in rows)
        check = f"{len(warnings)} 项表头异常" if args.check_schema else "未读取数据表头"
        result = {
            "summary": f"{len(rows)} 个数据集，{count} 项指标定义，{check}",
            "metrics": {"datasets": len(rows), "definitions": count},
            "dimensions": [], "tables": [{"name": "datasets", "columns": list(rows[0]), "rows": rows}],
        }
        build = build_partial_contract if warnings else build_success_contract
        payload = build(SCRIPT, command, scope, result, warnings=warnings,
                        followup_context={"datasets": [r["dataset"] for r in rows]})
    except (KeyError, OSError, ValueError) as exc:
        payload = build_error_contract(SCRIPT, command, str(exc), scope)
    if args.format == "json":
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    elif payload["status"] == "error":
        print(payload["errors"], file=sys.stderr)
    else:
        print(result["summary"])
        for row in rows:
            print(f"\n{row['dataset']} · {row['label']} · {row['grain']} [{row['schema_status']}]")
            print(" ".join(filter(None, [row["purpose"], row["note"]])))
            if row["measures"]:
                print("度量", ", ".join(row["measures"]))
            for name, cfg in row["metrics"].items():
                rule = cfg.get("operator") or cfg.get("description") or cfg["agg"]
                if cfg.get("distinct_by"):
                    rule = "按 " + ", ".join(cfg["distinct_by"]) + " 去重"
                print(f"  {name}  {cfg['field']}  {cfg.get('time_field', '')}  {rule}")
        for warning in warnings:
            print(warning, file=sys.stderr)
    return 0 if payload["status"] == "success" else 1
