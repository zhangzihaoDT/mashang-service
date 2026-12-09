from __future__ import annotations

import hashlib
import json
from pathlib import Path

from capabilities.static_web_publishing.publishing_service import validate_static_site

from apps.presale_replay.build import render_html, write_manifest

APP_ROOT = Path(__file__).resolve().parents[1]


def test_render_html_embeds_snapshot_safely() -> None:
    snapshot = {
        "title": "预售 <对标>",
        "generatedAt": "2026-12-09T08:57:05+08:00",
        "queries": {"daily": {"rows": [{"model": "</script>"}], "source": {}}},
    }

    html = render_html(snapshot)

    assert "__STYLES__" not in html
    assert "__APP_SCRIPT__" not in html
    assert "__SNAPSHOT__" not in html
    assert "\\u003c/script\\u003e" in html
    assert "IMM Research" in html
    assert "DataAppTopbar" not in html
    assert "Plotly.newPlot" not in html


def test_static_package_is_publishable(tmp_path: Path) -> None:
    snapshot = json.loads((APP_ROOT / "data" / "reviewed_snapshot.json").read_text(encoding="utf-8"))
    index = tmp_path / "index.html"
    index.write_text(render_html(snapshot), encoding="utf-8")
    manifest_path = write_manifest(tmp_path, index)

    root, files = validate_static_site(tmp_path)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

    assert root == tmp_path.resolve()
    assert {path.name for path in files} == {"index.html", "static-site-manifest.json"}
    assert manifest["entrypoint"] == "index.html"
    assert manifest["data_contract"] == []
    assert manifest["files"][0]["bytes"] == index.stat().st_size
    assert manifest["files"][0]["sha256"] == hashlib.sha256(index.read_bytes()).hexdigest()


def test_reviewed_snapshot_contains_all_business_views() -> None:
    snapshot = json.loads((APP_ROOT / "data" / "reviewed_snapshot.json").read_text(encoding="utf-8"))
    queries = snapshot["queries"]

    assert set(queries) == {"daily", "leads", "versions", "regions"}
    assert {row["model"] for row in queries["daily"]["rows"]} == {"LS8 NEO", "CM3"}
    assert all(query["source"].get("tables") for query in queries.values())
