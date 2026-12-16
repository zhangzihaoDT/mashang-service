"""Notify base capability — schemas, envelope builders, and result contract.

A domain-agnostic push primitive: text / interactive card → a messaging channel
(current provider: Feishu group webhook). Business card content assembly stays
with the caller; this capability provides transport + a generic envelope builder.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, asdict
from typing import Optional


# ── Envelope builders ───────────────────────────────────────────


def build_text(text: str) -> dict:
    """Feishu plain-text message payload."""
    return {"msg_type": "text", "content": {"text": text}}


def build_feishu_markdown_post(markdown: str, *, title: Optional[str] = None) -> dict:
    """Build a Feishu rich-text post whose single md node preserves Markdown.

    Markdown is passed through unchanged. Rendering support is defined by the
    current Feishu message-content contract (CommonMark 0.31 + selected GFM).
    The payload is a message body fragment; the Notify transport serializes it.
    """
    if not isinstance(markdown, str) or not markdown.strip():
        raise ValueError("markdown content must be a non-empty string")
    elements = [[{"tag": "md", "text": markdown}]]
    if title:
        elements.insert(0, [{"tag": "text", "text": f"{title}\n\n"}])
    return {"zh_cn": {"content": elements}}


def build_interactive_card(
    title: str,
    body_markdown: str,
    note: Optional[str] = None,
    header_template: str = "blue",
) -> dict:
    """Generic Feishu interactive card envelope (blue header + lark_md body + optional note).

    Content assembly beyond the generic envelope is the caller's responsibility;
    pass a fully built payload via NotifyRequest.raw_payload when needed.
    """
    elements: list[dict] = [
        {"tag": "div", "text": {"tag": "lark_md", "content": body_markdown}},
    ]
    if note:
        elements.append({"tag": "hr"})
        elements.append({"tag": "note", "elements": [{"tag": "plain_text", "content": note}]})
    return {
        "msg_type": "interactive",
        "card": {
            "header": {
                "title": {"tag": "plain_text", "content": title},
                "template": header_template,
            },
            "elements": elements,
        },
    }


# ── Schemas ─────────────────────────────────────────────────────


@dataclass
class NotifyRequest:
    title: Optional[str] = None
    body: Optional[str] = None
    note: Optional[str] = None
    channel: str = "feishu_webhook"
    webhook_url: Optional[str] = None
    raw_payload: Optional[dict] = None
    dry_run: bool = False
    # feishu_app-only fields. ``content_type`` is text or post; ``recipient`` is a
    # local allowlist alias, never an arbitrary Feishu receive_id.
    content_type: str = "text"
    markdown: bool = False
    recipient: Optional[str] = None
    content_file: Optional[str] = None
    send: bool = False
    uuid: Optional[str] = None
    allowlist_path: Optional[str] = None

    def payload(self) -> dict:
        """Resolve the outbound payload: raw_payload passthrough, else envelope builder."""
        if self.raw_payload is not None:
            return self.raw_payload
        if self.channel in ("feishu_webhook", "mock"):
            if self.title is not None and self.body is not None:
                return build_interactive_card(self.title, self.body, note=self.note)
            return build_text(self.body or "")
        return build_text(self.body or "")


@dataclass
class NotifyResult:
    provider: str
    channel: str
    status: str = "pending"  # sent | dry_run | failed | unknown | permission_denied | auth_failed
    ok: bool = False
    error: Optional[str] = None
    payload: Optional[dict] = None
    created_at: str = ""
    receipt: Optional[dict] = None
    http_status: Optional[int] = None
    api_code: Optional[int | str] = None
    api_msg: Optional[str] = None
    error_details: Optional[dict] = None
    log_id: Optional[str] = None

    def to_dict(self) -> dict:
        d = asdict(self)
        return d

    def to_json(self, indent: int = 2) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False, indent=indent)
