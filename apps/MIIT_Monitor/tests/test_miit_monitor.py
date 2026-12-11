import base64
import csv
import hashlib
import json
from wsgiref.util import setup_testing_defaults

import pytest
from PIL import Image

from apps.MIIT_Monitor.backend import __main__ as cli
from apps.MIIT_Monitor.backend.snapshot import (
    APP,
    MIIT_FIELDS,
    MIIT_SOURCE_FIELDS,
    build_miit,
    build_miit_photo_bundle,
    import_miit_photo_bundle,
    import_snapshot,
    publish,
)
from apps.MIIT_Monitor.backend.static_site import build_static_site
from apps.MIIT_Monitor.backend.web import create_app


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


def test_pilot_projection_joins_exact_tipmix_match_and_clears_unverified_match(tmp_path):
    pilot_path = tmp_path / "pilot.csv"
    match_path = tmp_path / "matches.csv"
    photo_dir = tmp_path / "photos"
    photo_dir.mkdir()
    record = pilot_record(
        "414", "MODEL", name="测试品牌 测试车型", family="测试车型", energy="纯电动",
    )
    write_pilot(pilot_path, [record])
    write_matches(match_path, [{
        "vehicle_id": "V001", "vehicle_name": "测试车型", "miit_brand": "测试品牌",
        "miit_model_name": "测试车型", "miit_energy_type": "纯电动",
        "tipmix_expected_fuel_type": "纯电动", "match_status": "exact",
        "tipmix_cumulative_sales": "1200.0", "tipmix_latest_month_sales": "80.0",
        "tipmix_sales_through_month": "2026-10",
    }])

    result = build_miit(pilot_path, photo_dir=photo_dir, match_path=match_path)
    row = result["records"][0]
    assert row["tipmix_cumulative_sales"] == "1200.0"
    assert row["tipmix_latest_month_sales"] == "80.0"
    assert row["tipmix_sales_through_month"] == "2026-10"
    assert set(row) == set(MIIT_FIELDS)

    write_matches(match_path, [{
        "vehicle_id": "V001", "vehicle_name": "测试车型", "miit_brand": "测试品牌",
        "miit_model_name": "测试车型", "miit_energy_type": "纯电动",
        "tipmix_expected_fuel_type": "纯电动", "match_status": "review",
        "tipmix_cumulative_sales": "1200.0", "tipmix_latest_month_sales": "80.0",
        "tipmix_sales_through_month": "2026-10",
    }])
    result = build_miit(pilot_path, photo_dir=photo_dir, match_path=match_path)
    assert result["records"][0]["tipmix_cumulative_sales"] == ""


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

    write_pilot(path, [*records, records[0]])
    with pytest.raises(ValueError, match="身份不唯一"):
        build_miit(path, photo_dir=photo_dir)
    write_pilot(path, [dict(records[0], stage="invalid")])
    with pytest.raises(ValueError, match="阶段"):
        build_miit(path, photo_dir=photo_dir)


def test_webp_photo_assets_are_content_addressed_and_incremental(tmp_path):
    photo_dir = tmp_path / "source_photos"
    model_dir = photo_dir / "414_MODEL"
    model_dir.mkdir(parents=True)
    Image.new("RGB", (1800, 1000), (50, 110, 160)).save(
        model_dir / "左-右部照片.jpg", format="JPEG",
    )
    csv_path = tmp_path / "pilot_parameters.csv"
    write_pilot(csv_path, [pilot_record("414", energy="插电式混合动力")])
    asset_dir = tmp_path / "photo_assets"
    snapshot = build_miit(csv_path, photo_dir=photo_dir, asset_dir=asset_dir)
    row = snapshot["records"][0]
    photo_id = row["left_right_photo_id"]
    thumbnail = asset_dir / f"{photo_id}.webp"
    assert snapshot["photo_count"] == 1
    assert len(photo_id) == 64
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


def test_static_build_contains_only_miit_records_and_photos(tmp_path, monkeypatch):
    runtime = tmp_path / "runtime"
    runtime.mkdir()
    monkeypatch.setenv("MARKET_MONITOR_SNAPSHOT_DIR", str(runtime))
    records = [pilot_record("414", "MODEL-1"), pilot_record("414", "MODEL-2")]
    publish(runtime, "miit", miit_snapshot(records))

    output = build_static_site(tmp_path / "static")
    static_html = (output / "index.html").read_text(encoding="utf-8")
    assert 'data-data-mode="static"' in static_html
    assert "上险市场" not in static_html
    assert (output / "app.js").read_bytes() == (APP / "frontend/app.js").read_bytes()
    assert json.loads((output / "data/miit.json").read_text(encoding="utf-8"))["data"] == records
    assert json.loads((output / "data/status.json").read_text(encoding="utf-8"))["sources"].keys() == {"miit"}
    assert not (output / "data/insurance").exists()
    manifest = json.loads((output / "static-site-manifest.json").read_text(encoding="utf-8"))
    assert manifest["source_summary"] == [{
        "source": "miit", "record_count": 2, "record_photo_references": 0, "photo_assets": 0,
    }]


