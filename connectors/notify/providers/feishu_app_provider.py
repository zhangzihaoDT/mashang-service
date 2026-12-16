"""One-way Feishu app-bot provider for allowlisted group chats.

This provider is intentionally offline by default. A real request requires both
``send=True`` and ``dry_run=False`` and resolves its recipient only via a local
JSON alias allowlist. It sends text or rich-text post messages only; no cards,
events, callbacks, files, or inbound bot behavior are implemented.
"""

from __future__ import annotations

import json
import os
import uuid as uuid_lib
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import httpx

from connectors.feishu.auth import FeishuAPIError, api_base, tenant_access_token
from connectors.notify.providers import BaseNotifyProvider
from connectors.notify.schemas import NotifyRequest, NotifyResult, build_feishu_markdown_post

_ALLOWED_POST_NODE_TAGS = {"text", "md"}

DEFAULT_ALLOWLIST_ENV = "FEISHU_APP_RECIPIENTS_FILE"
DEFAULT_TIMEOUT = 15.0


class FeishuAppProvider(BaseNotifyProvider):
    name = "feishu_app"
    channel = "feishu_app"

    def __init__(self, *, http=None, timeout: float = DEFAULT_TIMEOUT):
        self._http = http or httpx
        self.timeout = timeout
        self._uses_injected_http = http is not None
        self._allowlist_path = None

    @staticmethod
    def _now() -> str:
        return datetime.now(timezone.utc).isoformat(timespec="seconds")

    @staticmethod
    def _result(
        status: str,
        ok: bool,
        *,
        payload=None,
        error=None,
        receipt=None,
        http_status=None,
        api_code=None,
        api_msg=None,
        error_details=None,
        log_id=None,
    ) -> NotifyResult:
        return NotifyResult(
            provider="feishu_app",
            channel="feishu_app",
            status=status,
            ok=ok,
            error=error,
            payload=payload,
            receipt=receipt,
            created_at=FeishuAppProvider._now(),
            http_status=http_status,
            api_code=api_code,
            api_msg=api_msg,
            error_details=error_details,
            log_id=log_id,
        )

    @staticmethod
    def _load_allowlist(path: str | None) -> dict[str, dict[str, str]]:
        selected = path or os.environ.get(DEFAULT_ALLOWLIST_ENV)
        if not selected:
            raise ValueError(f"recipient allowlist not configured ({DEFAULT_ALLOWLIST_ENV})")
        allowlist_path = Path(selected).expanduser()
        try:
            data = json.loads(allowlist_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError(f"recipient allowlist unreadable: {allowlist_path}") from exc
        if not isinstance(data, dict):
            raise ValueError("recipient allowlist must be a JSON object")
        groups = data.get("groups", {})
        users = data.get("users", {})
        if not isinstance(groups, dict) or not isinstance(users, dict):
            raise ValueError("recipient allowlist fields 'groups' and 'users' must be objects")
        normalized: dict[str, dict[str, str]] = {}
        for section, expected_type in (("groups", "chat_id"), ("users", "open_id")):
            for alias, item in data.get(section, {}).items():
                if not isinstance(alias, str) or not alias.strip() or not isinstance(item, dict):
                    continue
                receive_id = item.get("receive_id")
                receive_id_type = item.get("receive_id_type", expected_type)
                if (
                    isinstance(receive_id, str)
                    and receive_id.strip()
                    and receive_id_type == expected_type
                ):
                    if alias in normalized:
                        raise ValueError(f"duplicate recipient alias across allowlist sections: {alias}")
                    normalized[alias] = {
                        "receive_id": receive_id.strip(),
                        "receive_id_type": expected_type,
                    }
        return normalized

    @staticmethod
    def _resolve_content(request: NotifyRequest) -> tuple[str, Any]:
        content: Any = request.body
        if request.content_file:
            path = Path(request.content_file).expanduser()
            raw = path.read_text(encoding="utf-8")
            content = (
                json.loads(raw) if request.content_type == "post" and not request.markdown else raw
            )
        if content is None:
            raise ValueError("message content is required (body or content_file)")
        if request.content_type == "text":
            if not isinstance(content, str) or not content.strip():
                raise ValueError("text content must be a non-empty string")
            return "text", {"text": content}
        if request.content_type == "post" and request.markdown:
            if not isinstance(content, str) or not content.strip():
                raise ValueError("Markdown post body must be a non-empty string")
            markdown_post = build_feishu_markdown_post(content)
            content_nodes = markdown_post["zh_cn"]["content"]
            if request.title:
                content_nodes.insert(0, [{"tag": "text", "text": f"{request.title}\n\n"}])
            FeishuAppProvider._validate_post_content(markdown_post)
            return "post", markdown_post
        if request.content_type == "post":
            if not isinstance(content, dict) or not content:
                raise ValueError("post content must be a non-empty Feishu post object")
            # Accept either the full {zh_cn: {...}} post content or one locale object.
            if "zh_cn" not in content:
                content = {"zh_cn": content}
            FeishuAppProvider._validate_post_content(content)
            return "post", content
        raise ValueError("content_type must be 'text' or 'post'")

    @staticmethod
    def _validate_post_content(content: dict) -> None:
        for locale_key, locales in content.items():
            if locale_key not in {"zh_cn", "en_us", "ja_jp", "zh_hk", "zh_tw"}:
                raise ValueError(f"Unsupported Feishu post locale: {locale_key}")
            if not isinstance(locales, dict) or not isinstance(locales.get("content"), list):
                raise ValueError("Post content locale must contain content as rows of rich-text nodes")
            rows = locales["content"]
            for row in rows:
                if not isinstance(row, list) or not row:
                    raise ValueError("Post content rows must be non-empty arrays of nodes")
                for node in row:
                    if not isinstance(node, dict) or node.get("tag") not in _ALLOWED_POST_NODE_TAGS:
                        raise ValueError("Post content contains an unsupported node; allowed tags: text, md")
                    if not isinstance(node.get("text"), str):
                        raise ValueError("Post text/md node requires a string text field")
                    if node["tag"] == "md" and not node["text"].strip():
                        raise ValueError("Markdown node must not be empty")

    @staticmethod
    def _response_diagnostics(response, data: dict | None = None) -> dict:
        data = data if isinstance(data, dict) else {}
        headers = getattr(response, "headers", {}) or {}
        error_details = data.get("error")
        if not isinstance(error_details, dict):
            error_details = None
        return {
            "http_status": getattr(response, "status_code", None),
            "api_code": data.get("code"),
            "api_msg": data.get("msg"),
            "error_details": error_details,
            "log_id": headers.get("X-Tt-Logid") or headers.get("x-tt-logid"),
        }

    def send(self, request: NotifyRequest) -> NotifyResult:
        payload = None
        request_stage = "validation"
        current_endpoint = None
        request_uuid = None
        request_alias = None
        try:
            alias = (request.recipient or "").strip()
            request_alias = alias
            if not alias:
                return self._result("failed", False, error="recipient alias is required")
            selected_allowlist = request.allowlist_path or os.environ.get(DEFAULT_ALLOWLIST_ENV)
            self._allowlist_path = (
                str(Path(selected_allowlist).expanduser()) if selected_allowlist else None
            )
            groups = self._load_allowlist(request.allowlist_path)
            if not groups:
                return self._result(
                    "failed", False, error="recipient allowlist has no valid recipients"
                )
            target = groups.get(alias)
            if target is None:
                return self._result(
                    "failed", False, error=f"recipient alias is not allowlisted: {alias}"
                )
            if request.raw_payload is not None and (request.dry_run or not request.send):
                if request.send and request.dry_run:
                    return self._result(
                        "failed",
                        False,
                        error="raw_payload is preview-only; set send=false for dry-run",
                    )
                preview_message = request.raw_payload
                uuid_value = request.uuid or str(uuid_lib.uuid4())
                try:
                    uuid_value = str(uuid_lib.UUID(uuid_value))
                except (ValueError, AttributeError, TypeError):
                    return self._result(
                        "failed", False, payload=preview_message, error="uuid must be a valid UUID"
                    )
                preview = {
                    "recipient_alias": alias,
                    "receive_id_type": target["receive_id_type"],
                    "receive_id": target["receive_id"],
                    "uuid": uuid_value,
                    "message": preview_message,
                }
                return self._result("dry_run", True, payload=preview, receipt={"uuid": uuid_value})
            if request.raw_payload is not None:
                return self._result(
                    "failed",
                    False,
                    error="feishu_app does not accept raw_payload; use text/post content",
                )
            if request.markdown and request.content_type != "post":
                return self._result(
                    "failed",
                    False,
                    error="Markdown rendering requires content_type='post'; no text fallback is allowed",
                )
            msg_type, content = self._resolve_content(request)
            if msg_type == "post":
                message = {"msg_type": "post", "content": content}
                self._validate_post_content(message["content"])
            else:
                message = {"msg_type": "text", "content": content}
            uuid_value = request.uuid or str(uuid_lib.uuid4())
            request_uuid = uuid_value
            try:
                uuid_value = str(uuid_lib.UUID(uuid_value))
            except (ValueError, AttributeError, TypeError):
                return self._result(
                    "failed", False, payload=message, error="uuid must be a valid UUID"
                )
            preview = {
                "recipient_alias": alias,
                "receive_id_type": target["receive_id_type"],
                "receive_id": target["receive_id"],
                "uuid": uuid_value,
                "message": message,
            }
            payload = preview
            # The Provider itself is safe by default: only the explicit send bit
            # can cross the network. Dry-run always returns before auth/network.
            if request.dry_run or not request.send:
                return self._result("dry_run", True, payload=preview, receipt={"uuid": uuid_value})
            base = api_base()
            parsed_base = urlparse(base)
            if not self._uses_injected_http and (
                parsed_base.scheme != "https"
                or parsed_base.hostname not in {"open.feishu.cn", "open.larksuite.com"}
            ):
                return self._result(
                    "failed",
                    False,
                    payload=preview,
                    error="FEISHU_API_BASE must use HTTPS and an approved Feishu/Lark API host",
                )
            request_stage = "tenant_access_token"
            current_endpoint = f"{base}/auth/v3/tenant_access_token/internal"
            token = tenant_access_token(http=self._http, base=base, timeout=self.timeout)
            request_stage = "im_v1_messages"
            endpoint = f"{base}/im/v1/messages"
            current_endpoint = endpoint
            body = {
                "receive_id": target["receive_id"],
                "msg_type": message["msg_type"],
                "content": json.dumps(
                    message["content"], ensure_ascii=False, separators=(",", ":")
                ),
                "uuid": uuid_value,
            }
            headers = {
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json; charset=utf-8",
            }
            try:
                response = self._http.post(
                    endpoint,
                    params={"receive_id_type": target["receive_id_type"]},
                    headers=headers,
                    json=body,
                    timeout=self.timeout,
                )
            except httpx.TimeoutException as exc:
                return self._result(
                    "unknown",
                    False,
                    payload=preview,
                    receipt={
                        "uuid": uuid_value,
                        "recipient_alias": alias,
                        "allowlist_path": self._allowlist_path,
                        "stage": request_stage,
                        "endpoint": current_endpoint,
                    },
                    error=f"send outcome unknown after timeout ({type(exc).__name__}); preserve UUID before retry",
                )
            except httpx.RequestError as exc:
                return self._result(
                    "unknown",
                    False,
                    payload=preview,
                    receipt={
                        "uuid": uuid_value,
                        "recipient_alias": alias,
                        "allowlist_path": self._allowlist_path,
                        "stage": request_stage,
                        "endpoint": current_endpoint,
                    },
                    error=f"send outcome unknown after network error ({type(exc).__name__}); preserve UUID before retry",
                )
            try:
                data = response.json() if response.content else {}
                if not isinstance(data, dict):
                    raise ValueError("response must be a JSON object")
            except ValueError:
                diagnostics = self._response_diagnostics(response)
                if response.status_code >= 500:
                    return self._result(
                        "unknown",
                        False,
                        payload=preview,
                        receipt={
                            "uuid": uuid_value,
                            "recipient_alias": alias,
                            "allowlist_path": self._allowlist_path,
                            "stage": request_stage,
                            "endpoint": current_endpoint,
                        },
                        error=f"send outcome unknown: non-JSON HTTP {response.status_code}; preserve UUID",
                        **diagnostics,
                    )
                if response.status_code == 401:
                    return self._result(
                        "auth_failed",
                        False,
                        payload=preview,
                        error="Feishu rejected the application access token (HTTP 401)",
                        receipt={
                            "uuid": uuid_value,
                            "recipient_alias": alias,
                            "stage": request_stage,
                        },
                        **diagnostics,
                    )
                if response.status_code == 403:
                    return self._result(
                        "permission_denied",
                        False,
                        payload=preview,
                        error="Feishu denied this group/message operation (HTTP 403)",
                        receipt={
                            "uuid": uuid_value,
                            "recipient_alias": alias,
                            "stage": request_stage,
                        },
                        **diagnostics,
                    )
                return self._result(
                    "failed",
                    False,
                    payload=preview,
                    error=f"non-JSON Feishu response HTTP {response.status_code}",
                    receipt={"uuid": uuid_value, "recipient_alias": alias, "stage": request_stage},
                    **diagnostics,
                )
            diagnostics = self._response_diagnostics(response, data)
            if response.status_code == 429 or str(data.get("code")) in {
                "99991400",
                "11232",
                "230020",
            }:
                return self._result(
                    "failed",
                    False,
                    payload=preview,
                    error="rate limited; retry explicitly with the same UUID",
                    receipt={"uuid": uuid_value, "recipient_alias": alias, "stage": request_stage},
                    **diagnostics,
                )
            if response.status_code >= 500:
                return self._result(
                    "unknown",
                    False,
                    payload=preview,
                    receipt={
                        "uuid": uuid_value,
                        "recipient_alias": alias,
                        "allowlist_path": self._allowlist_path,
                        "stage": request_stage,
                        "endpoint": current_endpoint,
                    },
                    error=f"send outcome unknown: HTTP {response.status_code}; preserve UUID",
                    **diagnostics,
                )
            if response.status_code >= 400:
                code = data.get("code", response.status_code)
                if response.status_code == 401:
                    return self._result(
                        "auth_failed",
                        False,
                        payload=preview,
                        error=f"Feishu rejected the application access token (code={code})",
                        receipt={
                            "uuid": uuid_value,
                            "recipient_alias": alias,
                            "stage": request_stage,
                            "endpoint": current_endpoint,
                        },
                        **diagnostics,
                    )
                if response.status_code == 403 or str(code) in {"99991672", "230002", "230003"}:
                    return self._result(
                        "permission_denied",
                        False,
                        payload=preview,
                        error=f"Feishu denied this group/message operation (code={code})",
                        receipt={
                            "uuid": uuid_value,
                            "recipient_alias": alias,
                            "stage": request_stage,
                            "endpoint": current_endpoint,
                        },
                        **diagnostics,
                    )
                return self._result(
                    "failed",
                    False,
                    payload=preview,
                    error=f"Feishu API rejected the message (code={code})",
                    receipt={
                        "uuid": uuid_value,
                        "recipient_alias": alias,
                        "stage": request_stage,
                        "endpoint": current_endpoint,
                    },
                    **diagnostics,
                )
            if int(data.get("code", -1)) != 0:
                code = data.get("code", -1)
                status = (
                    "permission_denied"
                    if str(code) in {"99991672", "230002", "230003"}
                    else "failed"
                )
                return self._result(
                    status,
                    False,
                    payload=preview,
                    error=f"Feishu API rejected the message (code={code})",
                    receipt={
                        "uuid": uuid_value,
                        "recipient_alias": alias,
                        "stage": request_stage,
                        "endpoint": current_endpoint,
                    },
                    **diagnostics,
                )
            message_data = (data.get("data") or {}).get("data") or data.get("data") or {}
            receipt = {
                "uuid": uuid_value,
                "message_id": message_data.get("message_id"),
                "chat_id": message_data.get("chat_id"),
                "create_time": message_data.get("create_time"),
            }
            receipt["recipient_alias"] = alias
            receipt["allowlist_path"] = self._allowlist_path
            return self._result("sent", True, payload=preview, receipt=receipt)
        except FeishuAPIError as exc:
            status = (
                "permission_denied"
                if str(exc.code) in {"99991672", "230002", "230003"}
                else "auth_failed"
            )
            message = (
                "application scope or group permission unavailable"
                if status == "permission_denied"
                else "Feishu app authentication failed"
            )
            return self._result(
                status,
                False,
                payload=payload,
                error=f"{message} (code={exc.code})",
                api_code=exc.code,
                api_msg=exc.msg,
                http_status=exc.http_status,
                receipt={
                    "uuid": request_uuid,
                    "recipient_alias": request_alias,
                    "stage": request_stage,
                    "endpoint": exc.endpoint or current_endpoint,
                },
            )
        except (ValueError, OSError) as exc:
            safe_error = str(exc)
            if "allowlist" in safe_error and "unreadable" in safe_error:
                safe_error = "recipient allowlist unavailable or invalid"
            return self._result("failed", False, payload=payload, error=safe_error)
        except httpx.RequestError as exc:
            return self._result(
                "auth_failed",
                False,
                payload=payload,
                error=f"Feishu authentication request failed ({type(exc).__name__})",
                receipt={
                    "uuid": request_uuid,
                    "recipient_alias": request_alias,
                    "stage": request_stage,
                    "endpoint": current_endpoint,
                },
            )


__all__ = ["FeishuAppProvider"]
