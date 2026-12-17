"""Scorer and eval-integration checks for the Agent Efficiency V1 harness."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _load_runner():
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "agent_efficiency_runner", ROOT / "eval/run_agent_efficiency.py"
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _primary_text(case: dict) -> str:
    parts = [
        "小鹏汽车 2026年11月销量，TP&MIX-ways 乘用车上险。",
        "小鹏汽车合计 45,865 辆。",
        "腾势 N8 纯电 1,462 辆，不包含 N8L。",
    ]
    for row in case["expected"]["row_checks"]:
        parts.append(f"{row['name']} {row['total']:,} 辆")
    return "；".join(parts)


def test_primary_scorer_accepts_prompt_grounded_facts():
    case = _load_runner().find_case(None, "primary")
    parts, checks = _load_runner().score_expected(case, _load_runner().normalize(_primary_text(case)))
    assert parts == {"correctness": "pass", "completeness": "pass", "provenance": "pass"}
    assert all(c["verdict"] == "pass" for c in checks)


def test_primary_scorer_rejects_wrong_total_and_n8l_confusion():
    original = _load_runner()
    case = original.find_case(None, "primary")
    wrong = _primary_text(case).replace("45,865", "45,866")
    parts, checks = original.score_expected(case, original.normalize(wrong))
    assert parts["correctness"] == "fail"
    assert any(c["id"] == "fact.brand_total" and c["verdict"] == "fail" for c in checks)

    n8l_only = "TP&MIX-ways 乘用车上险 2026年11月，小鹏汽车合计 45,865 辆"
    for row in case["expected"]["row_checks"]:
        n8l_only += f"；{row['name']} {row['total']} 辆"
    n8l_only += "；腾势 N8L 纯电 1,462 辆"
    parts, checks = original.score_expected(case, original.normalize(n8l_only))
    assert parts["correctness"] == "fail"
    assert any(c["id"] == "fact.denza_n8_bev" and c["verdict"] == "fail" for c in checks)


def test_guard_scorer_checks_explicit_split_labels():
    runner = _load_runner()
    case = runner.find_case(None, "guard")
    text = (
        "TP&MIX-ways 乘用车上险 2026年11月；比亚迪合计 217,449 辆；"
        "纯电 153,614 辆，插混 63,835 辆；腾势N8 纯电 1,462 辆；"
    )
    for row in case["expected"]["row_checks"]:
        text += f"{row['name']} 总 {row['total']} "
        for segment in row["segments"]:
            text += f"分项 {segment['value']} "
    parts, checks = runner.score_expected(case, runner.normalize(text))
    assert parts["correctness"] == "pass"
    assert parts["completeness"] == "pass"
    assert all(c["verdict"] == "pass" for c in checks)


def test_unified_eval_has_opt_in_agent_efficiency_suite(tmp_path):
    sys.path.insert(0, str(ROOT))
    from eval.run_eval import _resolve_suites, _run_suite_agent_efficiency

    assert "agent_efficiency" not in _resolve_suites("all")
    assert _resolve_suites("agent_efficiency") == ["agent_efficiency"]
    assert _run_suite_agent_efficiency()["status"] == "error"

    records = tmp_path / "records"
    (records / "pass").mkdir(parents=True)
    (records / "fail").mkdir()
    pass_record = {
        "run_id": "pass", "case_id": "c", "candidate": {"id": "candidate"},
        "outcome": {"status": "success"}, "quality": {"verdict": "pass"},
        "metrics": {"model_steps": 8, "tool_calls": 10, "wall_ms": 1000,
                    "tokens": {"total_tokens": 100, "output_tokens": 20}},
    }
    fail_record = {**pass_record, "run_id": "fail", "outcome": {"status": "incorrect"},
                   "quality": {"verdict": "fail"}}
    (records / "pass/record.v1.json").write_text(json.dumps(pass_record), encoding="utf-8")
    (records / "fail/record.v1.json").write_text(json.dumps(fail_record), encoding="utf-8")
    result = _run_suite_agent_efficiency(str(records))
    assert result["total"] == 2 and result["passed"] == 1 and result["failed"] == 1
    assert result["status"] == "partial"
