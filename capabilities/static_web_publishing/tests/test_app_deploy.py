import hashlib
import json
from pathlib import Path

import pytest

from capabilities.static_web_publishing.app_manifest import (
    load_app_manifest,
    resolve_app_dir,
)
from capabilities.static_web_publishing.cli import main
from capabilities.static_web_publishing.publishing_service import deploy_static_app


def make_site(root: Path) -> Path:
    root.mkdir(parents=True)
    (root / "index.html").write_text("<!doctype html><title>demo</title>", encoding="utf-8")
    files = []
    for path in sorted(item for item in root.rglob("*") if item.is_file()):
        content = path.read_bytes()
        files.append(
            {
                "path": path.relative_to(root).as_posix(),
                "bytes": len(content),
                "sha256": hashlib.sha256(content).hexdigest(),
            }
        )
    (root / "static-site-manifest.json").write_text(
        json.dumps(
            {"version": 1, "entrypoint": "index.html", "files": files, "data_contract": []}
        ),
        encoding="utf-8",
    )
    return root


def test_resolve_app_dir_accepts_name_and_path():
    assert resolve_app_dir("CPCA_weekly").name == "CPCA_weekly"
    assert resolve_app_dir("apps/CPCA_weekly").name == "CPCA_weekly"


def test_resolve_app_dir_handles_apps_prefix_from_other_cwd(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)

    assert resolve_app_dir("apps/CPCA_weekly").name == "CPCA_weekly"


def test_load_manifest_defaults_without_file(tmp_path):
    manifest = load_app_manifest(tmp_path)

    assert manifest.app_id is None
    assert manifest.dist == "static-dist"
    assert manifest.manifest_path is None


def test_load_manifest_reads_app_id_and_dist(tmp_path):
    (tmp_path / "deploy.json").write_text(
        json.dumps({"version": 1, "app_id": "app_abc123", "dist": "site"}),
        encoding="utf-8",
    )

    manifest = load_app_manifest(tmp_path)

    assert manifest.app_id == "app_abc123"
    assert manifest.dist == "site"


def test_load_manifest_rejects_unknown_fields(tmp_path):
    (tmp_path / "deploy.json").write_text(
        json.dumps({"version": 1, "app_id": "app_abc123", "build": "python build.py"}),
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="未知字段"):
        load_app_manifest(tmp_path)


def test_load_manifest_rejects_escaping_dist(tmp_path):
    (tmp_path / "deploy.json").write_text(
        json.dumps({"version": 1, "app_id": "app_abc123", "dist": "../outside"}),
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="不能包含"):
        load_app_manifest(tmp_path)


def test_deploy_static_app_uses_manifest(tmp_path):
    app_dir = tmp_path / "candidate"
    site = make_site(app_dir / "static-dist")
    (app_dir / "deploy.json").write_text(
        json.dumps({"version": 1, "app_id": "app_abc123"}),
        encoding="utf-8",
    )

    result = deploy_static_app(str(app_dir), provider_name="mock")

    assert result.ok is True
    assert result.target_id == "app_abc123"
    assert result.site_dir == str(site.resolve())


def test_deploy_static_app_requires_app_id(tmp_path):
    app_dir = tmp_path / "candidate"
    make_site(app_dir / "static-dist")

    with pytest.raises(ValueError, match="未配置 app_id"):
        deploy_static_app(str(app_dir), provider_name="mock")


def test_deploy_static_app_allows_cli_overrides(tmp_path):
    app_dir = tmp_path / "candidate"
    site = make_site(app_dir / "custom-dist")
    (app_dir / "deploy.json").write_text(
        json.dumps({"version": 1, "app_id": "app_manifest"}),
        encoding="utf-8",
    )

    result = deploy_static_app(
        str(app_dir),
        app_id="app_override",
        dist="custom-dist",
        provider_name="mock",
    )

    assert result.target_id == "app_override"
    assert result.site_dir == str(site.resolve())


def test_cli_deploy_app_with_mock_provider(tmp_path, capsys):
    app_dir = tmp_path / "candidate"
    make_site(app_dir / "static-dist")
    (app_dir / "deploy.json").write_text(
        json.dumps({"version": 1, "app_id": "app_abc123"}),
        encoding="utf-8",
    )

    code = main(["--provider", "mock", "deploy", "--app", str(app_dir)])

    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["app"] == "candidate"
    assert payload["target_id"] == "app_abc123"
    assert payload["status"] == "simulated"
