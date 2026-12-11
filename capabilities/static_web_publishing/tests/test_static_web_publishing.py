import hashlib
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from capabilities.static_web_publishing.publishing_service import (
    StaticSiteValidationError,
    publish_static_site,
    validate_static_site,
)
from capabilities.static_web_publishing.schemas import StaticPublishRequest
from capabilities.static_web_publishing.providers.miaoda_deployment_adapter import (
    MiaodaDeploymentAdapter,
    parse_identity_file,
)


def make_site(root: Path) -> Path:
    root.mkdir()
    (root / "index.html").write_text("<!doctype html><title>demo</title>", encoding="utf-8")
    (root / "assets").mkdir()
    (root / "assets" / "app.js").write_text("console.log('ok')", encoding="utf-8")
    files = []
    for path in sorted(item for item in root.rglob("*") if item.is_file()):
        content = path.read_bytes()
        files.append({"path": path.relative_to(root).as_posix(), "bytes": len(content),
                      "sha256": hashlib.sha256(content).hexdigest()})
    (root / "static-site-manifest.json").write_text(json.dumps({
        "version": 1, "entrypoint": "index.html", "files": files, "data_contract": [],
    }), encoding="utf-8")
    return root


def test_validate_static_site_lists_files(tmp_path):
    root = make_site(tmp_path / "site")

    resolved, files = validate_static_site(root)

    assert resolved == root.resolve()
    assert {item.name for item in files} == {"index.html", "app.js", "static-site-manifest.json"}


def test_validate_static_site_requires_index(tmp_path):
    root = tmp_path / "site"
    root.mkdir()

    with pytest.raises(StaticSiteValidationError, match="index.html"):
        validate_static_site(root)


def test_validate_static_site_requires_build_manifest(tmp_path):
    root = make_site(tmp_path / "site")
    (root / "static-site-manifest.json").unlink()

    with pytest.raises(StaticSiteValidationError, match="完整性清单"):
        validate_static_site(root)


def test_validate_static_site_rejects_incomplete_data_contract(tmp_path):
    root = make_site(tmp_path / "site")
    payload = root / "data.json"
    payload.write_text('{"records":[{"id":1}]}', encoding="utf-8")
    manifest_path = root / "static-site-manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    content = payload.read_bytes()
    manifest["files"].append({"path": "data.json", "bytes": len(content),
                              "sha256": hashlib.sha256(content).hexdigest()})
    manifest["data_contract"] = [{"path": "data.json", "json_pointer": "/records",
                                  "exact_items": 2}]
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

    with pytest.raises(StaticSiteValidationError, match="恰好 2 条"):
        validate_static_site(root)


def test_validate_static_site_detects_file_drift(tmp_path):
    root = make_site(tmp_path / "site")
    (root / "assets" / "app.js").write_text("changed", encoding="utf-8")

    with pytest.raises(StaticSiteValidationError, match="不一致"):
        validate_static_site(root)


def test_validate_static_site_rejects_credentials(tmp_path):
    root = make_site(tmp_path / "site")
    (root / ".env").write_text("TOKEN=sample", encoding="utf-8")

    with pytest.raises(StaticSiteValidationError, match="凭证类文件"):
        validate_static_site(root)


def test_mock_provider_returns_provider_neutral_contract(tmp_path):
    root = make_site(tmp_path / "site")

    result = publish_static_site(
        StaticPublishRequest(site_dir=str(root), target_id="mock-target"),
        provider_name="mock",
    )

    assert result.ok is True
    assert result.capability == "static_web_publishing"
    assert result.adapter == "mock_adapter"
    assert result.provider == "mock"
    assert result.status == "simulated"


def test_miaoda_publish_is_not_gated_on_access_scope_query(tmp_path):
    root = make_site(tmp_path / "site")
    completed = SimpleNamespace(returncode=0, stdout='{"data":{"status":"accepted"}}')

    with patch(
        "capabilities.static_web_publishing.providers.miaoda_deployment_adapter.subprocess.run",
        return_value=completed,
    ) as run:
        result = publish_static_site(
            StaticPublishRequest(site_dir=str(root), target_id="app_abc123"),
            provider_name="miaoda",
        )

    assert run.called
    assert result.status == "accepted"
    assert result.ok is True
    assert result.adapter == "feishu_miaoda_deployment_adapter"
    assert result.provider == "miaoda"


def test_miaoda_adapter_translates_generic_request_to_cli(tmp_path):
    root = make_site(tmp_path / "site")
    adapter = MiaodaDeploymentAdapter(profile="isolated", executable="lark-cli")
    completed = SimpleNamespace(
        returncode=0,
        stdout='{"data":{"url":"https://example.feishu.cn/page/demo"}}',
    )
    with patch(
        "capabilities.static_web_publishing.providers.miaoda_deployment_adapter.subprocess.run",
        return_value=completed,
    ) as run:
        result = adapter.publish(
            StaticPublishRequest(site_dir=str(root), target_id="app_abc123", dry_run=True),
            root,
            2,
        )

    command = run.call_args.args[0]
    assert command[:5] == ["lark-cli", "--profile", "isolated", "apps", "+html-publish"]
    assert "--as" in command and command[command.index("--as") + 1] == "user"
    assert "--dry-run" in command
    assert command[command.index("--path") + 1] == "./site"
    assert run.call_args.kwargs["cwd"] == str(root.parent)
    assert result.status == "dry_run"
    assert result.online_url == "https://example.feishu.cn/page/demo"


