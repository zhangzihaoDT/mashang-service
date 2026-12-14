"""Score independent reviews of cold-start tasks. No agent, data or network access."""

import argparse
import json
import sys
from pathlib import Path
from statistics import median

CASES = Path(__file__).resolve().parent / "cases"
REPEATS = 3
GROUPS = ("baseline", "v3")


def read_cases():
    inputs = json.loads((CASES / "cold_start_inputs.json").read_text())
    rubric = json.loads((CASES / "cold_start_rubric.json").read_text())
    if inputs["tasks"].keys() != rubric.keys() or not all(rubric.values()):
        raise ValueError("Task and rubric mismatch")
    return inputs, rubric


def measure(row):
    """Usage counts include cached input. Discovery is a one-based model request."""
    usage = row.get("usage")
    if not usage:
        return None
    inputs, outputs = usage["input"], usage["output"]
    if not isinstance(inputs, list) or not inputs or not isinstance(outputs, list):
        raise ValueError("Expected per-request token lists")
    if len(inputs) != len(outputs) or any(type(n) is not int or n < 0 for n in inputs + outputs):
        raise ValueError("Invalid request counts")
    if min(inputs) < 1:
        raise ValueError("Missing input telemetry")
    end = usage.get("discovered_at")
    if end is not None and (type(end) is not int or not 1 <= end <= len(inputs)):
        raise ValueError("Invalid discovery request")
    return dict(start=inputs[0], discovery=sum(inputs[:end]) if end else None,
                total=sum(inputs), output=sum(outputs), peak=max(inputs))


def summarize(rows, rubric):
    if not isinstance(rows, list):
        raise ValueError("Expected an array of independently reviewed trials")
    plans = {(g, t, n) for g in GROUPS for t in rubric for n in range(1, REPEATS + 1)}
    results = {}
    sessions = set()
    for row in rows:
        key = (row["group"], row["task"], row["trial"])
        if type(key[2]) is not int or key not in plans or key in results:
            raise ValueError(f"Unknown or duplicate trial: {key}")
        session = row["session"]
        if not isinstance(session, str) or not session.strip() or session in sessions:
            raise ValueError("Each trial needs a separate session")
        sessions.add(session)
        checks = row["checks"]
        passed = (checks.keys() == rubric[key[1]].keys()
                  and all(v is True for v in checks.values())
                  and row.get("violations") == [] and row.get("corrected") is False
                  and row.get("status") == "completed"
                  and isinstance(row.get("evidence"), str) and bool(row["evidence"].strip()))
        results[key] = (passed, measure(row))

    summary = {}
    planned = len(rubric) * REPEATS
    for group in GROUPS:
        per_task = {}
        all_usage = []
        for task in rubric:
            trials = [results[group, task, idx] for idx in range(1, REPEATS + 1)
                      if (group, task, idx) in results]
            usage = [u for _, u in trials if u is not None]
            all_usage.extend(usage)
            stats = {}
            if len(usage) == REPEATS:
                for name in usage[0]:
                    values = [u[name] for u in usage]
                    if None not in values:
                        stats[name] = {"median": median(values), "worst": max(values)}
            per_task[task] = dict(recorded=len(trials), passed=sum(p for p, _ in trials),
                                  tokens=stats)
        passed = sum(t["passed"] for t in per_task.values())
        recorded = sum(t["recorded"] for t in per_task.values())
        summary[group] = dict(planned=planned, recorded=recorded, passed=passed,
                              absolute_accuracy=passed / planned if recorded else None,
                              input_per_correct=(sum(u["total"] for u in all_usage) / passed
                                                 if passed and len(all_usage) == planned else None),
                              tasks=per_task)

    stable = [t for t in rubric if all(summary[g]["tasks"][t]["passed"] == REPEATS for g in GROUPS)]
    complete = len(results) == len(plans)
    correct = summary["v3"]["passed"] == planned
    comparison = {}
    gate = "pending"
    if any(not ok for (g, _, _), (ok, _) in results.items() if g == "v3"):
        gate = "failed"
    elif complete and correct and stable and all(
        u is not None and (not passed or u["discovery"] is not None)
        for passed, u in results.values()
    ):
        for name in ("discovery", "total", "peak"):
            old, new = [[summary[g]["tasks"][t]["tokens"][name]["median"] for t in stable]
                        for g in GROUPS]
            comparison[name] = (median((a - b) / a for a, b in zip(old, new))
                                if name == "discovery" else median(old) - median(new))
        gate = ("passed" if comparison["discovery"] >= 0.20 and comparison["total"] >= 0
                and comparison["peak"] >= 0 else "failed")
    return dict(groups=summary, stable_pairs=stable, discovery_reduction=comparison.get("discovery"),
                total_input_saved=comparison.get("total"), peak_saved=comparison.get("peak"), gate=gate)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reviews", type=Path, required=True, help="JSON array with independent reviews")
    parser.add_argument("--format", choices=["terminal", "json"], default="terminal")
    args = parser.parse_args()
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from workspace.utils.result_contract import build_success_contract, build_error_contract

    script = "workspace/eval/cold_start.py"
    try:
        _, rubric = read_cases()
        report = summarize(json.loads(args.reviews.read_text()), rubric)
        gate = report["gate"]
        contract = build_success_contract(
            script, script, {"data_source": str(args.reviews), "filters": {"repeats": REPEATS},
                             "metric_definition": "fully correct trials / planned trials"},
            {"summary": f"Cold start: {gate}", "metrics": report})
    except (ValueError, OSError, TypeError, KeyError, AttributeError) as exc:
        gate = "invalid"
        contract = build_error_contract(script, script, str(exc))
    if args.format == "json":
        print(json.dumps(contract, ensure_ascii=False))
    else:
        print(json.dumps(contract.get("result") if gate != "invalid" else contract["errors"],
                         indent=2, ensure_ascii=False))
    return {"passed": 0, "failed": 1, "pending": 2, "invalid": 3}[gate]


if __name__ == "__main__":
    raise SystemExit(main())
