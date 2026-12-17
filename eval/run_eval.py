#!/usr/bin/env python
"""
Unified Eval Runner — 统一评测入口

聚合 parser / followup / numeric / reference / smoke / contract 六个套件。
agent_efficiency 是显式 opt-in 的记录读取套件，不会自行启动模型。
支持分层: core (默认) / research / all / ci。

用法:
    python eval/run_eval.py --help
    python eval/run_eval.py --suite core
    python eval/run_eval.py --suite research
    python eval/run_eval.py --suite all
    python eval/run_eval.py --suite ci
    python eval/run_eval.py --suite all --format json --output outputs/tables/unified_eval_result.json
"""

import sys, argparse, json, subprocess, re
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))


DEFAULT_FOLLOWUP_CASES = str(Path(__file__).resolve().parent / "cases" / "followup_cases.json")
DEFAULT_NUMERIC_CASES = str(Path(__file__).resolve().parent / "cases" / "numeric_cases.json")
DEFAULT_REFERENCE_CASES = str(Path(__file__).resolve().parent / "cases" / "result_reference_cases.json")

# Core tier: 稳定日常脚本，自动调度
CORE_CONTRACT_SCRIPTS = [
    "apps/cli/orders/daily_lock_count.py --date 2026-06-10 --format json",
    "apps/cli/orders/lock_distribution.py model --date 2026-06-10 --format json",
    "apps/cli/orders/lock_distribution.py city --date 2026-06-10 --format json",
    "apps/leads/assign_conversion_analysis.py --start-date 2026-06-01 --end-date 2026-06-10 --format json",
    "apps/configuration/attribute_penetration_report.py --series LS6 --attribute 激光雷达 --limit 5 --format json",
    "apps/pricing/atp_price_report.py --month 2026-05 --format json",
]

# Research tier: 需要用户明确要求才调用的脚本
RESEARCH_CONTRACT_SCRIPTS = [
    "workspace/research_scripts/cohort_forecast.py --start-date 2026-06-01 --end-date 2026-06-10 --format json",
    "workspace/research_scripts/lock_predict_backtest.py --format json",
]

CONTRACT_REQUIRED_FIELDS = ["status", "script", "scope", "result", "followup_context", "warnings", "errors"]

# Numeric cases are read from JSON and filtered by tier in _run_suite_numeric


def _run_suite_parser(as_of: str = "2026-06-11") -> dict:
    """Run parser match evaluation via followup runner parse-text mode."""
    runner = Path(__file__).resolve().parent / "run_followup_eval.py"
    cases = DEFAULT_FOLLOWUP_CASES
    result = subprocess.run(
        [sys.executable, str(runner), "--cases", str(cases),
         "--parse-text", "--dry-run", "--as-of-date", as_of, "--format", "json"],
        capture_output=True, text=True, timeout=60,
    )
    if result.returncode != 0:
        return {"status": "error", "total": 0, "passed": 0, "failed": 0, "error": result.stderr[:500]}
    data = json.loads(result.stdout)
    meta = data.get("meta", {})
    total = meta.get("total_turns", 0)
    matched = meta.get("context_matched_turns", meta.get("context_match_rate", 0))
    if isinstance(matched, float):
        matched = int(matched * total)
    passed = matched
    failed = total - passed
    return {
        "status": "success" if failed == 0 else "partial",
        "total": total, "passed": passed, "failed": failed,
        "pass_rate": round(passed / total, 4) if total else 0,
        "context_match_rate": meta.get("context_match_rate", 0),
    }


def _run_suite_followup(as_of: str = "2026-06-11") -> dict:
    """Run followup cases in expected-context mode."""
    runner = Path(__file__).resolve().parent / "run_followup_eval.py"
    cases = DEFAULT_FOLLOWUP_CASES
    result = subprocess.run(
        [sys.executable, str(runner), "--cases", str(cases),
         "--dry-run", "--as-of-date", as_of, "--format", "json"],
        capture_output=True, text=True, timeout=60,
    )
    if result.returncode != 0:
        return {"status": "error", "total": 0, "passed": 0, "failed": 0, "error": result.stderr[:500]}
    data = json.loads(result.stdout)
    meta = data.get("meta", {})
    total = meta.get("total_turns", 0)
    executable = meta.get("executable_turns", 0)
    failed = total - executable
    return {"status": "success" if failed == 0 else "partial", "total": total, "passed": executable, "failed": failed}


