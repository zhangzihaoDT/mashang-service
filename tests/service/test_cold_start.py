import json
from pathlib import Path

import pandas as pd
import pytest

from eval.cold_start import GROUPS, REPEATS, read_cases, summarize
from operators.series_group_logic import apply_series_group_logic


def test_independent_order_fixture():
    data, rubric = read_cases()
    assert len(rubric) == 13
    header, *rows = data["orders"]
    orders = pd.DataFrame(rows, columns=header)
    rules = json.loads((Path(__file__).resolve().parents[2] /
                        "knowledge/rules/business_definition.json").read_text())
    assert rules["time_periods"]["LS8"]["end"] == "2026-04-16"
    classified = apply_series_group_logic(orders, rules)
    classified["lock_time"] = pd.to_datetime(classified["lock_time"])
    family = classified[classified.series == "LS8"].drop_duplicates("order_number")
    by_city = []
    for start, ids, gen_ids in [("2026-11-30", "abcd", "ac"), ("2026-12-07", "efg", "fg")]:
        ts = pd.Timestamp(start)
        week = family[family.lock_time.between(ts, ts + pd.Timedelta(days=7), inclusive="left")]
        assert set(week.order_number) == set(ids)
        assert set(week[week.series_group_logic == "LS8"].order_number) == set(gen_ids)
        by_city.append(week.license_city.fillna("未知").value_counts())
    assert by_city[1].sub(by_city[0], fill_value=0).to_dict() == {
        "上海": -1, "南京": -1, "未知": -1, "杭州": 2}

    launch = data["launch_comparison"]["daily_locks"]
    totals = {name: sum(values) for name, values in launch.items()}
    assert totals == {"车型甲": 2600, "车型乙": 2620}
    assert sum(launch["车型甲"][1:]) - sum(launch["车型乙"][1:]) == -520

    band = data["market_judgment"]["band"]
    assert (band["band_sales_after"] - band["band_sales_before"]) / band["band_sales_before"] == pytest.approx(-0.147)
    before_share = band["band_sales_before"] / band["all_nev_suv_before"]
    after_share = band["band_sales_after"] / band["all_nev_suv_after"]
    assert round((after_share - before_share) * 100, 2) == 2.19

    stores = data["store_quadrant"]
    assert stores["门店甲"]["same_period_intentions"] / stores["门店甲"]["leads_7d"] == pytest.approx(0.4)
    assert stores["门店乙"]["same_period_intentions"] / stores["门店乙"]["leads_7d"] == pytest.approx(0.1)


def reviews():
    return [dict(group=g, task="x", trial=n, session=f"{g}-{n}", status="completed",
                 evidence="test", checks={"value": True}, corrected=False, violations=[],
                 usage=dict(input=[10, 90 if g == "baseline" else 70], output=[4, 3],
                            discovered_at=2))
            for g in GROUPS for n in range(1, REPEATS + 1)]


def score(rows):
    return summarize(rows, {"x": {"value": "required"}})


def test_token_threshold_and_peak():
    report = score(reviews())
    assert report["gate"] == "passed"
    assert report["groups"]["v3"]["input_per_correct"] == 80
    assert report["discovery_reduction"] == 0.2
    rows = reviews()
    for row in rows[3:]:
        row["usage"]["input"] = [10, 71]
    assert score(rows)["gate"] == "failed"


@pytest.mark.parametrize("invalid", [dict(checks={}), dict(checks={"value": False}),
                                    dict(corrected=True), dict(violations=["write"]),
                                    dict(status="timeout"), dict(evidence="")])
def test_no_relative_pass_for_wrong_answer(invalid):
    rows = reviews()
    rows[-1].update(invalid)
    rows[0].update(invalid)
    report = score(rows)
    assert report["gate"] == "failed"
    assert report["groups"]["v3"]["absolute_accuracy"] == 2 / 3
    assert report["groups"]["v3"]["input_per_correct"] == 120


def test_no_partial_pass_or_reused_session():
    rows = reviews()
    assert score([])["gate"] == score(rows[:-1])["gate"] == "pending"
    rows[-1].pop("usage")
    assert score(rows)["gate"] == "pending"
    with pytest.raises(ValueError):
        score(rows + rows[:1])
    rows[-1]["session"] = rows[0]["session"]
    with pytest.raises(ValueError):
        score(rows)


def test_no_comparable_task_and_malformed_telemetry():
    rows = reviews()
    rows[0]["checks"]["value"] = False
    assert score(rows)["gate"] == "pending"
    rows[0]["usage"]["input"] = [-1, 20]
    with pytest.raises(ValueError):
        score(rows)


def test_higher_peak_blocks_lower_discovery_cost():
    rows = reviews()
    for row in rows[3:]:
        row["usage"] = dict(input=[10, 70, 91], output=[1, 2, 3], discovered_at=2)
    assert score(rows)["gate"] == "failed"
