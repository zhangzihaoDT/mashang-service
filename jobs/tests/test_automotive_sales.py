"""Exercise the published Service Job IDs using the query engine's synthetic local asset."""

import json
import runpy
import shutil
from pathlib import Path
from unittest.mock import patch

import pytest

from jobs import adapter
from jobs.adapter import load_jobs, run_job

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "operators/market"
MONTH = "2026-10"
REQUESTS = {
    "market_overview": {"month": MONTH},
    "brand_sales": {"month": MONTH, "brand": "sample"},
    "brand_breakdown": {"month": MONTH, "brand": "小鹏汽车"},
    "model_sales": {"month": MONTH, "model": "P7"},
    "model_energy_sales": {"month": MONTH, "model": "P7", "energy": "BEV"},
    "model_ranking": {"month": MONTH, "limit": 1},
    "brand_ranking": {"month": MONTH, "limit": 1},
    "geo_sales": {"month": MONTH},
    "price_segment": {"month": MONTH},
    "product_segment": {"month": MONTH},
    "sales_trend": {"topic": "model", "start_month": MONTH, "end_month": MONTH},
    "dataset_status": {},
}


@pytest.fixture(scope="module")
def local_asset(tmp_path_factory):
    root = tmp_path_factory.mktemp("automotive-service")
    for source in (ROOT / "jobs/__init__.py", ROOT / "jobs/adapter.py", ROOT / "jobs/automotive_sales.py",
                   SCRIPTS / "automotive_query.py", ROOT / "data/loaders/market.py", ROOT / "data/contracts/query_catalog.json"):
        destination = root / source.relative_to(ROOT)
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, destination)
    fixture = runpy.run_path(str(SCRIPTS / "tests/test_automotive_query.py"))["AutomotiveQueryTests"]()
    fixture.write_local_fixture(root)
    with patch.object(adapter, "_PRJ_ROOT", root):
        yield


def test_catalog_registration():
    catalog = json.loads((ROOT / "data/contracts/query_catalog.json").read_text())
    assert set(REQUESTS) == set(catalog["queries"])
    assert {"auto-" + q.replace("_", "-") for q in REQUESTS} == {j for j in load_jobs() if j.startswith("auto-")}


@pytest.mark.parametrize("query", REQUESTS)
def test_registered_query(local_asset, query):
    job = "auto-" + query.replace("_", "-")
    result = run_job(job, {"request": json.dumps(REQUESTS[query])})
    assert result["status"] == "ok", result["error"]
    receipt = result["summary_json"]
    assert (receipt["job_id"], receipt["params"], receipt["status"]) == (job, REQUESTS[query], "success")
    assert receipt["scope"]["data_source"]["mode"] == "service-local"
    assert receipt["result"]["tables"][0]["rows"]


def test_missing_month(local_asset):
    params = {"brand": "小鹏汽车", "month": "2026-11"}
    receipt = run_job("auto-brand-breakdown", {"request": json.dumps(params)})["summary_json"]
    assert receipt["errors"][0]["code"] == "DATA_NOT_AVAILABLE"
    assert receipt["scope"]["time_window"]["data_coverage"]["end_month"].startswith("2026-10")


def test_input_cannot_select_data_source(local_asset):
    receipt = run_job("auto-dataset-status", {"request": '{"manifest":"/some/file"}'})["summary_json"]
    assert receipt["errors"][0]["code"] == "INVALID_PARAMS"


def test_brand_breakdown_split_by_is_exposed_through_job(local_asset):
    request = {"brand": "小鹏汽车", "month": MONTH, "split_by": "fuel_type"}
    receipt = run_job("auto-brand-breakdown", {"request": json.dumps(request)})["summary_json"]
    assert receipt["status"] == "success", receipt["error"]
    assert receipt["params"] == request
    rows = receipt["result"]["tables"][0]["rows"]
    assert sum(row["sales"] for row in rows) == 16
    assert {row["fuel_type"] for row in rows} == {"纯电动", "插电式混合动力"}


def test_brand_breakdown_split_by_conflict_is_invalid_params(local_asset):
    request = {"brand": "小鹏汽车", "month": MONTH, "split_by": "fuel_type", "dimension": "model"}
    receipt = run_job("auto-brand-breakdown", {"request": json.dumps(request)})["summary_json"]
    assert receipt["status"] == "error"
    assert receipt["errors"][0]["code"] == "INVALID_PARAMS"
