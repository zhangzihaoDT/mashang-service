"""Notify Service — CLI for sending notifications through a configured provider.

Usage:
    python -m connectors.notify.notify_service --title "标题" --body "正文 markdown" [--note ...]
    python -m connectors.notify.notify_service --body "纯文本" [--provider mock]
    python -m connectors.notify.notify_service --raw-payload <json-file> [--dry-run]

Provider env:
    FS_WEBHOOK_URL    Feishu group robot webhook URL (feishu_webhook provider)
"""

from __future__ import annotations

import argparse
import json
import sys

try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:
    pass

from connectors.notify.schemas import NotifyRequest, NotifyResult
from connectors.notify.providers import get_provider


def notify(
    title=None,
    body=None,
    note=None,
    provider_name: str = "feishu_webhook",
    webhook_url=None,
    raw_payload=None,
    dry_run: bool = False,
    *,
    content_type: str = "text",
    markdown: bool = False,
    recipient: str | None = None,
    content_file: str | None = None,
    send: bool = False,
    uuid: str | None = None,
    allowlist_path: str | None = None,
) -> NotifyResult:
    provider = get_provider(provider_name)
    request = NotifyRequest(
        title=title,
        body=body,
        note=note,
        channel=provider.channel,
        webhook_url=webhook_url,
        raw_payload=raw_payload,
        dry_run=dry_run,
        content_type=content_type,
        markdown=markdown,
        recipient=recipient,
        content_file=content_file,
        send=send,
        uuid=uuid,
        allowlist_path=allowlist_path,
    )
    return provider.send(request)


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Notify Service — send through configured providers")
    p.add_argument(
        "--provider", default="feishu_webhook", choices=["feishu_webhook", "feishu_app", "mock"]
    )
    p.add_argument("--title", default=None, help="Optional message title (Webhook card only)")
    p.add_argument("--body", default=None, help="Message body")
    p.add_argument("--note", default=None, help="Optional footer (Webhook card only)")
    p.add_argument(
        "--content-type",
        choices=["text", "post"],
        default="text",
        help="feishu_app message content type",
    )
    p.add_argument(
        "--markdown",
        action="store_true",
        help="Render the full Markdown body/content-file as a single Feishu post md node",
    )
    p.add_argument(
        "--content-file",
        default=None,
        help="Read message text/JSON/Markdown content from UTF-8 file",
    )
    p.add_argument("--recipient", default=None, help="feishu_app local allowlist alias")
    p.add_argument(
        "--allowlist",
        default=None,
        help="Local recipient allowlist JSON (default FEISHU_APP_RECIPIENTS_FILE)",
    )
    p.add_argument(
        "--uuid", default=None, help="Caller-provided stable UUID for duplicate prevention"
    )
    p.add_argument(
        "--raw-payload", default=None, help="Path to a full JSON payload (Webhook/Mock only)"
    )
    p.add_argument(
        "--webhook", default=None, help="Webhook URL override (default from FS_WEBHOOK_URL)"
    )
    p.add_argument("--dry-run", action="store_true", help="Preview only; never send")
    p.add_argument(
        "--send", action="store_true", help="Explicitly authorize real send (feishu_app only)"
    )
    return p


def main():
    args = _build_parser().parse_args()

    raw_payload = None
    if args.raw_payload:
        with open(args.raw_payload, "r", encoding="utf-8") as f:
            raw_payload = json.load(f)
    if args.body is None and not args.content_file and not args.raw_payload:
        _build_parser().error("provide --body, --content-file, or --raw-payload")

    result = notify(
        title=args.title,
        body=args.body,
        note=args.note,
        provider_name=args.provider,
        webhook_url=args.webhook,
        raw_payload=raw_payload,
        dry_run=args.dry_run,
        content_type=args.content_type,
        markdown=args.markdown,
        recipient=args.recipient,
        content_file=args.content_file,
        send=args.send,
        uuid=args.uuid,
        allowlist_path=args.allowlist,
    )
    print(result.to_json(indent=2))
    if result.ok:
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
