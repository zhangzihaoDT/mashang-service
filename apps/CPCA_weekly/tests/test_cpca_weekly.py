from __future__ import annotations

import hashlib
import json
from pathlib import Path

from capabilities.static_web_publishing.publishing_service import validate_static_site

from apps.CPCA_weekly.build import render_html, write_manifest

APP_ROOT = Path(__file__).resolve().parents[1]


def test_render_html_embeds_snapshot_safely() -> None:
    snapshot = {
        "title": "CPCA <周报>",
        "generatedAt": "2026-12-10T09:58:43Z",
        "dataThrough": "2026-12-06",
        "queries": {"retail": {"rows": [{"article_title": "</script>"}], "source": {}}},
    }

    html = render_html(snapshot)

    assert "__STYLES__" not in html
    assert "__APP_SCRIPT__" not in html
    assert "__SNAPSHOT__" not in html
    assert "\\u003c/script\\u003e" in html
    assert "IMM Research" in html
    assert "DataAppTopbar" not in html
    assert ".openai" not in html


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


def test_reviewed_snapshot_covers_cpca_weekly_contract() -> None:
    snapshot = json.loads((APP_ROOT / "data" / "reviewed_snapshot.json").read_text(encoding="utf-8"))
    query = snapshot["queries"]["retail"]
    rows = query["rows"]
    editions = {row["edition"] for row in rows}

    assert snapshot["dataThrough"] == "2026-12-06"
    assert snapshot["latestEdition"] == "2026-12-06"
    assert len(editions) == 142
    assert {"2024", "2025", "2026"} == {edition[:4] for edition in editions}
    assert {row["section"] for row in rows} == {"week", "month_to_date", "year_to_date"}

    latest_week = next(
        row for row in rows if row["edition"] == "2026-12-06" and row["section"] == "week"
    )
    latest_ytd = next(
        row for row in rows if row["edition"] == "2026-12-06" and row["section"] == "year_to_date"
    )
    assert latest_week["passenger"] == 23.3
    assert latest_week["nev"] == 17.4
    assert latest_ytd["passenger"] == 1693.3
    assert latest_ytd["nev"] == 1029.4
    assert latest_week["article"].endswith("id=4409")
    assert query["source"]["editionCount"] == 142
    assert query["source"]["cpcaCommit"]
