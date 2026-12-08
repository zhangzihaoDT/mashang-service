import base64
import csv
import hashlib
import json
from wsgiref.util import setup_testing_defaults

import pandas as pd
import pytest
from PIL import Image

from apps.market_monitor.backend import __main__ as cli
from apps.market_monitor.backend.snapshot import (
    APP,
    MIIT_FIELDS,
    MIIT_SOURCE_FIELDS,
    build_miit,
    build_miit_photo_bundle,
    envelope,
    import_miit_photo_bundle,
    import_snapshot,
    publish,
)
from apps.market_monitor.backend.static_site import build_static_site
from apps.market_monitor.backend.web import create_app
from workspace.research_scripts.market_report.generate_monthly_brief import (
    ReportData,
    build_brand_landscape,
    build_overall_market,
)


def pilot_record(batch, code="MODEL", *, name="测试车型", family="测试车系",
                 stage="confirmed", energy="纯电动",
                 detail_url="https://www.miit.gov.cn/notice"):
    return {
        "vehicle_record_id": f"{batch}:{code}",
        "vehicle_name": name,
        "model_code": code,
        "vehicle_family_name": family,
        "batch_no": batch,
        "stage": stage,
        "detail_url": detail_url,
        "energy_type": energy,
        "left_right_photo_id": "",
        "tipmix_cumulative_sales": "",
        "tipmix_latest_month_sales": "",
        "tipmix_sales_through_month": "",
    }


def write_pilot(path, records):
    with path.open("w", encoding="utf-8", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=MIIT_SOURCE_FIELDS)
        writer.writeheader()
        writer.writerows({key: record.get(key, "") for key in MIIT_SOURCE_FIELDS}
                         for record in records)


