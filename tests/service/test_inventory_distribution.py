import pandas as pd
import pytest

from operators.dealer_unsold_inventory import TIME_COLS
from operators.dealer_unsold_inventory import compute as compute_dealer_inventory
from operators.inventory_state import compute_inventory_snapshot
from operators.inventory_distribution import (
    INVALID_LABEL,
    MISSING_LABEL,
    classify_model_code,
    run_inventory_distribution,
)
from operators.vin_as_time import TRANSLIT, WEIGHTS


def _vin(series_code: str, serial: int) -> str:
    """Construct a checksum-valid synthetic LSJ VIN for one series."""
    chars = list("LSJ" + series_code + "4090TS" + f"{serial:06d}")
    assert len(chars) == 17
    total = sum(TRANSLIT[char] * WEIGHTS[i] for i, char in enumerate(chars) if i != 8)
    remainder = total % 11
    chars[8] = "X" if remainder == 10 else str(remainder)
    return "".join(chars)


def _row(
    serial: int,
    series_code: str,
    model_code,
    *,
    arrival="2026-01-01 10:00:00",
    out=None,
    bloc_name="上海测试",
):
    row = {
        "vin": _vin(series_code, serial),
        "Model_Code": model_code,
        "is_retailed": "N",
        "bloc_name": bloc_name,
    }
    for column in TIME_COLS:
        row[column] = pd.NaT
    if arrival is not None:
        row["real_in_dc_time"] = pd.Timestamp(arrival)
    if out is not None:
        row["out_delivery_center_time"] = pd.Timestamp(out)
    return row


def _inputs():
    """9 VINs: 5 core; 7 dc; 6 domestic_dc; 2 invoice-excluded, 1 overseas.

    row 6 (serial 6) deliberately has a blank Model_Code but a VIN that maps
    to LS9 — it must not be filled from VIN by default.
    """
    inventory = pd.DataFrame(
        [
            _row(1, "EH", "LS9-M1-52AWD-Ultra-Steer"),
            _row(2, "EH", "LS9-M0-52AWD-Ultra"),
            _row(3, "WR", "LS6-M3-76RWD-Max", bloc_name="上汽国际"),
            _row(4, "WR", "LS6-M3-76RWD-Max", out="2026-01-10 10:00:00"),
            _row(5, "EH", "LS9-M1-66AWD-Ultra", arrival=None),
            _row(6, "EH", None),
            _row(7, "E3", "DEL"),
            _row(8, "WL", "LS6-M0-All"),
            _row(9, "EH", "LS9-M1-52AWD-Ultra"),
        ]
    )
    orders = pd.DataFrame(
        {
            "vin": [inventory.loc[1, "vin"]],
            "invoice_upload_time": [pd.Timestamp("2026-02-01")],
            "owner_identity_no": [None],
        }
    )
    return inventory, orders


def _check(mapping: dict, name: str) -> dict:
    return next(row for row in mapping["quality_rows"] if row["check"] == name)


def test_scopes_reuse_canonical_inventory_definitions_and_dedupe_by_vin():
    inventory, orders = _inputs()

    expected = {"all": 9, "dc": 7, "domestic_dc": 6, "core": 5}
    for scope, total in expected.items():
        result = run_inventory_distribution(inventory, scope=scope, orders=orders)
        assert result["error"] is None
        assert result["summary"]["total"] == total
        assert result["summary"]["scope_total"] == total
        assert result["summary"]["scope"] == scope
        assert result["summary"]["data_asof"] == "2026-01-10"

    duplicated = pd.concat([inventory, inventory.iloc[[0]]], ignore_index=True)
    result = run_inventory_distribution(duplicated, scope="core", orders=orders)
    assert result["error"] is None
    assert result["summary"]["total"] == 5
    assert result["summary"]["input_rows"] == 10
    assert result["summary"]["duplicate_vin_rows_removed"] == 1
    assert _check(result, "duplicate_vin_rows_removed")["count"] == 1


