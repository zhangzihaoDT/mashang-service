"""CLI for the provider-neutral Static Web Publishing capability."""

from __future__ import annotations

import argparse
import json
import os
import sys

from capabilities.static_web_publishing.publishing_service import (
    StaticSiteValidationError,
    publish_static_site,
    validate_static_site,
)
from capabilities.static_web_publishing.providers.miaoda_deployment_adapter import (
    DEFAULT_IDENTITY_FILE,
    DEFAULT_PROFILE,
    MiaodaDeploymentAdapter,
)
from capabilities.static_web_publishing.schemas import StaticPublishRequest


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Static Web Publishing — provider-neutral static site publishing."
    )
    parser.add_argument("--provider", choices=["miaoda", "mock"], default="miaoda")
    parser.add_argument("--profile", default=DEFAULT_PROFILE)
    parser.add_argument(
        "--identity-file",
        default=os.environ.get("MIAODA_IDENTITY_FILE", str(DEFAULT_IDENTITY_FILE)),
    )
    sub = parser.add_subparsers(dest="command", required=True)
    check = sub.add_parser("check", help="Validate a built static site locally.")
    check.add_argument("--path", required=True)
    setup = sub.add_parser("setup-provider", help="Add Miaoda credentials to an isolated lark-cli profile.")
    setup.add_argument("--acknowledge-rotated-secret", action="store_true")
    publish = sub.add_parser("publish", help="Publish a built site to a provider target.")
    publish.add_argument("--path", required=True)
    publish.add_argument("--target-id", required=True, help="Provider-specific application identifier.")
    publish.add_argument("--dry-run", action="store_true")
    publish.add_argument("--confirm-access-scope-reviewed", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        if args.command == "check":
            root, files = validate_static_site(args.path)
            result = {
                "status": "ready",
                "capability": "static_web_publishing",
                "site_dir": str(root),
                "entrypoint": "index.html",
                "file_count": len(files),
                "provider": args.provider,
                "adapter": "feishu_miaoda_deployment_adapter" if args.provider == "miaoda" else "mock_adapter",
            }
        elif args.command == "setup-provider":
            if args.provider != "miaoda":
                raise ValueError("setup-provider 仅适用于 miaoda provider。")
            adapter = MiaodaDeploymentAdapter(args.profile, args.identity_file)
            adapter.setup_profile(
                acknowledge_rotated_secret=args.acknowledge_rotated_secret
            )
            result = {
                "status": "profile_added",
                "capability": "static_web_publishing",
                "adapter": adapter.adapter_name,
                "provider": adapter.name,
                "profile": args.profile,
                "next_step": "由用户完成 lark-cli OAuth 登录。",
            }
        else:
            request = StaticPublishRequest(
                site_dir=args.path,
                target_id=args.target_id,
                dry_run=args.dry_run,
                access_scope_reviewed=args.confirm_access_scope_reviewed,
            )
            result = publish_static_site(
                request,
                provider_name=args.provider,
                profile=args.profile,
            ).to_dict()
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result.get("ok", result.get("status") in {"ready", "profile_added"}) else 1
    except (OSError, UnicodeError, ValueError, RuntimeError, StaticSiteValidationError) as exc:
        print(json.dumps({"status": "error", "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