def test_static_build_fails_closed_when_miit_snapshot_is_missing(tmp_path, monkeypatch):
    runtime = tmp_path / "runtime"
    runtime.mkdir()
    monkeypatch.setenv("MARKET_MONITOR_SNAPSHOT_DIR", str(runtime))
    with pytest.raises(ValueError, match="MIIT 快照必须存在"):
        build_static_site(tmp_path / "static")
    assert not (tmp_path / "static").exists()


def test_api_serves_miit_status_records_and_no_market_level_insurance(tmp_path):
    records = [pilot_record("410"), pilot_record("409", "TRUCK", stage="proposed")]
    publish(tmp_path, "miit", miit_snapshot(records))
    app = create_app(tmp_path, local=True)

    status, _, content = request(app, "/api/v1/status")
    assert status == 200
    sources = json.loads(content)["sources"]
    assert set(sources) == {"miit"}
    assert sources["miit"]["record_count"] == 2
    assert "latest_month" not in sources["miit"]
    assert request(app, "/api/v1/insurance/2026-09")[0] == 404

    status, _, content = request(app, "/api/v1/miit")
    assert status == 200
    assert json.loads(content)["data"] == records
    (tmp_path / "miit.json").write_text("[]")
    assert request(app, "/api/v1/miit")[0] == 503


def test_deployment_auth_gates_web_and_api(tmp_path, monkeypatch):
    monkeypatch.delenv("MARKET_MONITOR_AUTH_FILE", raising=False)
    with pytest.raises(ValueError, match="MARKET_MONITOR_AUTH_FILE"):
        create_app(tmp_path)

    auth_file = tmp_path / "access.json"
    token = "example-test-token"
    auth_file.write_text(json.dumps({"reader": hashlib.sha256(token.encode()).hexdigest()}))
    monkeypatch.setenv("MARKET_MONITOR_AUTH_FILE", str(auth_file))
    app = create_app(tmp_path)
    for path in ("/", "/app.js", "/api/v1/status", "/api/v1/miit"):
        for invalid in (None, "Basic !!", "Basic cmVhZGVyOmJhZA=="):
            status, headers, body = request(app, path, invalid)
            assert status == 401 and headers["WWW-Authenticate"].startswith("Basic ")
            assert json.loads(body)["error"] == "authentication_required"

    credentials = "Basic " + base64.b64encode(f"reader:{token}".encode()).decode()
    assert request(app, "/", credentials)[0] == 200
    assert request(app, "/app.js", credentials, method="HEAD")[2] == b""
    assert request(app, "/api/v1/status", credentials, method="POST")[0] == 405
    assert request(app, "/api/v1/miit", credentials)[0] == 503


def test_import_rejects_older_or_non_miit_snapshot_without_replacing_current(tmp_path):
    current = miit_snapshot([pilot_record("414", stage="proposed")])
    import_snapshot(tmp_path, "miit", current)
    path = tmp_path / "miit.json"
    previous_bytes = path.read_bytes()
    older = dict(current, refreshed_at="2026-12-07T00:00:00+00:00")
    with pytest.raises(ValueError, match="早于线上"):
        import_snapshot(tmp_path, "miit", older)
    with pytest.raises(ValueError, match="版本或来源"):
        import_snapshot(tmp_path, "insurance", dict(current, source="insurance"))
    assert path.read_bytes() == previous_bytes


def test_refresh_all_refreshes_only_miit(tmp_path, monkeypatch):
    runtime = tmp_path / "runtime"
    runtime.mkdir()
    monkeypatch.setenv("MARKET_MONITOR_SNAPSHOT_DIR", str(runtime))
    monkeypatch.setattr(cli, "build_miit", lambda *args, **kwargs: miit_snapshot([pilot_record("413")]))

    assert cli.refresh("all") == 0
    assert json.loads((runtime / "miit.json").read_bytes())["record_count"] == 1
    assert not (runtime / "insurance.json").exists()
