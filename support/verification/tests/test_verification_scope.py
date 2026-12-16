"""
Verification Scope Contract — 自测。

验证契约 schema 完整性、路径分类、动态 target 生成，以及 baseline-aware 判定。
"""

import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE.parent))

import resolve_verification_scope as rvs  # noqa: E402


def _contract():
    return rvs.load_contract()


# ── schema ──
def test_contract_targets_referenced_by_rules_exist():
    c = _contract()
    target_ids = set(c["targets"])
    for rule in c["rules"]:
        for tid in rule.get("targets", []):
            assert tid in target_ids, f"{rule['id']} 引用不存在的 target: {tid}"


def test_baseline_entries_have_metadata():
    for b in _contract()["baseline_failures"]:
        assert "::" in b["test"], f"baseline 需为 pytest node id: {b}"
        assert b.get("reason"), f"baseline 缺 reason: {b}"


def test_all_rules_have_note():
    for rule in _contract()["rules"]:
        assert rule.get("id")
        assert rule.get("match")
        assert rule.get("note"), f"规则缺 note: {rule['id']}"


# ── path classification ──
def test_glob_star_star_matches_root_and_nested_md():
    assert rvs.match_path("AGENTS.md", "**/*.md")
    assert rvs.match_path("docs/cpca_market_research.md", "**/*.md")
    assert not rvs.match_path("workspace/x.py", "**/*.md")


def test_doc_only_is_noop():
    scope = rvs.resolve_scope(_contract(), ["docs/cpca_market_research.md"])
    assert scope["decision"] == "no-op"
    assert scope["required_targets"] == []
    assert scope["matched_rules"] == ["doc-only"]


def test_research_script_adds_scripts_and_help_smoke():
    path = "workspace/research_scripts/new_report.py"
    scope = rvs.resolve_scope(_contract(), [path])
    ids = {t["id"] for t in scope["required_targets"]}
    assert "pytest.scripts" in ids
    assert f"smoke:{path}" in ids


def test_business_script_adds_core_eval():
    scope = rvs.resolve_scope(_contract(), ["apps/cli/orders/daily_lock_count.py"])
    ids = {t["id"] for t in scope["required_targets"]}
    assert "eval.core" in ids
    assert "pytest.scripts" in ids


def test_capability_change_uses_nearest_tests():
    scope = rvs.resolve_scope(_contract(), ["support/ocr/engine.py"])
    ids = {t["id"] for t in scope["required_targets"]}
    assert "pytest:support/ocr/tests" in ids


def test_notify_connector_change_selects_its_offline_tests():
    scope = rvs.resolve_scope(_contract(), ["connectors/notify/providers/feishu_app_provider.py"])
    ids = {t["id"] for t in scope["required_targets"]}
    assert "pytest:connectors/notify/tests" in ids


def test_feishu_notification_skill_runs_capability_projection():
    scope = rvs.resolve_scope(_contract(), ["skills/feishu-notification/SKILL.md"])
    assert scope["decision"] == "run"
    ids = {t["id"] for t in scope["required_targets"]}
    assert "capability.projection" in ids
    assert "pytest:support/capabilities/tests" in ids
    assert scope["unclassified_files"] == []


def test_capability_registry_change_runs_projection_checks():
    scope = rvs.resolve_scope(_contract(), ["support/capabilities/registry.json"])
    ids = {t["id"] for t in scope["required_targets"]}
    assert "capability.projection" in ids
    assert "pytest:support/capabilities/tests" in ids


def test_opencode_projection_change_runs_capability_checks():
    scope = rvs.resolve_scope(_contract(), [".opencode/skills/order-analysis"])
    ids = {t["id"] for t in scope["required_targets"]}
    assert "capability.projection" in ids


def test_monthly_report_skill_change_runs_its_contract_tests():
    scope = rvs.resolve_scope(_contract(), ["skills/monthly-market-report/SKILL.md"])
    ids = {t["id"] for t in scope["required_targets"]}
    assert "capability.projection" in ids
    assert "pytest:tests/service/test_monthly_market_report.py" in ids


def test_package_init_not_smoked():
    """包的 __init__.py 不是 CLI，不应生成 `python path --help` 冒烟。"""
    scope = rvs.resolve_scope(_contract(), ["jobs/__init__.py"])
    ids = {t["id"] for t in scope["required_targets"]}
    assert "smoke:jobs/__init__.py" not in ids
    assert "jobs.tests" in ids