def test_as_of_uses_end_of_day_snapshot_without_changing_all_scope():
    inventory, orders = _inputs()

    # 1-5: B's invoice (2-1) and D's departure (1-10) are both still in future.
    first = run_inventory_distribution(inventory, scope="core", orders=orders, as_of="2026-01-05")
    assert first["summary"]["total"] == 7
    assert first["summary"]["as_of"] == "2026-01-05"
    assert first["summary"]["data_asof"] == "2026-01-05"
    # 1-15: D has departed; B's invoice is still after the cutoff.
    assert (
        run_inventory_distribution(inventory, scope="core", orders=orders, as_of="2026-01-15")[
            "summary"
        ]["total"]
        == 6
    )
    # 2-5: B has also been invoiced.
    assert (
        run_inventory_distribution(inventory, scope="core", orders=orders, as_of="2026-02-05")[
            "summary"
        ]["total"]
        == 5
    )
    assert (
        run_inventory_distribution(inventory, scope="all", orders=orders, as_of="2026-01-05")[
            "summary"
        ]["total"]
        == 9
    )

    # Compare the replay against the existing canonical snapshot reconstruction.
    for day in ("2026-01-05", "2026-01-15", "2026-02-05"):
        actual = run_inventory_distribution(inventory, scope="core", orders=orders, as_of=day)[
            "summary"
        ]["total"]
        expected = compute_inventory_snapshot(inventory.copy(), orders, pd.Timestamp(day), None)[
            "total"
        ]
        assert actual == expected

    # Future delivery-date-like data must not influence the replay.
    orders_with_future = orders.assign(delivery_date=pd.Timestamp("2026-12-31"))
    assert (
        run_inventory_distribution(
            inventory, scope="core", orders=orders_with_future, as_of="2026-01-05"
        )["summary"]["total"]
        == 7
    )


def test_model_filter_is_strictly_based_on_model_code_not_vin_and_project_filter_works():
    inventory, orders = _inputs()

    result = run_inventory_distribution(inventory, scope="core", model="LS9", orders=orders)
    assert result["summary"]["total"] == 2  # blank-code VIN LS9 record is not backfilled
    assert result["summary"]["scope_total"] == 5
    assert result["model_rows"] == [{"count": 2, "share": 1.0, "model": "LS9"}]

    result = run_inventory_distribution(inventory, scope="core", project="LS9-M1", orders=orders)
    assert result["summary"]["total"] == 2
    assert [row["project"] for row in result["project_rows"]] == ["LS9-M1"]

    result = run_inventory_distribution(
        inventory, scope="core", model="LS9", project="LS9-M1", orders=orders
    )
    assert result["summary"]["total"] == 2
    assert sum(row["count"] for row in result["model_code_rows"]) == 2


def test_model_code_components_and_special_encodings_are_exposed_not_guessed():
    parsed = classify_model_code("LS9-M1-52AWD-Ultra-Steer")
    assert parsed["model"] == "LS9"
    assert parsed["project"] == "LS9-M1"
    assert parsed["powertrain"] == "52AWD"
    assert parsed["trim"] == "Ultra"
    assert parsed["suffix"] == "Steer"
    assert parsed["status"] == "ok"

    split = classify_model_code("LS6-X3-100-AWD")
    assert split["powertrain"] == "100AWD"
    assert split["powertrain_normalized"] is True

    no_power = classify_model_code("LS9-M0-66Ultra-Hyper")
    assert no_power["powertrain"] is None
    assert no_power["trim"] == "66Ultra"
    assert no_power["status"] == "partial"
    assert "missing_powertrain" in no_power["issues"]

    old_ls7 = classify_model_code("LS7-AWD-Elite")
    assert old_ls7["project"] is None
    assert old_ls7["powertrain"] == "AWD"
    assert old_ls7["trim"] == "Elite"
    assert "missing_project" in old_ls7["issues"]

    assert classify_model_code("COM")["status"] == "invalid"
    assert classify_model_code("DEL")["model"] is None
    assert classify_model_code(None)["status"] == "missing"
    assert classify_model_code("LS6-M0-All")["powertrain"] is None


def test_model_rows_keep_missing_and_invalid_codes_in_the_denominator_and_group_by_combines():
    inventory, orders = _inputs()

    result = run_inventory_distribution(
        inventory, scope="core", group_by=["model", "trim"], orders=orders
    )
    assert result["summary"]["total"] == 5
    assert sum(row["count"] for row in result["group_rows"]) == 5
    assert sum(row["share"] for row in result["group_rows"]) == pytest.approx(1.0, abs=0.01)
    combo = {(row["model"], row["trim"]): row["count"] for row in result["group_rows"]}
    assert combo[("LS9", "Ultra")] == 2
    assert combo[("LS6", "All")] == 1

    by_model = {row["model"]: row["count"] for row in result["model_rows"]}
    assert by_model == {INVALID_LABEL: 1, MISSING_LABEL: 1, "LS6": 1, "LS9": 2}
    assert sum(by_model.values()) == result["summary"]["total"]
    assert {row["model_code"] for row in result["model_code_rows"]} == {
        "DEL",
        "LS6-M0-All",
        "LS9-M1-52AWD-Ultra",
        "LS9-M1-52AWD-Ultra-Steer",
        MISSING_LABEL,
    }

    trimmed = run_inventory_distribution(inventory, scope="core", group_by="trim", orders=orders)
    assert sum(row["count"] for row in trimmed["group_rows"]) == 5


