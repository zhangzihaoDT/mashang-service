import csv
from collections import Counter

import pandas as pd
import pytest

from dataset.updater import update_regional_registration as updater
from workspace.utility_scripts import match_regional_registration as matching


def write_source(path, *entries):
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(updater.FIELDS)
        for month, brand, model, fuel, count in entries:
            writer.writerow(["A", brand, month, fuel, "新能源", "", model, "SUV", count])


def tipmix(*rows):
    return pd.DataFrame(rows, columns=["date_month", "brand", "model", "sub_model", "fuel_type", "sales"])


def test_monthly_publish_keeps_months_outside_the_export_and_rejects_a_bad_export(tmp_path):
    source = tmp_path / "export.csv"
    raw_dir = tmp_path / "raw"
    write_source(source, ("2026年9月", "甲", "X", "BEV", "1,200"), ("2026年10月", "甲", "X", "BEV", "5"))
    assert updater.publish_months(source, raw_dir) == {"2026-09": 1, "2026-10": 1}
    old_month = (raw_dir / "2026-09.csv").read_bytes()

    write_source(source, ("2026年10月", "甲", "X", "BEV", "6"), ("2026年11月", "甲", "X", "BEV", "7"))
    assert updater.publish_months(source, raw_dir, "2026-10") == {"2026-10": 1}
    assert (raw_dir / "2026-09.csv").read_bytes() == old_month
    assert not (raw_dir / "2026-11.csv").exists()
    current_month = (raw_dir / "2026-10.csv").read_bytes()

    write_source(source, ("2026年10月", "甲", "X", "BEV", "10"), ("2026年11月", "甲", "X", "BEV", "-7"))
    with pytest.raises(ValueError, match="非负整数"):
        updater.publish_months(source, raw_dir)
    assert (raw_dir / "2026-10.csv").read_bytes() == current_month


def test_matches_aliases_and_aggregates_at_brand_and_model_grain():
    table = tipmix(
        ("2026-10-01", "甲", "X", "X EV", "纯电动", 70),
        ("2026-10-01", "甲", "X", "X REV", "增程型电动", 25),
        ("2026-10-01", "乙", "X", "X", "纯电动", 11),
        ("2026-09-01", "丙", "Z", "Z", "纯电动", 5),
    )
    alias = matching.Reference("alias", {("甲", "x")}, review_month="2026-10")
    models = matching.month_models(table, "2026-10")
    matcher = matching.MonthMatcher(models, {("甲", "新能源x"): alias})
    rows = matcher.execute({
        ("甲", "新能源X"): Counter(BEV=70), ("甲", "X REV"): Counter(EREV=25),
        ("乙", "X"): Counter(BEV=11), ("丙", "Z"): Counter(BEV=5),
    }, "2026-10")
    by_name = {row["regional_model"]: row for row in rows}
    assert by_name["新能源X"]["method"] == "reviewed_alias"
    assert by_name["X REV"]["method"] == "brand_sub_model"
    assert by_name["X REV"]["match_type"] == "many_to_one"
    assert by_name["X"]["tipmix_brand"] == "乙"
    assert by_name["X"]["match_type"] == "one_to_one"
    assert by_name["Z"]["status"] == "no_candidate"
    assert matching.summarize(rows)["unmatched_rate"] == pytest.approx(5 / 111)


def test_inference_requires_volume_evidence_and_review_registry_overrides_exact():
    table = tipmix(
        ("2026-10-01", "甲牌", "X1", "X1", "纯电动", 410),
        ("2026-10-01", "甲牌", "X2", "X2", "汽油", 80),
    )
    models = matching.month_models(table, "2026-10")
    held = matching.Reference("review", {("甲牌", "x1")}, review_month="2026-10")
    matcher = matching.MonthMatcher(models, {("甲牌", "x1"): held})
    assert matcher.match(("甲牌", "x1"), Counter(BEV=410))[0] == "needs_review"
    assert matcher.match(("甲牌", "甲牌x1"), Counter(BEV=400))[:2] == ("matched", "brand_prefix")
    assert matcher.match(("甲牌", "甲牌x1"), Counter(PHEV=410))[0] == "needs_review"
    assert matcher.match(("甲牌", "甲牌x2"), Counter(Gasoline=11))[0] == "needs_review"


def test_run_produces_match_detail_for_missing_tipmix_month(tmp_path, monkeypatch):
    source = tmp_path / "export.csv"
    aliases = tmp_path / "aliases.csv"
    output = tmp_path / "matches.csv"
    write_source(source, ("2026年11月", "甲", "X", "BEV", "9"))
    aliases.write_text(
        "regional_brand,regional_model,tipmix_brand,tipmix_model,mode,review_month,evidence\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(matching, "load_tp_and_mix_ways_table",
                        lambda table: tipmix(("2026-10-01", "甲", "X", "X", "纯电动", 7)))
    result = matching.run("2026-11", source, aliases, output)
    assert result["status"] == "partial_success"
    assert result["result"]["metrics"]["unmatched_sales"] == 9
    with output.open(encoding="utf-8-sig", newline="") as stream:
        assert next(csv.DictReader(stream))["status"] == "tipmix_month_missing"
