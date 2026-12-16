"""竞争 PK 正反向排名校验脚本测试。

覆盖：周标签解析（全角/缺年份/跨年）、千分位、重复键、周断档、新鲜度、CLI 退出码，
以及 data_path.md 登记与 registry 契约的一致性（数据文件缺失时跳过）。
"""

from __future__ import annotations

import importlib.util
import json
import sys
from datetime import date
from pathlib import Path

import pandas as pd
import pytest

_WS = Path(__file__).resolve().parents[1].parent / "workspace"
_REPO = _WS.parent
if str(_WS) not in sys.path:
    sys.path.insert(0, str(_WS))

from data.contracts.validate_competition_pk import analyze, main, parse_week  # noqa: E402

COLUMNS = ["Week", "车系", "品牌", "PK次数", "PK正向排名", "PK反向排名", "series"]


def _frame(rows: list[list[object]]) -> pd.DataFrame:
    return pd.DataFrame(rows, columns=COLUMNS)


def _row(week: str, model: str, pk: object, pos: int, neg: int, series: str = "LS6") -> list[object]:
    return [week, model, "测试品牌", pk, pos, neg, series]


def _analyze(frame: pd.DataFrame, *, as_of: str = "2026-01-13", stale_days: int = 14, min_rows: int = 2):
    return analyze(
        frame,
        as_of=date.fromisoformat(as_of),
        stale_days=stale_days,
        min_rows_per_week=min_rows,
    )


# --------------------------------------------------------------------- week labels


def test_parse_week_full_and_compact_labels():
    assert parse_week("2026-10-26 ~ 2026-11-01") == (
        pd.Timestamp("2026-10-26"),
        pd.Timestamp("2026-11-01"),
    )
    assert parse_week("2026-10-06～10-12") == (
        pd.Timestamp("2026-10-06"),
        pd.Timestamp("2026-10-12"),
    )


def test_parse_week_infers_year_and_handles_rollover():
    start, end = parse_week("2025-12-29～01-04")
    assert start == pd.Timestamp("2025-12-29")
    assert end == pd.Timestamp("2026-01-04")


def test_parse_week_single_date_and_invalid():
    assert parse_week("2026-03-02") == (pd.Timestamp("2026-03-02"), pd.Timestamp("2026-03-08"))
    assert parse_week("第二周") is None
    assert parse_week(None) is None


# ------------------------------------------------------------------------- analysis


def test_thousands_separator_and_clean_week_has_no_issues():
    frame = _frame(
        [
            _row("2026-01-05～01-11", "竞品A", "1,234", 1, 3),
            _row("2026-01-05～01-11", "竞品B", "980", 2, 1),
            _row("2026-01-12 ~ 2026-01-18", "竞品A", "1,100", 2, 2),
            _row("2026-01-12 ~ 2026-01-18", "竞品B", "1,050", 1, 1),
        ]
    )
    report = _analyze(frame)
    assert report["errors"] == []
    assert report["status"] == "success"
    stats = report["result"]["series"][0]
    assert stats["weeks"] == 2 and stats["max_pk"] == 1234
    assert report["result"]["checks"]["duplicate_conflicts"] == 0


def test_conflicting_duplicate_key_is_error():
    frame = _frame(
        [
            _row("2026-01-05～01-11", "竞品A", "1,475", 1, 12),
            _row("2026-01-05～01-11", "竞品A", "485", 1, 10),
            _row("2026-01-05～01-11", "竞品B", "900", 2, 2),
        ]
    )
    report = _analyze(frame)
    assert report["status"] == "error"
    assert report["result"]["checks"]["duplicate_conflicts"] == 1
    assert any("数值冲突" in e for e in report["errors"])
    assert report["result"]["duplicates"][0]["车系"] == "竞品A"


def test_identical_duplicate_is_warning_only():
    frame = _frame(
        [
            _row("2026-01-05～01-11", "竞品A", "900", 1, 2),
            _row("2026-01-05～01-11", "竞品A", "900", 1, 2),
            _row("2026-01-05～01-11", "竞品B", "700", 2, 1),
        ]
    )
    report = _analyze(frame)
    assert report["errors"] == []
    assert report["result"]["checks"]["duplicate_identical"] == 1
    assert any("完全重复行" in w for w in report["warnings"])


def test_missing_week_is_listed():
    frame = _frame(
        [
            _row("2026-01-05～01-11", "竞品A", "900", 1, 2),
            _row("2026-01-12～01-18", "竞品A", "910", 1, 2),
            _row("2026-01-26～02-01", "竞品A", "920", 1, 2),
        ]
    )
    report = _analyze(frame)
    gap = report["result"]["missing_weeks"][0]
    assert gap["count"] == 1
    assert gap["missing"] == ["2026-01-19"]