def _run_suite_numeric(timeout: int = 120, tier: str = "all") -> dict:
    """Run numeric eval, optionally filtered by tier."""
    runner = Path(__file__).resolve().parent / "run_numeric_eval.py"
    cases = DEFAULT_NUMERIC_CASES
    # Numeric runner supports --tier filter
    cmd = [sys.executable, str(runner), "--cases", str(cases), "--format", "json", "--timeout", str(timeout)]
    if tier != "all":
        cmd.extend(["--tier", tier])
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout + 30)
    if result.returncode != 0:
        return {"status": "error", "total": 0, "passed": 0, "failed": 0, "error": result.stderr[:500]}
    data = json.loads(result.stdout)
    meta = data.get("meta", {})
    return {
        "status": "success" if meta.get("failed", 0) == 0 else "partial",
        "total": meta.get("total", 0), "passed": meta.get("passed", 0), "failed": meta.get("failed", 0),
        "pass_rate": meta.get("pass_rate", 0),
    }


def _run_suite_reference() -> dict:
    """Run reference eval."""
    runner = Path(__file__).resolve().parent / "run_reference_eval.py"
    cases = DEFAULT_REFERENCE_CASES
    r = subprocess.run(
        [sys.executable, str(runner), "--cases", str(cases), "--format", "json"],
        capture_output=True, text=True, timeout=60,
    )
    if r.returncode != 0:
        return {"status": "error", "total": 0, "passed": 0, "failed": 0, "error": r.stderr[:500]}
    data = json.loads(r.stdout)
    meta = data.get("meta", {})
    return {
        "status": "success" if meta.get("failed", 0) == 0 else "partial",
        "total": meta.get("total", 0), "passed": meta.get("passed", 0), "failed": meta.get("failed", 0),
        "pass_rate": meta.get("pass_rate", 0),
    }


def _run_suite_smoke() -> dict:
    """Run offline contract and discovery tests without recursively invoking Eval."""
    import tempfile
    import xml.etree.ElementTree as ET
    with tempfile.TemporaryDirectory() as tmp:
        report = Path(tmp) / "smoke.xml"
        r = subprocess.run(
            [sys.executable, "-m", "pytest", "tests/service/scripts/test_result_contract.py",
             "tests/service/test_cold_start.py", "tests/service/test_v3_order_assets.py",
             "-q", "--junitxml", str(report)], cwd=PROJECT_ROOT,
            capture_output=True, text=True, timeout=120,
        )
        if not report.is_file():
            return {"status": "error", "error": (r.stderr or r.stdout)[-500:]}
        cases = ET.parse(report).findall(".//testcase")
        passed = sum(all(case.find(tag) is None for tag in ("failure", "error", "skipped")) for case in cases)
        ok = r.returncode == 0 and passed == len(cases) and passed > 0
        return {"status": "success" if ok else "error", "total": len(cases), "passed": passed,
                "failed": len(cases) - passed, **({} if ok else {"error": r.stdout[-500:]})}


def _run_suite_contract(timeout: int = 60, tier: str = "all") -> dict:
    """Run Contract Gate: verify scripts produce valid contracts.
    tier='core': only core scripts; 'research': only research; 'all': both."""
    contract_scripts = CORE_CONTRACT_SCRIPTS[:]
    if tier in ("research", "all"):
        contract_scripts += RESEARCH_CONTRACT_SCRIPTS
    results = []
    for cmd_template in contract_scripts:
        full_cmd = f"{sys.executable} {cmd_template}"
        try:
            r = subprocess.run(full_cmd, shell=True, capture_output=True, text=True, timeout=timeout)
            if r.returncode != 0:
                results.append({"script": cmd_template, "passed": False, "error": r.stderr[:200]})
                continue
            contract = json.loads(r.stdout)
            missing = [f for f in CONTRACT_REQUIRED_FIELDS if f not in contract]
            status = contract.get("status")
            results.append({
                "script": cmd_template,
                "passed": len(missing) == 0 and status not in ("error", None),
                "missing_fields": missing,
                "status": status,
            })
        except json.JSONDecodeError as e:
            results.append({"script": cmd_template, "passed": False, "error": f"JSON parse: {e}"})
        except Exception as e:
            results.append({"script": cmd_template, "passed": False, "error": str(e)})

    passed = sum(1 for r in results if r["passed"])
    failed = sum(1 for r in results if not r["passed"])
    return {
        "status": "success" if failed == 0 else "partial",
        "total": len(results), "passed": passed, "failed": failed,
        "details": results,
    }


