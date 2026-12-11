"""Fixed, local Business Job entry for the automotive-sales-query catalog."""

import argparse
import json
import runpy
from pathlib import Path

ENGINE = (Path(__file__).resolve().parents[1] / ".opencode" / "skills" /
          "automotive-sales-query" / "scripts" / "automotive_query.py")


def main():
    engine = runpy.run_path(str(ENGINE))
    jobs = {"auto-" + key.replace("_", "-"): key for key in engine["QUERIES"]}
    parser = argparse.ArgumentParser()
    parser.add_argument("--job", choices=jobs, required=True)
    parser.add_argument("--request", required=True)
    options = parser.parse_args()
    query = jobs[options.job]
    definition = engine["QUERIES"][query]
    params = None
    try:
        params = json.loads(options.request)
        if not isinstance(params, dict):
            raise ValueError("参数须为 JSON 对象")
        fields = set(definition.get("required", []))
        table = definition.get("table")
        if query == "sales_trend":
            fields.update(("topic", "month", "start_month", "end_month"))
            table = definition["topics"].get(params.get("topic"))
            if table is None:
                raise ValueError("趋势查询需要有效的 topic")
        if table:
            dimensions = engine["TABLES"][table]["dimensions"]
            filters = {"brand": "brand", "model": "model", "region": "region_group",
                       "province": "province", "city": "city", "price_band": "tp_bucket_5w",
                       "price_grain": "tp_bucket_5w", "segment": "saic_segment", "energy": "fuel_type_group"}
            if query != "market_overview":
                fields.add("dimension")
                fields.update(key for key, column in filters.items() if column in dimensions)
        if query.endswith("_ranking"):
            fields.add("limit")
        if set(params) - fields:
            raise ValueError("参数超出此查询的允许范围")
        args = ["--query", query]
        for key, value in params.items():
            if key == "limit":
                if type(value) is not int or value < 1:
                    raise ValueError("limit 须为正整数")
            elif not isinstance(value, str) or not value.strip():
                raise ValueError("查询参数须为非空字符串")
            args.append("--" + key.replace("_", "-") + "=" + str(value))
        cli = engine["build_parser"]()
        parsed = cli.parse_args(args)
        engine["_validate_args"](cli, parsed)
        result = engine["run_query"](parsed)
    except (ValueError, TypeError, SystemExit):
        result = engine["_build_error"](query, engine["QueryFailure"]("INVALID_PARAMS", "查询参数无效"))
    except engine["QueryFailure"] as failure:
        result = engine["_build_error"](query, failure)
    print(json.dumps({"job_id": options.job, "params": params,
                      **result}, ensure_ascii=False))
    return 0 if result["status"] == "success" else 1


if __name__ == "__main__":
    raise SystemExit(main())