def test_irregular_eight_day_boundary_is_not_a_gap():
    frame = _frame(
        [
            _row("2026-02-16~02-22", "竞品A", "900", 1, 2),
            _row("2026-02-22~03-01", "竞品A", "910", 1, 2),
            _row("2026-03-02~03-08", "竞品A", "920", 1, 2),
        ]
    )
    report = _analyze(frame)
    assert report["result"]["checks"]["missing_weeks"] == 0
    assert any("长度不是 6 天" in w for w in report["warnings"])


def test_staleness_threshold():
    frame = _frame(
        [
            _row("2026-10-26 ~ 2026-11-01", "竞品A", "900", 1, 2),
            _row("2026-10-26 ~ 2026-11-01", "竞品B", "800", 2, 1),
        ]
    )
    stale = _analyze(frame, as_of="2026-12-11")
    assert stale["result"]["is_stale"] is True
    assert stale["result"]["stale_days"] == 40
    assert any("数据陈旧" in w for w in stale["warnings"])

    fresh = _analyze(frame, as_of="2026-11-10")
    assert fresh["result"]["is_stale"] is False
    assert not any("数据陈旧" in w for w in fresh["warnings"])


def test_rank_below_one_is_error():
    frame = _frame([_row("2026-01-05～01-11", "竞品A", "900", 0, 2)])
    report = _analyze(frame)
    assert any("PK正向排名 < 1" in e for e in report["errors"])


# ----------------------------------------------------------------------------- CLI


def _write_csv(path: Path, rows: list[list[object]]) -> Path:
    _frame(rows).to_csv(path, index=False, encoding="utf-8-sig")
    return path


def test_cli_json_success(tmp_path: Path, capsys: pytest.CaptureFixture[str]):
    csv_path = _write_csv(
        tmp_path / "pk.csv",
        [
            _row("2026-01-05～01-11", "竞品A", "1,200", 1, 2),
            _row("2026-01-05～01-11", "竞品B", "900", 2, 1),
        ],
    )
    code = main(["--csv", str(csv_path), "--as-of", "2026-01-13", "--min-rows-per-week", "2", "--format", "json"])
    payload = json.loads(capsys.readouterr().out)
    assert code == 0
    assert payload["status"] in {"success", "partial_success"}
    assert payload["result"]["rows_checked"] == 2
    assert payload["scope"]["registry_key"] == "正反向对比"


def test_cli_missing_file_returns_two(tmp_path: Path):
    assert main(["--csv", str(tmp_path / "absent.csv")]) == 2


def test_cli_strict_turns_warning_into_failure(tmp_path: Path):
    csv_path = _write_csv(
        tmp_path / "pk.csv",
        [
            _row("2026-10-26 ~ 2026-11-01", "竞品A", "900", 1, 2),
            _row("2026-10-26 ~ 2026-11-01", "竞品B", "800", 2, 1),
        ],
    )
    args = ["--csv", str(csv_path), "--as-of", "2026-12-11", "--min-rows-per-week", "2"]
    assert main(args) == 0
    assert main([*args, "--strict"]) == 1


# ------------------------------------------------------------- registry / data path


def test_data_path_registration_points_into_dataset():
    from utils.paths import resolve_data_path

    resolved = resolve_data_path("正反向对比")
    assert resolved is not None, "data_path.md 未登记「正反向对比」"
    assert resolved == _REPO / "data/production" / "competition_pk_weekly.csv"


def _load_registry():
    path = _REPO / "data/contracts/dataset_registry.py"
    spec = importlib.util.spec_from_file_location("test_pk_registry", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules["test_pk_registry"] = module
    spec.loader.exec_module(module)
    return module


def test_registry_entry_is_manual_and_columns_exist():
    registry = _load_registry()
    spec = registry.DATASETS_BY_KEY["competition_pk_weekly"]
    assert spec.step_id == "manual", "竞争 PK 无自动刷新入口，应为 manual，避免被 data-refresh 当作待更新"
    assert spec.path.name == "competition_pk_weekly.csv"
    if not spec.path.exists():
        pytest.skip("数据文件不在本地（Git 忽略），仅校验登记")
    header = list(pd.read_csv(spec.path, encoding="utf-8-sig", nrows=1).columns)
    missing = [c for c in spec.key_fields if c not in header]
    assert missing == [], f"registry key_fields 与 CSV 表头不一致: {missing}"
    assert set(spec.date_columns) <= set(header)


def test_registry_week_column_resolves_to_date():
    registry = _load_registry()
    if not (_REPO / "data/production" / "competition_pk_weekly.csv").exists():
        pytest.skip("数据文件不在本地")
    parsed = registry._parse_dates(pd.Series(["2026-10-26 ~ 2026-11-01", "2026-10-06～10-12"]))
    assert parsed.notna().all()
    assert parsed.max() == pd.Timestamp("2026-10-26")