def _run_suite_agent_efficiency(records_dir: str | None = None) -> dict:
    """Evaluate already-recorded agent-efficiency attempts without running a model."""
    if not records_dir:
        return {
            "status": "error", "total": 0, "passed": 0, "failed": 0,
            "error": "agent_efficiency is opt-in; pass --agent-efficiency-records <run records dir>",
        }
    root = Path(records_dir)
    if not root.is_dir():
        return {
            "status": "error", "total": 0, "passed": 0, "failed": 0,
            "error": f"agent_efficiency records directory not found: {root}",
        }
    details = []
    for path in sorted(root.glob("**/record.v1.json")):
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            details.append({"record": str(path), "passed": False, "error": str(exc)})
            continue
        passed = (
            record.get("outcome", {}).get("status") == "success"
            and record.get("quality", {}).get("verdict") == "pass"
        )
        metrics = record.get("metrics", {})
        details.append({
            "record": str(path),
            "run_id": record.get("run_id"),
            "case_id": record.get("case_id"),
            "arm": record.get("candidate", {}).get("id"),
            "passed": passed,
            "status": record.get("outcome", {}).get("status"),
            "model_steps": metrics.get("model_steps"),
            "tool_calls": metrics.get("tool_calls"),
            "wall_ms": metrics.get("wall_ms"),
            "total_tokens": metrics.get("tokens", {}).get("total_tokens"),
            "output_tokens": metrics.get("tokens", {}).get("output_tokens"),
        })
    passed_count = sum(1 for item in details if item.get("passed"))
    failed_count = len(details) - passed_count
    return {
        "status": "success" if details and failed_count == 0 else "partial" if details else "error",
        "total": len(details), "passed": passed_count, "failed": failed_count,
        "details": details,
        **({} if details else {"error": "no record.v1.json files found"}),
    }


SUITE_REGISTRY = {
    "parser": _run_suite_parser,
    "followup": _run_suite_followup,
    "numeric": lambda timeout=120: _run_suite_numeric(timeout=timeout, tier="all"),
    "reference": _run_suite_reference,
    "smoke": _run_suite_smoke,
    "contract": lambda timeout=60: _run_suite_contract(timeout=timeout, tier="all"),
    "agent_efficiency": _run_suite_agent_efficiency,
    "core": lambda timeout=120:
        {"numeric": _run_suite_numeric(timeout=timeout, tier="core"),
         "contract": _run_suite_contract(timeout=min(timeout, 60), tier="core")},
    "research": lambda timeout=120:
        {"numeric": _run_suite_numeric(timeout=timeout, tier="research"),
         "contract": _run_suite_contract(timeout=min(timeout, 60), tier="research")},
}

CI_SAFE_SUITES = ["parser", "followup", "reference"]

# 默认 eval = core + parser + followup + reference（不含 research）
DEFAULT_EVAL_SUITES = ["core", "parser", "followup", "reference"]


def parse_args():
    p = argparse.ArgumentParser(description="Unified Eval Runner")
    p.add_argument("--suite", type=str, default="default",
                   help="测试套件: default(默认core+parser+followup+reference) / all / ci / research / core / agent_efficiency / 逗号分隔")
    p.add_argument("--ci", action="store_true", help="CI-safe 模式")
    p.add_argument("--output", type=str, help="输出 JSON 文件路径")
    p.add_argument("--format", type=str, default="terminal", choices=["terminal", "json"])
    p.add_argument("--as-of-date", type=str, default="2026-06-11")
    p.add_argument("--timeout", type=int, default=120)
    p.add_argument("--agent-efficiency-records", type=str, default=None,
                   help="records directory for opt-in suite agent_efficiency (does not run a model)")
    return p.parse_args()


def _resolve_suites(name: str) -> list[str]:
    """Resolve suite name to list of suite/phase names."""
    if name == "all":
        # all = all primitive suites + core + research (but numeric/contract already include all tiers)
        return [s for s in SUITE_REGISTRY if s not in ("core", "research", "agent_efficiency")]
    if name == "ci":
        return CI_SAFE_SUITES
    if name == "core":
        return ["core"]
    if name == "research":
        return ["research"]
    if name == "default":
        return DEFAULT_EVAL_SUITES
    return [s.strip() for s in name.split(",") if s.strip() in SUITE_REGISTRY]


