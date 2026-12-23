import json
import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest

from jobs.adapter import load_jobs
from jobs.inventory_distribution import (
    build_inventory_distribution_contract,
    parse_request,
)
from operators.dealer_unsold_inventory import TIME_COLS
from operators.vin_as_time import TRANSLIT, WEIGHTS


def _vin(series_code: str, serial: int) -> str:
    chars = list("LSJ" + series_code + "4090TS" + f"{serial:06d}")
    total = sum(TRANSLIT[char] * WEIGHTS[i] for i, char in enumerate(chars) if i != 8)
    remainder = total % 11
    chars[8] = "X" if remainder == 10 else str(remainder)
    return "".join(chars)


def _frames():
    rows = []
    for serial, series, model_code in (
        (1, "EH", "LS9-M1-52AWD-Ultra-Steer"),
        (2, "EH", "LS9-M0-52AWD-Ultra"),
        (3, "WR", "LS6-M3-76RWD-Max"),
    ):
        row = {
            "vin": _vin(series, serial),
            "Model_Code": model_code,
            "is_retailed": "N",
            "bloc_name": "上海测试",
        }
        for column in TIME_COLS:
            row[column] = pd.NaT
        row["real_in_dc_time"] = pd.Timestamp("2026-01-01 10:00:00")
        rows.append(row)
    inventory = pd.DataFrame(rows)
    orders = pd.DataFrame(
        {
            "vin": [inventory.loc[1, "vin"]],
            "invoice_upload_time": [pd.Timestamp("2026-02-01")],
            "owner_identity_no": [None],
        }
    )
    return inventory, orders


def test_business_job_contract_runs_operator_and_returns_result_contract():
    inventory, orders = _frames()
    contract = build_inventory_distribution_contract(
        {"scope": "core", "model": "LS9", "group_by": "model_code"},
        inventory=inventory,
        orders=orders,
    )
    assert contract["status"] == "success"
    assert contract["scope"]["filters"]["scope"] == "core"
    assert contract["scope"]["filters"]["group_by"] == ["model_code"]
    assert contract["result"]["summary"]["total"] == 1
    assert contract["result"]["summary"]["scope_total"] == 2
    assert contract["result"]["model_code_rows"][0]["model_code"] == "LS9-M1-52AWD-Ultra-Steer"
    assert contract["result"]["exception_rows"] == []
    assert contract["followup_context"]["metric"] == "inventory_distribution"
    assert json.dumps(contract, ensure_ascii=False)


def test_business_job_rejects_unknown_request_fields_and_operator_errors():
    inventory, orders = _frames()
    bad = build_inventory_distribution_contract({"bogus": 1}, inventory=inventory, orders=orders)
    assert bad["status"] == "error"
    wrong_scope = build_inventory_distribution_contract(
        {"scope": "bogus"}, inventory=inventory, orders=orders
    )
    assert wrong_scope["status"] == "error"


def test_parse_request_defaults_and_rejects_non_objects():
    assert parse_request(None) == {}
    assert parse_request("") == {}
    assert parse_request('{"scope": "core"}') == {"scope": "core"}
    with pytest.raises(ValueError):
        parse_request("[1, 2]")
    with pytest.raises(ValueError):
        parse_request("{not json")


def test_job_config_is_registered_read_only_and_describable():
    cfg = load_jobs()["inventory_distribution"]
    assert cfg["side_effect"] == "read-only"
    assert cfg["params"]["request"]["default"] == "{}"
    assert "jobs.inventory_distribution" in cfg["argv_template"]

    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "jobs.cli",
            "--describe",
            "inventory_distribution",
            "--format",
            "json",
        ],
        cwd=Path(__file__).resolve().parents[2],
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 0, result.stderr
    described = json.loads(result.stdout)
    assert described["side_effect"] == "read-only"
    assert described["category"] == "库存分析"
    assert "scope" in described["input_contract"]
