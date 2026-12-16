"""Offline Feishu app provider tests; all network paths are mocked."""

import json
from pathlib import Path
from unittest.mock import Mock

import httpx

from connectors.notify.providers import get_provider
from connectors.notify.providers.feishu_app_provider import FeishuAppProvider
from connectors.notify.schemas import NotifyRequest


def _allowlist(tmp_path: Path) -> Path:
    path = tmp_path / "recipients.json"
    path.write_text(
        json.dumps(
            {"groups": {"team": {"receive_id": "oc_test_chat", "receive_id_type": "chat_id"}}}
        ),
        encoding="utf-8",
    )
    return path


def _user_allowlist(tmp_path: Path) -> Path:
    path = tmp_path / "user_recipients.json"
    path.write_text(
        json.dumps(
            {
                "users": {
                    "self": {"receive_id": "ou_test_user", "receive_id_type": "open_id"}
                }
            }
        ),
        encoding="utf-8",
    )
    return path


def _request(tmp_path: Path, **kwargs) -> NotifyRequest:
    values = {"recipient": "team", "body": "hello", "allowlist_path": str(_allowlist(tmp_path))}
    values.update(kwargs)
    return NotifyRequest(channel="feishu_app", **values)


def test_registered_provider():
    assert isinstance(get_provider("feishu_app"), FeishuAppProvider)


def test_dry_run_is_offline_and_resolves_alias(tmp_path):
    http = Mock()
    result = FeishuAppProvider(http=http).send(_request(tmp_path))
    assert result.status == "dry_run" and result.ok
    assert result.payload["receive_id"] == "oc_test_chat"
    assert result.payload["message"] == {"msg_type": "text", "content": {"text": "hello"}}
    assert result.receipt["uuid"]
    http.request.assert_not_called()
    http.post.assert_not_called()


def test_default_is_dry_run_even_when_dry_run_false(tmp_path):
    http = Mock()
    result = FeishuAppProvider(http=http).send(_request(tmp_path, dry_run=False, send=False))
    assert result.status == "dry_run"
    http.request.assert_not_called()
    http.post.assert_not_called()


def test_raw_payload_preview_is_offline_but_never_sent(tmp_path):
    provider = FeishuAppProvider()
    request = _request(
        tmp_path, body=None, raw_payload={"msg_type": "text", "content": {"text": "preview"}}
    )
    preview = provider.send(request)
    assert preview.status == "dry_run"
    request.send = True
    request.dry_run = False
    blocked = provider.send(request)
    assert blocked.status == "failed"
    assert "raw_payload" in blocked.error


def test_unknown_alias_rejected_offline(tmp_path):
    http = Mock()
    result = FeishuAppProvider(http=http).send(_request(tmp_path, recipient="unlisted"))
    assert result.status == "failed" and "not allowlisted" in result.error
    http.request.assert_not_called()


def test_open_id_user_allowlist_preview(tmp_path):
    http = Mock()
    result = FeishuAppProvider(http=http).send(
        NotifyRequest(
            channel="feishu_app",
            recipient="self",
            body="hello",
            allowlist_path=str(_user_allowlist(tmp_path)),
        )
    )
    assert result.status == "dry_run" and result.ok
    assert result.payload["receive_id_type"] == "open_id"
    assert result.payload["receive_id"] == "ou_test_user"
    http.request.assert_not_called()
    http.post.assert_not_called()


def test_open_id_user_allowlist_explicit_send_uses_open_id(tmp_path, monkeypatch):
    http = Mock()
    http.post.return_value = _response()
    monkeypatch.setattr(
        "connectors.notify.providers.feishu_app_provider.tenant_access_token",
        lambda **kwargs: "tenant-token",
    )
    result = FeishuAppProvider(http=http).send(
        NotifyRequest(
            channel="feishu_app",
            recipient="self",
            body="hello",
            send=True,
            dry_run=False,
            uuid="7cc1cb8e-d6f5-4db4-bf12-1fd5ef427f9c",
            allowlist_path=str(_user_allowlist(tmp_path)),
        )
    )
    assert result.status == "sent" and result.ok
    assert http.post.call_args.kwargs["params"] == {"receive_id_type": "open_id"}
    assert http.post.call_args.kwargs["json"]["receive_id"] == "ou_test_user"