def test_miaoda_adapter_reports_structured_failure_without_raw_cli_output(tmp_path):
    root = make_site(tmp_path / "site")
    adapter = MiaodaDeploymentAdapter(profile="isolated", executable="lark-cli")
    completed = SimpleNamespace(
        returncode=2,
        stdout='{"ok":false,"error":{"type":"api","subtype":"denied","message":"upload failed"}}',
        stderr="raw App Secret: do-not-print",
    )
    with patch(
        "capabilities.static_web_publishing.providers.miaoda_deployment_adapter.subprocess.run",
        return_value=completed,
    ):
        result = adapter.publish(
            StaticPublishRequest(site_dir=str(root), target_id="app_abc123"), root, 3
        )

    assert result.ok is False
    assert "api: denied: upload failed" in result.message
    assert "do-not-print" not in result.message


def test_identity_file_supports_feishu_labels_without_logging_values(tmp_path):
    identity = tmp_path / "identity.env"
    identity.write_text(
        "App ID: cli_example\nApp Secret: fake-secret-for-test\n",
        encoding="utf-8",
    )

    assert parse_identity_file(identity) == {
        "app_id": "cli_example",
        "app_secret": "fake-secret-for-test",
    }


def test_setup_profile_requires_rotated_secret_acknowledgement(tmp_path):
    adapter = MiaodaDeploymentAdapter(identity_file=tmp_path / "missing.env")

    with pytest.raises(ValueError, match="先轮换 App Secret"):
        adapter.setup_profile()


def test_miaoda_publish_polls_release_until_finished(tmp_path):
    root = make_site(tmp_path / "site")
    adapter = MiaodaDeploymentAdapter(profile="isolated", executable="lark-cli")
    outputs = [
        SimpleNamespace(returncode=0, stdout='{"data":{"release_id":"rel_1"}}'),
        SimpleNamespace(
            returncode=0,
            stdout='{"data":{"release":{"status":"publishing"}}}',
        ),
        SimpleNamespace(
            returncode=0,
            stdout='{"data":{"release":{"status":"finished",'
            '"online_url":"https://example.feishu.cn/page/demo"}}}',
        ),
    ]
    with patch(
        "capabilities.static_web_publishing.providers.miaoda_deployment_adapter.subprocess.run",
        side_effect=outputs,
    ) as run, patch(
        "capabilities.static_web_publishing.providers.miaoda_deployment_adapter.time.sleep"
    ) as sleep:
        result = adapter.publish(
            StaticPublishRequest(
                site_dir=str(root),
                target_id="app_abc123",
                wait=True,
                timeout_seconds=5,
                poll_interval=0,
            ),
            root,
            2,
        )

    assert result.ok is True
    assert result.status == "published"
    assert result.online_url == "https://example.feishu.cn/page/demo"
    assert run.call_count == 3
    assert sleep.call_count == 1
    release_command = run.call_args_list[1].args[0]
    assert "+release-get" in release_command
    assert release_command[release_command.index("--release-id") + 1] == "rel_1"


def test_miaoda_publish_reports_failed_release(tmp_path):
    root = make_site(tmp_path / "site")
    adapter = MiaodaDeploymentAdapter(profile="isolated", executable="lark-cli")
    outputs = [
        SimpleNamespace(returncode=0, stdout='{"data":{"release_id":"rel_2"}}'),
        SimpleNamespace(
            returncode=0,
            stdout='{"data":{"release":{"status":"failed",'
            '"error_logs":["upload failed"]}}}',
        ),
    ]
    with patch(
        "capabilities.static_web_publishing.providers.miaoda_deployment_adapter.subprocess.run",
        side_effect=outputs,
    ):
        result = adapter.publish(
            StaticPublishRequest(
                site_dir=str(root),
                target_id="app_abc123",
                wait=True,
                timeout_seconds=5,
                poll_interval=0,
            ),
            root,
            2,
        )

    assert result.ok is False
    assert result.status == "failed"
    assert "upload failed" in result.message


def test_miaoda_publish_no_wait_skips_release_polling(tmp_path):
    root = make_site(tmp_path / "site")
    adapter = MiaodaDeploymentAdapter(profile="isolated", executable="lark-cli")
    completed = SimpleNamespace(returncode=0, stdout='{"data":{"release_id":"rel_3"}}')
    with patch(
        "capabilities.static_web_publishing.providers.miaoda_deployment_adapter.subprocess.run",
        return_value=completed,
    ) as run:
        result = adapter.publish(
            StaticPublishRequest(
                site_dir=str(root),
                target_id="app_abc123",
                wait=False,
            ),
            root,
            2,
        )

    assert result.status == "submitted"
    assert result.release_id == "rel_3"
    assert run.call_count == 1
