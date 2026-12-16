"""Runtime dataset registry snapshot: schema, refresh status and write integration."""

from __future__ import annotations

import os
import time
from pathlib import Path

from data.contracts.dataset_registry import (
    DatasetSpec,
    load_registry_snapshot,
    write_registry_snapshot,
)


def _csv(path, day="2026-12-02"):
    path.write_text(f"date,value\n2026-12-01,1\n{day},2\n", encoding="utf-8")


def test_write_registry_snapshot_marks_refresh_status(tmp_path):
    paths = {name: tmp_path / f"{name}.csv" for name in ("a", "b", "c", "d")}
    for path in paths.values():
        _csv(path)

    now = time.time()
    os.utime(paths["a"], (now, now))
    for path in (paths["b"], paths["c"], paths["d"]):
        os.utime(path, (now - 100, now - 100))

    specs = tuple(
        DatasetSpec(name, name.upper(), path, step_id, date_columns=("date",))
        for name, path, step_id in (
            ("a", paths["a"], "1"),
            ("b", paths["b"], "1"),
            ("c", paths["c"], "2"),
            ("d", paths["d"], "manual"),
        )
    ) + (DatasetSpec("missing", "MISSING", tmp_path / "missing.csv", "1", date_columns=("date",)),)
    destination = tmp_path / "dataset_registry.json"

    snapshot = write_registry_snapshot(
        path=destination,
        specs=specs,
        run_started=now - 10,
        scope="test",
        failed_steps=("2",),
        refresh_ok=False,
        engine="test",
    )

    statuses = {entry["key"]: entry["refresh_status"] for entry in snapshot["datasets"]}
    assert statuses == {
        "a": "refreshed",
        "b": "unchanged",
        "c": "failed",
        "d": "manual",
        "missing": "missing",
    }
    assert snapshot["refresh"]["refreshed_datasets"] == ["a"]
    assert snapshot["refresh"]["failed_steps"] == ["2"]
    assert snapshot["refresh"]["failed_datasets"] == ["c"]
    assert snapshot["refresh"]["ok"] is False
    assert snapshot["counts"] == {
        "total": 5,
        "refreshed": 1,
        "unchanged": 1,
        "manual": 1,
        "failed": 1,
        "missing": 1,
        "observed": 0,
    }
    a = next(entry for entry in snapshot["datasets"] if entry["key"] == "a")
    assert a["path"] == str(paths["a"])
    assert a["data_asof"] == "2026-12-02T00:00:00"
    assert a["data_asof_column"] == "date"
    assert a["rows"] == 2
    assert snapshot["generated_at"]
    assert load_registry_snapshot(destination)["contract"] == snapshot["contract"]
    assert not list(tmp_path.glob(f".{destination.name}.*.tmp"))


def test_update_all_writes_registry_after_refresh(monkeypatch, tmp_path):
    import data.updater.update_all_datasets as updater

    calls = []
    monkeypatch.setattr(updater, "build_steps", lambda *args, **kwargs: [])
    monkeypatch.setattr(updater, "describe_all", lambda: [])
    monkeypatch.setattr(updater, "format_report", lambda *args, **kwargs: "report")
    monkeypatch.setattr(updater, "load_env_file", lambda *args, **kwargs: None)
    monkeypatch.setattr(updater, "select_tableau_mobile", lambda *args, **kwargs: False)
    monkeypatch.setattr(updater, "DATASET_DIR", tmp_path)
    monkeypatch.setattr(updater, "write_registry_snapshot", lambda **kwargs: calls.append(kwargs) or {})

    assert updater.main(["--scope", "daily"]) == 0
    assert len(calls) == 1
    assert calls[0]["scope"] == "daily"
    assert calls[0]["failed_steps"] == []
    assert calls[0]["refresh_ok"] is True
    assert calls[0]["engine"] == "data/updater/update_all_datasets.py"
    assert "run_started" in calls[0]


def test_update_all_status_only_does_not_write_registry(monkeypatch):
    import data.updater.update_all_datasets as updater

    calls = []
    monkeypatch.setattr(updater, "describe_all", lambda: [])
    monkeypatch.setattr(updater, "format_report", lambda *args, **kwargs: "report")
    monkeypatch.setattr(updater, "write_registry_snapshot", lambda **kwargs: calls.append(kwargs) or {})

    assert updater.main(["--status-only"]) == 0
    assert calls == []


def test_update_all_write_registry_does_not_refresh(monkeypatch):
    import data.updater.update_all_datasets as updater

    calls = []
    monkeypatch.setattr(updater, "write_registry_snapshot", lambda **kwargs: calls.append(kwargs) or {})

    assert updater.main(["--write-registry"]) == 0
    assert len(calls) == 1
    assert calls[0] == {
        "scope": "current_state",
        "engine": "data/updater/update_all_datasets.py --write-registry",
        "refresh_ok": True,
    }


def test_tp_mix_update_writes_registry(monkeypatch, tmp_path):
    import data.updater.update_tp_and_mix_ways_tableau as updater

    calls = []
    monkeypatch.setattr(updater, "load_env_file", lambda *args, **kwargs: None)
    monkeypatch.setattr(updater, "DATASET_ROOT", tmp_path)
    monkeypatch.setattr(updater, "run_update", lambda **kwargs: 0)
    monkeypatch.setattr(updater, "write_registry_snapshot", lambda **kwargs: calls.append(kwargs) or {})

    assert updater.main(["--skip-export", "--dataset-root", str(tmp_path)]) == 0
    assert len(calls) == 1
    assert calls[0]["scope"] == "tp_mix"
    assert calls[0]["failed_datasets"] == ()
    assert calls[0]["refresh_ok"] is True
    assert calls[0]["engine"] == "data/updater/update_tp_and_mix_ways_tableau.py"


def test_tp_mix_builder_writes_registry(monkeypatch, tmp_path):
    import data.builders.build_tp_and_mix_ways_dataset as builder

    calls = []
    output_dirs = tuple(tmp_path / name for name in ("raw", "parquet", "registry", "quality"))
    for name, path in zip(("RAW_CSV_DIR", "PARQUET_DIR", "REGISTRY_DIR", "QUALITY_DIR"), output_dirs):
        monkeypatch.setattr(builder, name, path)
    monkeypatch.setattr(builder, "_DEFAULT_OUTPUT_DIRS", output_dirs)
    monkeypatch.setattr(
        builder,
        "build_tp_and_mix_ways_dataset",
        lambda: [{"table_name": "brand_monthly", "build_status": "success"}],
    )
    monkeypatch.setattr(builder, "write_registry_snapshot", lambda **kwargs: calls.append(kwargs) or {})

    builder.main()
    assert len(calls) == 1
    assert calls[0]["scope"] == "tp_mix_build"
    assert calls[0]["refresh_ok"] is True


def test_data_dictionary_skips_registry_snapshot(tmp_path):
    from apps.cli import data_dictionary

    production = tmp_path / "production"
    production.mkdir()
    (production / "orders.csv").write_text("date,value\n2026-12-01,1\n", encoding="utf-8")
    (production / "dataset_registry.json").write_text('{"datasets": []}', encoding="utf-8")

    records = data_dictionary.build_dictionary(production, 5)
    assert {record["file_name"] for record in records} == {"orders.csv"}


def test_makefile_has_data_registry_target():
    root = Path(__file__).resolve().parents[3]
    text = (root / "Makefile").read_text(encoding="utf-8")
    assert "\ndata-registry:" in text
    assert "update_all_datasets.py --write-registry" in text