def test_duplicate_alias_between_groups_and_users_is_rejected(tmp_path):
    path = tmp_path / "duplicate.json"
    path.write_text(
        json.dumps(
            {
                "groups": {"self": {"receive_id": "oc_test_chat", "receive_id_type": "chat_id"}},
                "users": {"self": {"receive_id": "ou_test_user", "receive_id_type": "open_id"}},
            }
        ),
        encoding="utf-8",
    )
    result = FeishuAppProvider().send(
        NotifyRequest(
            channel="feishu_app",
            recipient="self",
            body="hello",
            allowlist_path=str(path),
        )
    )
    assert result.status == "failed"
    assert "duplicate recipient alias" in result.error


def test_post_markdown_preview_preserves_full_markdown_in_single_md_node(tmp_path):
    markdown = """# 小订趋势\n\n| 日龄 | LS9M1 | LS9M0 |\n| --- | ---: | ---: |\n| D0 | 10 | 20 |\n| D1 | 5 | 7 |\n\n> 来源：合成测试\n"""
    content_file = tmp_path / "brief.md"
    content_file.write_text(markdown, encoding="utf-8")
    result = FeishuAppProvider().send(
        _request(
            tmp_path,
            body=None,
            title="测试简报",
            content_type="post",
            markdown=True,
            content_file=str(content_file),
        )
    )
    assert result.status == "dry_run"
    nodes = result.payload["message"]["content"]["zh_cn"]["content"]
    md_nodes = [node for row in nodes for node in row if node.get("tag") == "md"]
    assert len(md_nodes) == 1
    assert md_nodes[0]["text"] == markdown
    assert "| --- | ---: | ---: |" in md_nodes[0]["text"]
    assert len(nodes) == 2  # separate title node + one unchanged Markdown node
    assert nodes[0][0]["tag"] == "text"


def test_markdown_rejects_text_type_without_fallback(tmp_path):
    result = FeishuAppProvider().send(_request(tmp_path, markdown=True, content_type="text"))
    assert result.status == "failed"
    assert "requires content_type='post'" in result.error


def test_post_file_preview(tmp_path):
    content_file = tmp_path / "post.json"
    content_file.write_text(
        json.dumps({"title": "Hi", "content": [[{"tag": "text", "text": "hello"}]]}),
        encoding="utf-8",
    )
    result = FeishuAppProvider().send(
        _request(tmp_path, body=None, content_type="post", content_file=str(content_file))
    )
    assert result.status == "dry_run"
    assert result.payload["message"] == {
        "msg_type": "post",
        "content": {"zh_cn": {"title": "Hi", "content": [[{"tag": "text", "text": "hello"}]]}},
    }


def _response(status=200, payload=None):
    response = Mock()
    response.status_code = status
    response.content = b"{}"
    response.headers = {"X-Tt-Logid": "log-test-123"}
    response.json.return_value = payload or {
        "code": 0,
        "data": {"message_id": "om_test", "chat_id": "oc_test_chat"},
    }
    return response


def test_explicit_send_markdown_post_serializes_tag_md_verbatim(tmp_path, monkeypatch):
    http = Mock()
    http.post.return_value = _response()
    monkeypatch.setattr(
        "connectors.notify.providers.feishu_app_provider.tenant_access_token",
        lambda **kwargs: "tenant-token",
    )
    markdown = "# Heading\n\n| A | B |\n| --- | --- |\n| 1 | 2 |\n"
    result = FeishuAppProvider(http=http).send(
        _request(
            tmp_path,
            body=markdown,
            title="Rich table test",
            content_type="post",
            markdown=True,
            send=True,
            dry_run=False,
            uuid="7cc1cb8e-d6f5-4db4-bf12-1fd5ef427f9c",
        )
    )
    assert result.status == "sent"
    sent = http.post.call_args.kwargs["json"]
    content = json.loads(sent["content"])
    md_nodes = [
        node for row in content["zh_cn"]["content"] for node in row if node.get("tag") == "md"
    ]
    assert len(md_nodes) == 1
    assert md_nodes[0]["text"] == markdown
    assert "| --- | --- |" in md_nodes[0]["text"]