def test_changed_test_file_runs_itself():
    path = "tests/service/eval/test_context_parser.py"
    scope = rvs.resolve_scope(_contract(), [path])
    ids = {t["id"] for t in scope["required_targets"]}
    assert f"pytest:{path}" in ids


def test_non_test_eval_script_smokes_not_pytest():
    path = "eval/run_capability_audit.py"
    scope = rvs.resolve_scope(_contract(), [path])
    ids = {t["id"] for t in scope["required_targets"]}
    assert f"smoke:{path}" in ids
    assert not any(i.startswith(f"pytest:{path}") for i in ids)
    assert "pytest.eval" in ids and "eval.ci" in ids


def test_nearest_tests_does_not_leak_to_root_tests():
    assert rvs._nearest_tests("data/loaders/thing.py") is None


def test_generated_outputs_are_noop_not_unclassified():
    scope = rvs.resolve_scope(_contract(), ["workspace/outputs/tables/x.csv"])
    assert scope["decision"] == "no-op"
    assert scope["unclassified_files"] == []


def test_generic_dataset_asset_does_not_expand_scope():
    scope = rvs.resolve_scope(
        _contract(), ["data/production/market/cpca/tesla_monthly_wholesale_retail_export.csv"]
    )
    assert scope["decision"] == "no-op"
    assert scope["required_targets"] == []


def test_tp_and_mix_dataset_triggers_build_contract():
    scope = rvs.resolve_scope(_contract(), ["data/production/TP&MIX-ways/registry.json"])
    ids = {t["id"] for t in scope["required_targets"]}
    assert "pytest.dataset" in ids


def test_unclassified_file_review():
    scope = rvs.resolve_scope(_contract(), [".gitignore"])
    assert scope["decision"] == "review"
    assert scope["unclassified_files"] == [".gitignore"]


# ── baseline-aware verdict ──
def test_is_baseline_suffix_match():
    node = "tests/service/test_root_cleanup.py::test_root_docs_not_exists"
    assert rvs._is_baseline(node, {node})
    assert not rvs._is_baseline("tests/service/other.py::test_new", {node})


def test_run_marks_baseline_only_failure_as_passed():
    contract = {
        "baseline_failures": [{"test": "synthetic/case.py::test_known"}],
        "targets": {},
    }
    target = {
        "id": "synthetic.baseline",
        "command": [
            "{python}",
            "-c",
            "import sys; print('FAILED synthetic/case.py::test_known'); sys.exit(1)",
        ],
    }
    res = rvs.run_targets(contract, [target])
    assert res["regressions"] == []
    assert res["executions"][0]["status"] == "passed_with_baseline"


def test_run_flags_non_baseline_failure_as_regression():
    contract = {"baseline_failures": [], "targets": {}}
    target = {
        "id": "synthetic.new",
        "command": [
            "{python}",
            "-c",
            "import sys; print('FAILED synthetic/case.py::test_new'); sys.exit(1)",
        ],
    }
    res = rvs.run_targets(contract, [target])
    assert "synthetic/case.py::test_new" in res["regressions"]
    assert res["executions"][0]["status"] == "failed"


def test_include_forces_run_even_for_doc_only():
    scope = rvs.resolve_scope(_contract(), ["docs/x.md"], include=["pytest.eval"])
    assert scope["decision"] == "run"
    ids = {t["id"] for t in scope["required_targets"]}
    assert "pytest.eval" in ids


def test_run_all_expands_and_marks_source():
    scope = rvs.resolve_scope(_contract(), [], run_all=True)
    assert scope["decision"] == "run"
    assert scope["matched_rules"] == ["ALL(expanded)"]
    assert len(scope["required_targets"]) == len(_contract()["targets"])


def test_monitor_libraries_select_behavior_checks_without_cli_smoke():
    for path, target in (
        ("knowledge/rules/definitions.py", "pytest.monitor-runtime"),
        ("operators/orders/daily.py", "pytest.scripts"),
        ("apps/sales_monitor/daily_card.py", "pytest.scripts"),
        ("jobs/scheduling/sales_scheduler.py", "pytest.monitor-runtime"),
    ):
        scope = rvs.resolve_scope(_contract(), [path])
        assert scope["decision"] == "run"
        ids = {item["id"] for item in scope["required_targets"]}
        assert target in ids
        assert not any(t.startswith("smoke:") for t in ids)