def test_quality_rows_report_missing_invalid_coverage_and_vin_cross_check():
    inventory, orders = _inputs()
    result = run_inventory_distribution(inventory, scope="core", orders=orders)

    assert _check(result, "model_code_missing")["count"] == 1
    assert _check(result, "model_code_invalid")["count"] == 1
    assert _check(result, "model_code_partial")["count"] == 1
    assert _check(result, "coverage_model")["count"] == 3
    assert _check(result, "coverage_model")["share"] == 0.6
    assert _check(result, "coverage_powertrain")["count"] == 2
    assert _check(result, "coverage_model_code")["count"] == 4

    assert _check(result, "vin_series_match")["count"] == 2
    assert _check(result, "vin_series_mismatch")["count"] == 1
    assert _check(result, "vin_series_mismatch")["total"] == 3
    assert _check(result, "model_code_unavailable_for_vin_check")["count"] == 2
    details = _check(result, "vin_series_mismatch")["detail"]
    assert details["examples"][0]["model_code"] == "LS6-M0-All"


def test_core_requires_invoice_data_and_accepts_precomputed_inventory():
    inventory, orders = _inputs()

    raw = run_inventory_distribution(inventory, scope="core")
    assert raw["error"] == "invoice_data_required"
    # DC-only scopes do not need invoice information.
    assert run_inventory_distribution(inventory, scope="dc")["summary"]["total"] == 7

    precomputed = compute_dealer_inventory(inventory.copy(), orders)
    result = run_inventory_distribution(precomputed, scope="core")
    assert result["error"] is None
    assert result["summary"]["total"] == 5


def test_vehicle_weighted_coverage_and_vin_conflict_exception_list_do_not_autocorrect():
    inventory, orders = _inputs()
    result = run_inventory_distribution(inventory, scope="core", orders=orders)

    coverage = result["summary"]["classification_coverage"]
    assert coverage["weighting"] == "vehicle_count"
    assert coverage["total_vehicles"] == 5
    assert coverage["dimensions"]["model"] == {
        "covered": 3,
        "total": 5,
        "share": 0.6,
    }
    assert coverage["dimensions"]["model+project+powertrain"]["share"] == 0.4
    # Code-level counts are not sample-weighting: 4 codes, 2 fully parsed.
    assert coverage["unique_model_code_counts"]["total"] == 4
    assert coverage["unique_model_code_counts"]["fully_parsed"] == 2
    assert coverage["unique_model_code_counts"]["fully_parsed_share"] == 0.5
    assert coverage["unique_model_code_counts"]["vehicle_weighted_fully_parsed_share"] == 0.4

    exceptions = result["exception_rows"]
    assert len(exceptions) == 1
    assert exceptions[0]["model_code"] == "LS6-M0-All"
    assert exceptions[0]["model_from_model_code"] == "LS6"
    assert exceptions[0]["model_from_vin"] == "LS7"
    assert exceptions[0]["exception_type"] == "vin_series_mismatch"
    assert exceptions[0]["resolution"] == "kept_model_code_not_auto_corrected"
    # The conflicting row stays in the Model_Code-derived LS6 bucket.
    counts = {row["model"]: row["count"] for row in result["model_rows"]}
    assert counts["LS6"] == 1
    assert "LS7" not in counts


def test_invalid_arguments_and_missing_fields_return_contract_errors():
    inventory, orders = _inputs()
    assert (
        run_inventory_distribution(inventory, scope="bogus", orders=orders)["error"]
        == "invalid_scope"
    )
    assert (
        run_inventory_distribution(inventory, scope="core", group_by="bogus", orders=orders)[
            "error"
        ]
        == "invalid_group_by"
    )
    assert (
        run_inventory_distribution(inventory, scope="core", as_of="not-a-date", orders=orders)[
            "error"
        ]
        == "invalid_as_of"
    )
    assert (
        run_inventory_distribution(
            inventory.drop(columns=["Model_Code"]), scope="core", orders=orders
        )["error"]
        == "missing_inventory_fields"
    )
    assert (
        run_inventory_distribution(inventory.iloc[0:0], scope="core")["error"]
        == "no_inventory_data"
    )


def test_inventory_distribution_is_discoverable_as_direct_call():
    import json
    from pathlib import Path

    from operators.registry import get_operator_catalog_md, get_registered_operator_callables

    root = Path(__file__).resolve().parents[2]
    registry = json.loads((root / "operators/registry.json").read_text(encoding="utf-8"))
    catalog = json.loads((root / "operators/operator_catalog.json").read_text(encoding="utf-8"))
    call = "operators.inventory_distribution.run_inventory_distribution"
    assert registry["operators"]["inventory_distribution"]["callable"] == call
    assert get_registered_operator_callables()["inventory_distribution"] == call
    entry = next(row for row in catalog if row.get("callable") == call)
    assert "库存分布" in entry["title"]
    assert "Model_Code" in entry["summary"]
    assert call in get_operator_catalog_md()
