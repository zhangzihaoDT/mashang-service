"""Generated Job Catalog and discovery CLI contract tests."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from jobs import catalog
from jobs.adapter import load_jobs

ROOT = Path(__file__).resolve().parents[2]
CATALOG = ROOT / "docs/jobs/job_catalog.md"


def test_catalog_metadata_is_complete():
    jobs = catalog.load_feature_jobs()
    assert len(jobs) == len(load_jobs())
    assert catalog.validate_catalog(jobs) == []
    for job_id, job in jobs.items():
        assert job["side_effect"] in catalog.SIDE_EFFECTS, job_id
        assert job["applicable_when"] and job["not_applicable_when"], job_id
        assert job["intent"] and job["input_contract"] and job["output_contract"], job_id


def test_generated_job_catalog_is_fresh():
    assert CATALOG.is_file()
    assert CATALOG.read_text(encoding="utf-8") == catalog.render_catalog(catalog.load_feature_jobs())
    for job_id in load_jobs():
        assert f"### `{job_id}`" in CATALOG.read_text(encoding="utf-8")


def test_cli_list_json_is_structural_discovery():
    result = subprocess.run(
        [sys.executable, "-m", "jobs.cli", "--list", "--format", "json"],
        cwd=ROOT, capture_output=True, text=True, timeout=30,
    )
    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload["schema_version"] == 1
    assert payload["source"] == "jobs/config/jobs_config.json"
    assert payload["count"] == len(load_jobs())
    jobs = payload["jobs"]
    assert [item["job_id"] for item in jobs] == list(load_jobs())
    for item in jobs:
        assert item["intent"]
        assert item["side_effect"] in catalog.SIDE_EFFECTS
        assert "required_params" in item
        assert isinstance(item["timeout_seconds"], int)


def test_cli_describe_json_carries_full_execution_contract():
    result = subprocess.run(
        [sys.executable, "-m", "jobs.cli", "--describe", "auto-market-overview", "--format", "json"],
        cwd=ROOT, capture_output=True, text=True, timeout=30,
    )
    assert result.returncode == 0, result.stderr
    described = json.loads(result.stdout)
    assert described["job_id"] == "auto-market-overview"
    for field in (
        "intent", "params", "input_contract", "output_contract", "side_effect",
        "authorization", "timeout_seconds", "applicable_when", "not_applicable_when",
    ):
        assert described[field], field
    assert described["required_params"] == ["request"]
    assert described["params"]["request"]["required"] is True
    assert described["timeout_seconds"] == 120


def test_cli_describe_text_and_unknown_job():
    result = subprocess.run(
        [sys.executable, "-m", "jobs.cli", "--describe", "daily_lock_count"],
        cwd=ROOT, capture_output=True, text=True, timeout=30,
    )
    assert result.returncode == 0
    assert "job: daily_lock_count" in result.stdout or "Job: daily_lock_count" in result.stdout
    assert "side_effect: read-only" in result.stdout

    missing = subprocess.run(
        [sys.executable, "-m", "jobs.cli", "--describe", "not-a-job"],
        cwd=ROOT, capture_output=True, text=True, timeout=30,
    )
    assert missing.returncode == 1
    assert "unknown feature_job" in missing.stderr


def test_capability_matrix_contains_job_catalog_for_every_job():
    text = (ROOT / "docs/architecture/capability-consumption-matrix.md").read_text(encoding="utf-8")
    assert "## Job Catalog" in text
    for job_id in load_jobs():
        assert f"`{job_id}`" in text


def test_production_refresh_commands_never_call_make():
    """Makefile 委托 Job，生产执行器直接调用 updater；反向 make 会造成循环委托。"""
    from jobs import production

    for job_id in production.REFRESH_SCOPES:
        argv = production.refresh_command(job_id)
        assert argv[0] == sys.executable
        assert argv[1].startswith("data/updater/")
        assert "make" not in Path(argv[0]).name
    assert production.status_command()[-1] == "--status-only"


def test_makefile_refresh_targets_delegate_to_registered_jobs():
    """便捷入口只能转调 jobs.cli；不能绕过生产执行器，亦不能反向递归。"""
    lines = (ROOT / "Makefile").read_text(encoding="utf-8").splitlines()
    for target, job_id in {
        "data-refresh-daily": "data_refresh_daily",
        "data-refresh-tableau-hs": "data_refresh_tableau_hs",
        "update-tp-and-mix-ways-dataset": "update_tp_and_mix_ways_dataset",
    }.items():
        index = next(i for i, line in enumerate(lines) if line.strip() == f"{target}:")
        recipe = " ".join(lines[index + 1:index + 2])
        assert "-m jobs.cli" in recipe and f"--job {job_id}" in recipe
    text = "\n".join(lines)
    assert "--job data_refresh_$(subst -,_,$*)" in text


def test_makefile_monitor_sync_delegates_to_workflow_job():
    lines = (ROOT / "Makefile").read_text(encoding="utf-8").splitlines()
    index = next(i for i, line in enumerate(lines) if line.strip() == "monitor-sync:")
    block = []
    for line in lines[index + 1:]:
        if line and not line.startswith("\t"):
            break
        block.append(line)
    recipe = " ".join(block)
    assert "-m jobs.cli --job monitor_sync" in recipe
    assert "--job-param" in recipe
    assert "order_data_to_parquet.py" not in recipe
    assert "vehicle_sales_monitor.py" not in recipe


def test_makefile_full_maintenance_uses_shared_lock_wrapper():
    lines = (ROOT / "Makefile").read_text(encoding="utf-8").splitlines()
    index = next(i for i, line in enumerate(lines) if line.strip() == "data-refresh:")
    recipe = " ".join(line for line in lines[index + 1:index + 2])
    assert "jobs.production maintenance full" in recipe
    assert "update_all_datasets.py" not in recipe


def test_known_task_skills_route_directly_not_via_mandatory_discovery():
    auto = (ROOT / "skills/automotive-sales-query/SKILL.md").read_text(encoding="utf-8")
    assert "先直接、再发现" in auto
    assert "不要再 `--list`、`--describe` 或读 README" in auto

    order = (ROOT / "skills/order-analysis/references.md").read_text(encoding="utf-8")
    assert "jobs.cli --job daily_lock_count" in order
    assert "不必先 `--list` / `--describe`" in order
