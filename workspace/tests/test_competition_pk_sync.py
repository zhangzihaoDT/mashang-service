"""竞争 PK 飞书 → CSV 同步脚本测试（不触网：fetch_records 全部 monkeypatch）。"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pandas as pd
import pytest

_REPO = Path(__file__).resolve().parents[2]
_SYNC_PATH = _REPO / "dataset" / "updater" / "competition_pk_to_csv.py"

COLUMNS = ["Week", "车系", "品牌", "PK次数", "PK正向排名", "PK反向排名", "series"]


def _load_sync():
    spec = importlib.util.spec_from_file_location("competition_pk_sync_test", _SYNC_PATH)
    if spec is None or spec.loader is None:
        raise ImportError(f"无法加载 {_SYNC_PATH}")
    mod = importlib.util.module_from_spec(spec)
    sys.modules["competition_pk_sync_test"] = mod
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture()
def sync():
    return _load_sync()


def _rec(week: str, model: str, pk: str, pos: int, neg: int, *, series: str = "LS6", brand: str | None = "测试品牌") -> dict:
    fields = {
        "Week": [{"text": week}],
        "车系": [{"text": model}],
        "PK次数": [{"text": pk}],
        "PK正向排名": pos,
        "PK反向排名": neg,
        "series": series,
    }
    if brand is not None:
        fields["品牌"] = [{"text": brand}]
    return {"record_id": f"rec{model}", "fields": fields}


def _old_csv(tmp_path: Path, rows: list[dict]) -> Path:
    path = tmp_path / "competition_pk_weekly.csv"
    pd.DataFrame(rows, columns=COLUMNS).to_csv(path, index=False, encoding="utf-8-sig")
    return path


# ------------------------------------------------------------------------ transform


def test_flatten_value_handles_text_arrays_and_numbers(sync):
    assert sync.flatten_value([{"text": "小米SU7"}]) == "小米SU7"
    assert sync.flatten_value([{"text": "阿维塔 "}, {"text": "07"}]) == "阿维塔 07"
    assert sync.flatten_value(1475) == "1475"
    assert sync.flatten_value(1475.0) == "1475"
    assert sync.flatten_value(None) == ""


def test_records_to_frame_sorts_and_keeps_thousands_separator(sync):
    records = [
        _rec("2026-01-12 ~ 2026-01-18", "竞品B", "900", 2, 1),
        _rec("2026-01-05～01-11", "竞品A", "1,475", 1, 12),
        _rec("2026-01-05～01-11", "竞品C", "485", 3, 10),
    ]
    frame, warnings = sync.records_to_frame(records)
    assert list(frame.columns) == COLUMNS
    assert len(frame) == 3
    # 最早周在前，周内按 PK次数 降序
    assert frame.iloc[0]["车系"] == "竞品A"
    assert frame.iloc[0]["PK次数"] == "1,475"
    assert frame.iloc[1]["车系"] == "竞品C"
    assert warnings == []


def test_records_to_frame_warns_on_missing_field(sync):
    frame, warnings = sync.records_to_frame([_rec("2026-01-05～01-11", "竞品A", "900", 1, 2, brand=None)])
    assert frame.iloc[0]["品牌"] == ""
    assert any("品牌" in w for w in warnings)


# ---------------------------------------------------------------------------- plan


def test_build_plan_counts_removed_and_drop(sync):
    old = pd.DataFrame(
        [
            ["2026-01-05～01-11", "A", "x", "1", 1, 1, "LS6"],
            ["2026-01-05～01-11", "B", "x", "2", 2, 2, "LS6"],
            ["2026-01-12～01-18", "A", "x", "3", 1, 1, "LS6"],
        ],
        columns=COLUMNS,
    )
    new = old.iloc[:2].reset_index(drop=True)
    plan = sync.build_plan(old, new)
    assert plan["old_rows"] == 3 and plan["new_rows"] == 2
    assert plan["removed_keys"] == 1
    assert plan["drop_pct"] == 33.33
    assert plan["duplicate_rows"] == 0


def test_build_plan_detects_duplicate_key(sync):
    new = pd.DataFrame(
        [
            ["2026-01-05～01-11", "A", "x", "1", 1, 1, "LS6"],
            ["2026-01-05～01-11", "A", "x", "2", 2, 2, "LS6"],
        ],
        columns=COLUMNS,
    )
    assert sync.build_plan(new, new)["duplicate_rows"] == 1


# ----------------------------------------------------------------------------- CLI


def test_main_dry_run_does_not_write(sync, tmp_path, monkeypatch, capsys):
    old = _old_csv(
        tmp_path,
        [["2026-01-05～01-11", "A", "x", "1", 1, 1, "LS6"], ["2026-01-12～01-18", "A", "x", "2", 1, 1, "LS6"]],
    )
    before = old.read_bytes()
    monkeypatch.setattr(sync, "fetch_records", lambda **kw: [_rec("2026-01-05～01-11", "A", "1", 1, 1)])
    code = sync.main(["--dry-run", "--csv", str(old), "--max-drop-pct", "100", "--format", "json"])
    payload = json.loads(capsys.readouterr().out)
    assert code == 0
    assert payload["result"]["new_rows"] == 1
    assert old.read_bytes() == before


def test_main_blocks_on_excess_drop(sync, tmp_path, monkeypatch, capsys):
    rows = [[f"2026-01-{day:02d}～01-{day + 6:02d}", "A", "x", "1", 1, 1, "LS6"] for day in (5, 12, 19, 26)]
    old = _old_csv(tmp_path, rows)
    before = old.read_bytes()
    monkeypatch.setattr(sync, "fetch_records", lambda **kw: [_rec("2026-01-05～01-11", "A", "1", 1, 1)])
    code = sync.main(["--csv", str(old), "--max-drop-pct", "20", "--format", "json"])
    payload = json.loads(capsys.readouterr().out)
    assert code == 1
    assert any("超过阈值" in e for e in payload["errors"])
    assert old.read_bytes() == before


def test_main_force_writes_full_mirror(sync, tmp_path, monkeypatch):
    old = _old_csv(
        tmp_path,
        [[f"2026-01-{day:02d}～01-{day + 6:02d}", "A", "x", "1", 1, 1, "LS6"] for day in (5, 12, 19, 26)],
    )
    records = [
        _rec("2026-01-05～01-11", "竞品A", "1,475", 1, 12),
        _rec("2026-01-05～01-11", "竞品B", "485", 3, 10),
    ]
    monkeypatch.setattr(sync, "fetch_records", lambda **kw: records)
    code = sync.main(["--csv", str(old), "--force"])
    assert code == 0
    written = pd.read_csv(old, encoding="utf-8-sig")
    assert list(written.columns) == COLUMNS
    assert len(written) == 2
    assert written.iloc[0]["PK次数"] == "1,475"
    assert written.iloc[0]["PK正向排名"] == 1


def test_main_empty_remote_aborts(sync, tmp_path, monkeypatch, capsys):
    old = _old_csv(tmp_path, [["2026-01-05～01-11", "A", "x", "1", 1, 1, "LS6"]])
    before = old.read_bytes()
    monkeypatch.setattr(sync, "fetch_records", lambda **kw: [])
    code = sync.main(["--csv", str(old), "--format", "json"])
    payload = json.loads(capsys.readouterr().out)
    assert code == 1
    assert any("0 行" in e for e in payload["errors"])
    assert old.read_bytes() == before


def test_main_schema_drift_aborts(sync, tmp_path, monkeypatch, capsys):
    old = _old_csv(tmp_path, [["2026-01-05～01-11", "A", "x", "1", 1, 1, "LS6"]])
    before = old.read_bytes()
    records = [
        _rec("2026-01-05～01-11", "A", "1", 1, 1, brand=None),
        _rec("2026-01-12～01-18", "A", "2", 1, 1, brand=None),
    ]
    monkeypatch.setattr(sync, "fetch_records", lambda **kw: records)
    code = sync.main(["--csv", str(old), "--format", "json"])
    payload = json.loads(capsys.readouterr().out)
    assert code == 1
    assert any("整列为空" in e for e in payload["errors"])
    assert old.read_bytes() == before


def test_main_config_defaults_point_to_pk_table(sync):
    cfg = sync._config()
    assert cfg["app_token"] == "BkeHbtbZHa9HyrsYFzRcXgFln0b"
    assert cfg["table_id"] == "tblzp6ml2tfTwGKo"
