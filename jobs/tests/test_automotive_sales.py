"""Exercise the published Service Job IDs using the query engine's synthetic handoff."""

import json
import os
import runpy
from pathlib import Path
from unittest.mock import patch

import pytest

from jobs.adapter import load_jobs, run_job

SCRIPTS = Path(__file__).resolve().parents[2] / ".opencode/skills/automotive-sales-query/scripts"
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
def handoff():
    fixture = runpy.run_path(str(SCRIPTS / "tests/test_automotive_query.py"))["AutomotiveQueryTests"]()
    fixture.setUp()
    try:
        with patch.dict(os.environ, MASHANG_AUTOMOTIVE_HANDOFF=str(fixture.root)):
            yield
    finally:
        fixture.tearDown()


def test_catalog_registration():
    catalog = json.loads((SCRIPTS / "query_catalog.json").read_text())
    assert set(REQUESTS) == set(catalog["queries"])
    assert {"auto-" + q.replace("_", "-") for q in REQUESTS} == {j for j in load_jobs() if j.startswith("auto-")}


@pytest.mark.parametrize("query", REQUESTS)
def test_registered_query(handoff, query):
    job = "auto-" + query.replace("_", "-")
    result = run_job(job, {"request": json.dumps(REQUESTS[query])})
    assert result["status"] == "ok", result["error"]
    receipt = result["summary_json"]
    assert (receipt["job_id"], receipt["params"], receipt["status"]) == (job, REQUESTS[query], "success")
    assert receipt["result"]["tables"][0]["rows"]


def test_missing_month(handoff):
    params = {"brand": "小鹏汽车", "month": "2026-11"}
    receipt = run_job("auto-brand-breakdown", {"request": json.dumps(params)})["summary_json"]
    assert receipt["errors"][0]["code"] == "DATA_NOT_AVAILABLE"
    assert receipt["scope"]["time_window"]["data_coverage"]["end_month"].startswith("2026-10")


def test_input_cannot_select_snapshot(handoff):
    receipt = run_job("auto-dataset-status", {"request": '{"manifest":"/some/file"}'})["summary_json"]
    assert receipt["errors"][0]["code"] == "INVALID_PARAMS"