def test_explicit_send_reuses_auth_and_returns_receipt(tmp_path, monkeypatch):
    http = Mock()
    # auth module and provider both use this mock; return token then message.
    http.request.return_value = _response(
        payload={"code": 0, "tenant_access_token": "tenant-token", "expire": 3600}
    )
    http.post.return_value = _response()
    monkeypatch.setattr(
        "connectors.notify.providers.feishu_app_provider.tenant_access_token",
        lambda **kwargs: "tenant-token",
    )
    result = FeishuAppProvider(http=http).send(
        _request(tmp_path, send=True, dry_run=False, uuid="7cc1cb8e-d6f5-4db4-bf12-1fd5ef427f9c")
    )
    assert result.status == "sent" and result.ok
    assert result.receipt == {
        "uuid": "7cc1cb8e-d6f5-4db4-bf12-1fd5ef427f9c",
        "message_id": "om_test",
        "chat_id": "oc_test_chat",
        "create_time": None,
        "recipient_alias": "team",
        "allowlist_path": str(_allowlist(tmp_path)),
    }
    sent = http.post.call_args.kwargs["json"]
    assert sent["uuid"] == result.receipt["uuid"]
    assert isinstance(sent["content"], str)
    assert json.loads(sent["content"]) == {"text": "hello"}
    assert sent["msg_type"] == "text"
    assert sent["receive_id"] == "oc_test_chat"
    assert http.post.call_args.kwargs["params"] == {"receive_id_type": "chat_id"}
    assert (
        http.post.call_args.kwargs["headers"]["Content-Type"] == "application/json; charset=utf-8"
    )


def test_timeout_is_unknown_and_preserves_uuid(tmp_path, monkeypatch):
    http = Mock()
    http.post.side_effect = httpx.ReadTimeout("uncertain")
    monkeypatch.setattr(
        "connectors.notify.providers.feishu_app_provider.tenant_access_token",
        lambda **kwargs: "tenant-token",
    )
    uuid_value = "7cc1cb8e-d6f5-4db4-bf12-1fd5ef427f9c"
    result = FeishuAppProvider(http=http).send(
        _request(tmp_path, send=True, dry_run=False, uuid=uuid_value)
    )
    assert result.status == "unknown" and not result.ok
    assert result.receipt["uuid"] == uuid_value


def test_9499_captures_http_body_details_and_log_id(tmp_path, monkeypatch):
    http = Mock()
    http.post.return_value = _response(
        status=400,
        payload={
            "code": 9499,
            "msg": "Bad Request",
            "data": {},
            "error": {"message": "invalid param"},
        },
    )
    monkeypatch.setattr(
        "connectors.notify.providers.feishu_app_provider.tenant_access_token",
        lambda **kwargs: "tenant-token",
    )
    result = FeishuAppProvider(http=http).send(_request(tmp_path, send=True, dry_run=False))
    assert result.status == "failed"
    assert result.http_status == 400
    assert result.api_code == 9499
    assert result.api_msg == "Bad Request"
    assert result.error_details == {"message": "invalid param"}
    assert result.log_id == "log-test-123"
    assert result.receipt["stage"] == "im_v1_messages"
    assert result.receipt["endpoint"].endswith("/im/v1/messages")


def test_permission_error(tmp_path, monkeypatch):
    http = Mock()
    http.post.return_value = _response(
        status=403, payload={"code": 99991672, "msg": "scope missing"}
    )
    monkeypatch.setattr(
        "connectors.notify.providers.feishu_app_provider.tenant_access_token",
        lambda **kwargs: "tenant-token",
    )
    result = FeishuAppProvider(http=http).send(_request(tmp_path, send=True, dry_run=False))
    assert result.status == "permission_denied"
    assert result.http_status == 403
    assert result.api_code == 99991672
    assert result.api_msg == "scope missing"
    assert result.log_id == "log-test-123"


def test_rate_limit_is_not_automatically_retried(tmp_path, monkeypatch):
    http = Mock()
    http.post.return_value = _response(status=429, payload={"code": 99991400, "msg": "rate limit"})
    monkeypatch.setattr(
        "connectors.notify.providers.feishu_app_provider.tenant_access_token",
        lambda **kwargs: "tenant-token",
    )
    result = FeishuAppProvider(http=http).send(_request(tmp_path, send=True, dry_run=False))
    assert result.status == "failed"
    assert http.post.call_count == 1


def test_cli_provider_and_send_flags_parse():
    from connectors.notify.notify_service import _build_parser

    args = _build_parser().parse_args(
        ["--provider", "feishu_app", "--recipient", "team", "--body", "hi", "--send"]
    )
    assert args.provider == "feishu_app" and args.send and args.recipient == "team"