def resolve_output_path(output: str | None) -> Path | None:
    return PROJECT_ROOT / output if output else None



def main():
    args = parse_args()

    if args.ci:
        suites = CI_SAFE_SUITES
    else:
        suites = _resolve_suites(args.suite)

    suite_results = {}
    total_passed = 0
    total_failed = 0
    total_count = 0
    errors = []
    warnings = []

    for name in suites:
        try:
            kwargs = {}
            if name in ("numeric", "contract"):
                kwargs["timeout"] = args.timeout
            if name in ("parser", "followup"):
                kwargs["as_of"] = args.as_of_date
            if name == "agent_efficiency":
                kwargs["records_dir"] = args.agent_efficiency_records
            result = SUITE_REGISTRY[name](**kwargs)
            # Flatten composite suites (core/research return dict of sub-suites)
            if isinstance(result, dict) and any(k in result for k in ("numeric", "contract")):
                for sub_name, sub_result in result.items():
                    full_name = f"{name}.{sub_name}"
                    suite_results[full_name] = sub_result
                    total_passed += sub_result.get("passed", 0)
                    total_failed += sub_result.get("failed", 0)
                    total_count += sub_result.get("total", 0)
                    if sub_result.get("status") == "error":
                        errors.append(f"{full_name}: {sub_result.get('error', 'unknown')}")
            else:
                suite_results[name] = result
                total_passed += result.get("passed", 0)
                total_failed += result.get("failed", 0)
                total_count += result.get("total", 0)
                if result.get("status") == "error":
                    errors.append(f"{name}: {result.get('error', 'unknown')}")
        except Exception as e:
            suite_results[name] = {"status": "error", "error": str(e)}
            errors.append(f"{name}: {e}")

    # 统一 suite pass_rate 到 0-1（兼容部分 runner 返回百分比格式）
    for _res in suite_results.values():
        _pr = _res.get("pass_rate")
        if isinstance(_pr, (int, float)) and _pr > 1:
            _res["pass_rate"] = _pr / 100

    failures = [name for name, result in suite_results.items()
                if result.get("status") != "success" or result.get("failed") or not result.get("total")]
    if not suite_results:
        errors.append("No suites selected")
    output = {
        "status": "success" if not errors and not failures else "partial",
        "generated_at": datetime.now().strftime("%Y-%m-%dT%H:%M:%S"),
        "summary": {
            "total_suites": len(suite_results),
            "passed_suites": len(suite_results) - len(failures),
            "failed_suites": len(failures),
            "pass_rate": round(total_passed / total_count, 4) if total_count else 0,
        },
        "suites": suite_results,
        "errors": errors,
        "warnings": warnings,
    }

    out_path = resolve_output_path(args.output if hasattr(args, "output") else None)

    body = json.dumps(output, ensure_ascii=False, indent=2)
    if out_path:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(body, encoding="utf-8")
        print(f"[Output] JSON: {out_path}")

    if args.format == "json":
        if not out_path:
            print(body)
    else:
        print(f"{'='*60}")
        print(f"Unified Eval Runner")
        print(f"{'='*60}")
        print(f"  Total suites: {output['summary']['total_suites']}")
        print(f"  Passed: {output['summary']['passed_suites']}, Failed: {output['summary']['failed_suites']}")
        print(f"  Overall pass rate: {output['summary']['pass_rate']*100:.1f}%")
        print()
        for name, result in suite_results.items():
            emoji = "✅" if result.get("status") == "success" else "⚠️" if result.get("status") == "partial" else "❌"
            pct = result.get("pass_rate", result.get("passed", 0) / max(result.get("total", 1), 1))
            if isinstance(pct, float):
                pct_str = f" ({pct*100:.1f}%)"
            else:
                pct_str = ""
            print(f"  {emoji} {name}: {result.get('passed', 0)}/{result.get('total', 0)}{pct_str}")
            if result.get("error"):
                print(f"     error: {result['error'][:100]}")
        print()

    return output


if __name__ == "__main__":
    sys.exit(0 if main()["status"] == "success" else 1)