def write_matches(path, rows):
    fields = [
        "vehicle_id", "vehicle_name", "miit_brand", "miit_model_name", "miit_energy_type",
        "tipmix_expected_fuel_type", "match_status", "tipmix_cumulative_sales",
        "tipmix_latest_month_sales", "tipmix_sales_through_month",
    ]
    with path.open("w", encoding="utf-8", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def miit_snapshot(records):
    return {
        "schema_version": 1,
        "source": "miit",
        "refreshed_at": "2026-12-08T00:00:00+00:00",
        "upstream_updated_at": "2026-12-08T00:00:00+00:00",
        "record_count": len(records),
        "photo_count": sum(bool(row["left_right_photo_id"]) for row in records),
        "records": records,
    }


def test_pilot_csv_projects_all_records_and_validates_identity(tmp_path):
    path = tmp_path / "pilot_parameters.csv"
    photo_dir = tmp_path / "photos"
    photo_dir.mkdir()
    records = [
        pilot_record("410"),
        pilot_record("411", stage="proposed"),
        pilot_record("409", "TRUCK", name="方程豹 鲨鱼", family="方程豹 鲨鱼"),
    ]
    write_pilot(path, records)
    result = build_miit(path, photo_dir=photo_dir)
    assert result["record_count"] == 3
    assert {row["vehicle_record_id"] for row in result["records"]} == {
        "409:TRUCK", "410:MODEL", "411:MODEL",
    }
    assert {row["stage"] for row in result["records"]} == {"confirmed", "proposed"}
    assert set(result["records"][0]) == set(MIIT_FIELDS)

    write_pilot(path, [*records, records[0]])
    with pytest.raises(ValueError, match="身份不唯一"):
        build_miit(path, photo_dir=photo_dir)
    write_pilot(path, [dict(records[0], stage="invalid")])
    with pytest.raises(ValueError, match="阶段"):
        build_miit(path, photo_dir=photo_dir)


def test_pilot_projection_joins_exact_insurance_match_by_identity_and_energy(tmp_path):
    pilot_path = tmp_path / "pilot.csv"
    match_path = tmp_path / "matches.csv"
    photo_dir = tmp_path / "photos"
    photo_dir.mkdir()
    record = pilot_record("414", "MODEL", name="测试品牌 测试车型", family="测试车型", energy="纯电动")
    write_pilot(pilot_path, [record])
    write_matches(match_path, [{
        "vehicle_id": "V001", "vehicle_name": "测试车型", "miit_brand": "测试品牌",
        "miit_model_name": "测试车型", "miit_energy_type": "纯电动",
        "tipmix_expected_fuel_type": "纯电动", "match_status": "exact",
        "tipmix_cumulative_sales": "1200.0", "tipmix_latest_month_sales": "80.0",
        "tipmix_sales_through_month": "2026-10",
    }])
    result = build_miit(pilot_path, photo_dir=photo_dir, match_path=match_path)
    assert result["records"][0]["tipmix_cumulative_sales"] == "1200.0"
    assert result["records"][0]["tipmix_latest_month_sales"] == "80.0"
    assert result["records"][0]["tipmix_sales_through_month"] == "2026-10"

    write_matches(match_path, [{
        "vehicle_id": "V001", "vehicle_name": "测试车型", "miit_brand": "测试品牌",
        "miit_model_name": "测试车型", "miit_energy_type": "纯电动",
        "tipmix_expected_fuel_type": "纯电动", "match_status": "review",
        "tipmix_cumulative_sales": "1200.0", "tipmix_latest_month_sales": "80.0",
        "tipmix_sales_through_month": "2026-10",
    }])
    result = build_miit(pilot_path, photo_dir=photo_dir, match_path=match_path)
    assert result["records"][0]["tipmix_cumulative_sales"] == ""


def test_pilot_projection_does_not_fallback_to_vehicle_family_sales(tmp_path):
    pilot_path = tmp_path / "pilot.csv"
    match_path = tmp_path / "matches.csv"
    photo_dir = tmp_path / "photos"
    photo_dir.mkdir()
    record = pilot_record("414", "MODEL8", name="岚图 梦想家8", family="岚图 梦想家", energy="纯电动")
    write_pilot(pilot_path, [record])
    write_matches(match_path, [{
        "vehicle_id": "V001", "vehicle_name": "岚图 梦想家", "miit_brand": "岚图",
        "miit_model_name": "梦想家", "miit_energy_type": "纯电动",
        "tipmix_expected_fuel_type": "纯电动", "match_status": "exact",
        "tipmix_cumulative_sales": "23428.0", "tipmix_latest_month_sales": "516.0",
        "tipmix_sales_through_month": "2026-10",
    }])
    result = build_miit(pilot_path, photo_dir=photo_dir, match_path=match_path)
    assert result["records"][0]["tipmix_cumulative_sales"] == ""
    assert result["records"][0]["tipmix_latest_month_sales"] == ""
    assert result["records"][0]["tipmix_sales_through_month"] == ""


def test_webp_photo_assets_are_content_addressed_and_incremental(tmp_path):
    photo_dir = tmp_path / "source_photos"
    model_dir = photo_dir / "414_MODEL"
    model_dir.mkdir(parents=True)
    source_photo = model_dir / "左-右部照片.jpg"
    Image.new("RGB", (1800, 1000), (50, 110, 160)).save(source_photo, format="JPEG")

    csv_path = tmp_path / "pilot_parameters.csv"
    write_pilot(csv_path, [pilot_record("414", energy="插电式混合动力")])
    asset_dir = tmp_path / "photo_assets"
    snapshot = build_miit(csv_path, photo_dir=photo_dir, asset_dir=asset_dir)
    row = snapshot["records"][0]
    photo_id = row["left_right_photo_id"]
    thumbnail = asset_dir / f"{photo_id}.webp"
    assert snapshot["photo_count"] == 1
    assert len(photo_id) == 64
    assert thumbnail.is_file()
    with Image.open(thumbnail) as image:
        assert image.format == "WEBP"
        assert image.width <= 960 and image.height <= 600

    bundle = tmp_path / "miit-photos.tar"
    assert build_miit_photo_bundle(snapshot, asset_dir, bundle) == 1
    deployment_dir = tmp_path / "deployment"
    with bundle.open("rb") as stream:
        assert import_miit_photo_bundle(deployment_dir, stream) == 1
    with bundle.open("rb") as stream:
        assert import_miit_photo_bundle(deployment_dir, stream) == 0

    publish(deployment_dir, "miit", snapshot)
    app = create_app(deployment_dir, local=True)
    status, headers, content = request(app, f"/api/v1/miit/photos/{photo_id}")
    assert status == 200 and headers["Content-Type"] == "image/webp"
    assert content == thumbnail.read_bytes()

    assert build_miit_photo_bundle(snapshot, asset_dir, bundle, [photo_id]) == 0


def test_static_build_packages_same_snapshots_frontend_and_miit_records(tmp_path, monkeypatch):
    runtime = tmp_path / "runtime"
    runtime.mkdir()
    monkeypatch.setenv("MARKET_MONITOR_SNAPSHOT_DIR", str(runtime))
    insurance = {
        "schema_version": 1, "source": "insurance",
        "refreshed_at": "2026-12-08T00:00:00+00:00", "upstream_updated_at": None,
        "latest_month": "2026-10", "months": {"2026-10": {
            "metrics": {"total_sales": 10},
            "energy": [{"type": "纯电动", "sales": 10, "share_pct": 100}],
            "brands": [{"brand": "测试品牌", "sales": 10, "share_pct": 100}],
        }},
    }
    records = [pilot_record("414", "MODEL-1"), pilot_record("414", "MODEL-2")]
    publish(runtime, "insurance", insurance)
    publish(runtime, "miit", miit_snapshot(records))

    output = build_static_site(tmp_path / "static")

    assert (output / "index.html").read_text(encoding="utf-8").count('data-data-mode="static"') == 1
    static_html = (output / "index.html").read_text(encoding="utf-8")
    assert 'href="./app.css"' in static_html
    assert 'src="./app.js"' in static_html
    assert (output / "app.js").read_bytes() == (APP / "frontend/app.js").read_bytes()
    assert json.loads((output / "data/miit.json").read_text(encoding="utf-8"))["data"] == records
    assert json.loads((output / "data/status.json").read_text(encoding="utf-8"))["sources"]["miit"]["record_count"] == 2
    assert json.loads((output / "data/insurance/2026-10.json").read_text(encoding="utf-8"))["data"] == insurance["months"]["2026-10"]
    assert json.loads((output / "static-site-manifest.json").read_text(encoding="utf-8"))["source_summary"][0]["record_count"] == 2


def test_static_build_fails_closed_when_miit_snapshot_is_missing(tmp_path, monkeypatch):
    runtime = tmp_path / "runtime"
    runtime.mkdir()
    monkeypatch.setenv("MARKET_MONITOR_SNAPSHOT_DIR", str(runtime))
    publish(runtime, "insurance", {
        "schema_version": 1, "source": "insurance",
        "refreshed_at": "2026-12-08T00:00:00+00:00", "upstream_updated_at": None,
        "latest_month": "2026-10", "months": {"2026-10": {
            "metrics": {"total_sales": 10}, "energy": [{"type": "纯电动"}],
            "brands": [{"brand": "测试品牌"}],
        }},
    })

    with pytest.raises(ValueError, match="上险与 MIIT 快照都必须存在"):
        build_static_site(tmp_path / "static")
    assert not (tmp_path / "static").exists()


def test_reused_report_builders_handle_missing_comparison_baselines():
    energy = pd.DataFrame({
        "date_month": pd.to_datetime(["2026-01-01", "2026-01-01"]),
        "fuel_type_group": ["新能源", "燃油"],
        "fuel_type": ["纯电动", "汽油"],
        "sales": [100, 300],
        "weighted_tp": [200000, 100000],
    })
    brands = pd.DataFrame({
        "date_month": pd.to_datetime(["2025-12-01", "2026-01-01", "2026-01-01"]),
        "brand": ["A", "A", "B"],
        "sales": [100, 300, 100],
        "weighted_tp": [100000, 100000, 200000],
    })
    report = ReportData("2026-01", frames={"market_energy_monthly": energy, "brand_monthly": brands})

    overall = build_overall_market(report)
    assert overall["total_sales"] == 400
    assert overall["weighted_tp"] == 125000
    assert overall["nev_penetration"] == 25
    assert overall["mom_pct"] is None and overall["yoy_pct"] is None
    assert [row["mom_pct"] for row in overall["energy_breakdown"]] == [None, None]
    ranking = build_brand_landscape(report)["top20"]
    assert ranking[0]["mom_pct"] == 200
    assert pd.isna(ranking[1]["mom_pct"])


def request(app, path, authorization=None, method="GET"):
    environ = {}
    setup_testing_defaults(environ)
    environ.update(PATH_INFO=path, REQUEST_METHOD=method)
    if authorization is not None:
        environ["HTTP_AUTHORIZATION"] = authorization
    response = []

    def start_response(status, headers):
        response.extend([int(status.split()[0]), dict(headers)])

    data = b"".join(app(environ, start_response))
    return (*response, data)


def insurance_month(total):
    return {"metrics": {"total_sales": total}, "energy": [], "brands": []}


def test_api_keeps_insurance_monthly_and_serves_full_miit_pilot(tmp_path):
    publish(tmp_path, "insurance", envelope(
        "insurance", {"2026-07": insurance_month(42), "2026-09": insurance_month(53)}, None,
    ))
    records = [pilot_record("410"), pilot_record("409", "TRUCK", stage="proposed")]
    publish(tmp_path, "miit", miit_snapshot(records))
    app = create_app(tmp_path, local=True)
    status, _, content = request(app, "/api/v1/status")
    assert status == 200
    sources = json.loads(content)["sources"]
    assert sources["insurance"]["latest_month"] == "2026-09"
    assert sources["miit"]["record_count"] == 2
    assert "latest_month" not in sources["miit"]
    assert sources["insurance"]["cadence"] == "monthly"
    assert request(app, "/api/v1/insurance/2026-08")[0] == 404
    assert request(app, "/api/v1/miit/2026-09")[0] == 404
    assert request(app, f"/api/v1/miit/photos/{'0' * 64}")[0] == 404

    status, headers, content = request(app, "/api/v1/insurance/2026-09")
    assert status == 200 and headers["Cache-Control"] == "no-store"
    payload = json.loads(content)
    assert payload["data"]["metrics"]["total_sales"] == 53
    assert len(payload["trend"]) == 12
    assert payload["trend"][-3:] == [
        {"month": "2026-07", "total_sales": 42},
        {"month": "2026-08", "total_sales": None},
        {"month": "2026-09", "total_sales": 53},
    ]
    status, _, content = request(app, "/api/v1/miit")
    assert status == 200
    assert json.loads(content)["data"] == records
    (tmp_path / "miit.json").write_text("[]")
    assert request(app, "/api/v1/miit")[0] == 503
    assert request(app, "/api/v1/insurance/2026-09")[0] == 200


def test_deployment_auth_gates_web_and_api(tmp_path, monkeypatch):
    monkeypatch.delenv("MARKET_MONITOR_AUTH_FILE", raising=False)
    with pytest.raises(ValueError, match="MARKET_MONITOR_AUTH_FILE"):
        create_app(tmp_path)

    auth_file = tmp_path / "access.json"
    token = "example-test-token"
    auth_file.write_text(json.dumps({"reader": hashlib.sha256(token.encode()).hexdigest()}))
    monkeypatch.setenv("MARKET_MONITOR_AUTH_FILE", str(auth_file))
    app = create_app(tmp_path)
    for path in (
        "/", "/app.js", "/api/v1/status", "/api/v1/insurance/2026-10", "/api/v1/miit",
        f"/api/v1/miit/photos/{'0' * 64}",
    ):
        for invalid in (None, "Basic !!", "Basic cmVhZGVyOmJhZA=="):
            status, headers, body = request(app, path, invalid)
            assert status == 401 and headers["WWW-Authenticate"].startswith("Basic ")
            assert json.loads(body)["error"] == "authentication_required"

    credentials = "Basic " + base64.b64encode(f"reader:{token}".encode()).decode()
    assert request(app, "/", credentials)[0] == 200
    assert request(app, "/app.js", credentials, method="HEAD")[2] == b""
    assert request(app, "/api/v1/status", credentials, method="POST")[0] == 405
    assert request(app, "/api/v1/insurance/2026-10", credentials)[0] == 503
    assert request(app, "/api/v1/miit", credentials)[0] == 503


def test_import_rejects_regressed_or_wrong_source_snapshot(tmp_path):
    current = envelope("insurance", {"2026-10": insurance_month(53)}, None)
    import_snapshot(tmp_path, "insurance", current)
    path = tmp_path / "insurance.json"
    previous_bytes = path.read_bytes()
    with pytest.raises(ValueError, match="早于线上"):
        import_snapshot(tmp_path, "insurance", envelope("insurance", {"2026-09": insurance_month(42)}, None))
    with pytest.raises(ValueError, match="版本或来源"):
        import_snapshot(tmp_path, "miit", current)
    assert path.read_bytes() == previous_bytes


def test_import_miit_snapshot_replaces_legacy_monthly_projection(tmp_path):
    records = [pilot_record("414", stage="proposed")]
    current = miit_snapshot(records)
    old_fields = (
        "vehicle_record_id", "vehicle_name", "model_code", "vehicle_family_name",
        "batch_no", "stage", "detail_url",
    )
    legacy_full = {
        "schema_version": 1,
        "source": "miit",
        "refreshed_at": "2026-12-07T00:00:00+00:00",
        "upstream_updated_at": None,
        "record_count": 1,
        "records": [{key: pilot_record("410")[key] for key in old_fields}],
    }
    for legacy in (
        envelope("miit", {"2026-10": [pilot_record("410")]}, None),
        legacy_full,
    ):
        (tmp_path / "miit.json").write_text(json.dumps(legacy))
        import_snapshot(tmp_path, "miit", current)
        installed = json.loads((tmp_path / "miit.json").read_bytes())
        assert installed["records"] == records
        assert installed["record_count"] == 1
        assert "months" not in installed


def test_partial_refresh_keeps_failed_source_and_updates_other(tmp_path, monkeypatch):
    original = envelope("insurance", {"2026-09": insurance_month(53)}, None)
    publish(tmp_path, "insurance", original)
    monkeypatch.setenv("MARKET_MONITOR_SNAPSHOT_DIR", str(tmp_path))
    monkeypatch.setenv("MARKET_MONITOR_MIIT_FILE", str(tmp_path / "pilot_parameters.csv"))
    photo_dir = tmp_path / "photos"
    (photo_dir / "413_MODEL").mkdir(parents=True)
    Image.new("RGB", (800, 450), (40, 120, 180)).save(
        photo_dir / "413_MODEL" / "左-右部照片.jpg", format="JPEG",
    )
    monkeypatch.setenv("MARKET_MONITOR_MIIT_PHOTO_DIR", str(photo_dir))
    write_pilot(tmp_path / "pilot_parameters.csv", [pilot_record("413", stage="proposed")])

    def unavailable():
        raise ValueError("registry 缺失")

    monkeypatch.setattr(cli, "build_insurance", unavailable)
    assert cli.refresh("all") == 1
    assert json.loads((tmp_path / "insurance.json").read_bytes()) == original
    miit = json.loads((tmp_path / "miit.json").read_bytes())
    row = miit["records"][0]
    assert row["vehicle_record_id"] == "413:MODEL"
    assert miit["photo_count"] == 1
    assert (tmp_path / "miit_photos" / f"{row['left_right_photo_id']}.webp").is_file()
