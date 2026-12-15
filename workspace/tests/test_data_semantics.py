"""Data → Knowledge links, without requiring local datasets or credentials."""
from dataclasses import replace
import json
from pathlib import Path
import subprocess
import sys

import pytest

from knowledge.metrics.registry import MetricRegistry
from workspace.utils import data_semantics as ds

ROOT = Path(__file__).resolve().parents[2]


def test_all_declared_sources_without_sampling(monkeypatch):
    def forbidden(_):
        pytest.fail("metadata lookup must not read datasets")

    monkeypatch.setattr(ds, "_columns", forbidden)
    rows = ds.lookup()
    assert {r["dataset"] for r in rows} == set(ds.DATASETS_BY_KEY)
    assert all(r["grain"] and r["purpose"] and r["schema_status"] == "unchecked" for r in rows)
    assert sum(len(r["metrics"]) for r in rows) == len(MetricRegistry().definitions())
    assert "sales" in ds.lookup("tp_mix_model_monthly")[0]["measures"]
    assert ds.lookup("store_info")[0]["path"] == "external"


def test_alias_projection_and_physical_fields():
    row, = ds.lookup(metric="锁单")
    assert row["dataset"] == "order_data"
    assert row["metrics"]["锁单量"]["distinct_by"] == ["order_number"]
    assert "count_distinct(order_number)" in MetricRegistry().to_metric_defaults_md()
    derived, = ds.lookup(metric="线索转锁单天数")
    assert "first_assign_lock_time" not in derived["declared_fields"]
    assert {"first_assign_time", "lock_time"} <= set(derived["declared_fields"])
    assert ds.lookup(metric="门店线索")[0]["dataset"] == "assign_data"
    with pytest.raises(ValueError, match="不符"):
        ds.lookup("store_daily_leads", "门店线索")


def test_missing_file_and_column_drift(tmp_path, monkeypatch):
    path = tmp_path / "store.csv"
    spec = replace(ds.DATASETS_BY_KEY["store_daily_leads"], path=path)
    monkeypatch.setitem(ds.DATASETS_BY_KEY, spec.key, spec)
    assert ds.lookup(spec.key, check_schema=True)[0]["schema_status"] == "unavailable"
    path.write_text("门店\nPRIVATE\n", encoding="utf-8-sig")
    row, = ds.lookup(spec.key, check_schema=True)
    assert row["missing_fields"] == ["日期"]
    assert "PRIVATE" not in str(row)
    path.write_text("日期,门店\n", encoding="utf-8-sig")
    assert ds.lookup(spec.key, check_schema=True)[0]["schema_status"] == "ok"


@pytest.mark.parametrize("metric,expected", [("锁单", "success"), ("不存在的指标", "error")])
def test_dictionary_json_contract(metric, expected):
    proc = subprocess.run([sys.executable, ds.SCRIPT, "--metric", metric, "--format", "json"],
                          cwd=ROOT, capture_output=True, text=True)
    payload = json.loads(proc.stdout)
    assert payload["status"] == expected
    assert (proc.returncode == 0) == (expected == "success")
    assert {"scope", "result", "followup_context"} <= payload.keys()
