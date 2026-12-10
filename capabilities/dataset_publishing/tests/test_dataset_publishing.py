"""Offline contract tests for the Parquet-to-Feishu publishing capability."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from capabilities.dataset_publishing.cli import DEFAULT_FOLDER_TOKEN, main
from capabilities.dataset_publishing.providers.feishu_drive_provider import (
    FeishuDriveProvider,
    SINGLE_UPLOAD_LIMIT_BYTES,
)
from capabilities.dataset_publishing.publishing_service import (
    publish_dataset,
    validate_parquet_file,
)
from capabilities.dataset_publishing.schemas import DatasetPublishRequest
from capabilities.feishu.auth import FeishuAPIError, _TOKEN_CACHE


class _Response:
    def __init__(self, body: dict, status: int = 200):
        self.status_code = status
        self._body = body
        self.content = json.dumps(body).encode()
        self.text = json.dumps(body)

    def json(self):
        return self._body


class _HTTP:
    def __init__(self, routes):
        self.routes = routes
        self.calls = []

    def request(self, method, url, headers=None, json=None, timeout=None, **kwargs):
        self.calls.append(
            {
                "method": method,
                "url": url,
                "headers": headers,
                "json": json,
                "timeout": timeout,
                **kwargs,
            }
        )
        for needle, response in self.routes:
            if needle in url:
                return response
        raise AssertionError(f"Unexpected request: {method} {url}")


@pytest.fixture(autouse=True)
def _reset_token_cache():
    _TOKEN_CACHE["token"] = None
    _TOKEN_CACHE["expire_at"] = 0.0
    yield
    _TOKEN_CACHE["token"] = None
    _TOKEN_CACHE["expire_at"] = 0.0


def _provider(http: _HTTP) -> FeishuDriveProvider:
    return FeishuDriveProvider(
        app_id="test-app",
        app_secret="not-a-real-secret",
        base="https://open.feishu.cn/open-apis",
        http=http,
    )


def _auth_route():
    return (
        "tenant_access_token",
        _Response({"code": 0, "tenant_access_token": "test-token", "expire": 7200}),
    )


def test_validate_parquet_file_requires_existing_nonempty_parquet(tmp_path):
    file_path = tmp_path / "table.parquet"
    file_path.write_bytes(b"PAR1data")
    resolved, size = validate_parquet_file(file_path)
    assert resolved == file_path.resolve()
    assert size == len(b"PAR1data")

    with pytest.raises(ValueError, match="仅支持"):
        validate_parquet_file(tmp_path / "table.csv")
    with pytest.raises(FileNotFoundError, match="不存在"):
        validate_parquet_file(tmp_path / "missing.parquet")

    empty = tmp_path / "empty.parquet"
    empty.touch()
    with pytest.raises(ValueError, match="不能为空"):
        validate_parquet_file(empty)


def test_dry_run_validates_without_network(tmp_path):
    parquet = tmp_path / "table.parquet"
    parquet.write_bytes(b"PAR1")
    http = _HTTP([])
    provider = _provider(http)
    # Inject a provider instance to ensure dry-run cannot make an HTTP call.
    from unittest.mock import patch

    with patch(
        "capabilities.dataset_publishing.publishing_service.get_provider",
        return_value=provider,
    ):
        result = publish_dataset(
            DatasetPublishRequest(str(parquet), DEFAULT_FOLDER_TOKEN)
        )
    assert result.status == "dry_run"
    assert result.file_size_bytes == 4
    assert http.calls == []


def test_mock_provider_never_connects_to_feishu(tmp_path):
    parquet = tmp_path / "table.parquet"
    parquet.write_bytes(b"PAR1")
    result = publish_dataset(
        DatasetPublishRequest(str(parquet), "folder"), provider_name="mock"
    )
    assert result.status == "dry_run"
    assert result.provider == "mock"


def test_upload_small_file_to_folder(tmp_path):
    parquet = tmp_path / "table.parquet"
    parquet.write_bytes(b"PAR1small")
    http = _HTTP(
        [
            _auth_route(),
            (
                "/drive/v1/files/upload_all",
                _Response({"code": 0, "data": {"file_token": "file-token-1"}}),
            ),
        ]
    )
    result = _provider(http).publish(
        DatasetPublishRequest(str(parquet), "folder-token", dry_run=False),
        parquet,
        parquet.stat().st_size,
    )
    assert result.status == "published"
    assert result.file_token == "file-token-1"
    upload = next(call for call in http.calls if "upload_all" in call["url"])
    assert upload["data"]["parent_type"] == "explorer"
    assert upload["data"]["parent_node"] == "folder-token"
    assert upload["data"]["size"] == str(parquet.stat().st_size)
    assert upload["files"]["file"][0] == "table.parquet"


def test_upload_large_file_in_parts(tmp_path, monkeypatch):
    parquet = tmp_path / "large.parquet"
    parquet.write_bytes(b"x" * (SINGLE_UPLOAD_LIMIT_BYTES + 1))
    http = _HTTP(
        [
            _auth_route(),
            (
                "/drive/v1/files/upload_prepare",
                _Response(
                    {
                        "code": 0,
                        "data": {
                            "upload_id": "upload-1",
                            "block_size": 8 * 1024 * 1024,
                            "block_num": 3,
                        },
                    }
                ),
            ),
            ("/drive/v1/files/upload_part", _Response({"code": 0, "data": {}})),
            (
                "/drive/v1/files/upload_finish",
                _Response({"code": 0, "data": {"file_token": "file-token-large"}}),
            ),
        ]
    )
    # Use small chunks in the fixture while preserving the large-file branch.
    monkeypatch.setattr(
        "capabilities.dataset_publishing.providers.feishu_drive_provider.SINGLE_UPLOAD_LIMIT_BYTES",
        1,
    )
    result = _provider(http).publish(
        DatasetPublishRequest(str(parquet), "folder-token", dry_run=False),
        parquet,
        parquet.stat().st_size,
    )
    assert result.file_token == "file-token-large"
    parts = [call for call in http.calls if "upload_part" in call["url"]]
    assert len(parts) == 3
    assert [part["data"]["seq"] for part in parts] == ["0", "1", "2"]
    finish = next(call for call in http.calls if "upload_finish" in call["url"])
    assert finish["json"] == {"upload_id": "upload-1", "block_num": 3}


def test_api_error_is_reported(tmp_path):
    parquet = tmp_path / "table.parquet"
    parquet.write_bytes(b"PAR1")
    http = _HTTP(
        [
            _auth_route(),
            (
                "/drive/v1/files/upload_all",
                _Response({"code": 1061004, "msg": "forbidden"}, status=403),
            ),
        ]
    )
    with pytest.raises(FeishuAPIError, match="forbidden"):
        _provider(http).publish(
            DatasetPublishRequest(str(parquet), "folder-token", dry_run=False),
            parquet,
            parquet.stat().st_size,
        )


def test_cli_defaults_to_dry_run_and_project_folder(tmp_path, capsys):
    parquet = tmp_path / "table.parquet"
    parquet.write_bytes(b"PAR1")
    assert main([str(parquet)]) == 0
    output = json.loads(capsys.readouterr().out)
    assert output["status"] == "dry_run"
    assert output["folder_token"] == DEFAULT_FOLDER_TOKEN


def test_service_rejects_directory(tmp_path):
    parquet_directory = tmp_path / "folder.parquet"
    parquet_directory.mkdir()
    with pytest.raises(ValueError, match="不是普通文件"):
        validate_parquet_file(parquet_directory)
