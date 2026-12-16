"""Run from mashang-service root. Read-only integration checks on the local snapshot."""
import json
import subprocess
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from operators.series_group_logic import apply_series_group_logic


def metrics(script, *args):
    result = subprocess.run(
        [sys.executable, "-m", "apps.cli.orders." + script, *args,
         "--series", "LS8", "--format", "json"],
        check=True, capture_output=True, text=True,
    )
    payload = json.loads(result.stdout)
    assert payload["status"] == "success" and not payload.get("errors"), payload.get("errors")
    return payload["result"]["metrics"]


def main():
    day = "2026-12-13"
    data = pd.read_parquet("data/production/order_data.parquet")
    assert data.lock_time.max() >= pd.Timestamp("2026-12-14"), "Snapshot too early"
    rules = json.loads(Path("knowledge/rules/business_definition.json").read_text())
    locks = data[data.lock_time.between(day, "2026-12-14", inclusive="left")].copy()
    assert len(locks) == locks.order_number.nunique(), "Audit missing or duplicate order IDs"
    classified = apply_series_group_logic(locks, rules)
    generation = classified[classified.series_group_logic == "LS8"]
    series = classified[classified.series == "LS8"]
    assert 0 < len(generation) < len(series), "Need a mixed-generation example"
    daily = metrics("daily_lock_count", "--date", day)
    assert daily["total_lock_count"] == len(generation)
    for dimension, field in (("city", "license_city"),
                          ("model", "product_name")):
        distribution = metrics("lock_distribution", dimension, "--date", day)
        assert distribution["total_lock_count"] == series[field].notna().sum()
    funnel = metrics("presale_intention_funnel", "--as-of", day)
    assert 0 <= funnel["LS8_lock_total"] <= funnel["LS8_cohort_total"]
    created = data[(data.series == "LS8") &
                   data.order_create_date.between(day, "2026-12-14", inclusive="left")]
    print(day, "LS8 全车系新增", created.order_number.count(),
          "全车系锁单", len(series), "代际锁单", len(generation))


if __name__ == "__main__":
    main()
