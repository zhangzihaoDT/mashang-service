"""CLI for the provider-neutral Static Web Publishing capability."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from capabilities.static_web_publishing.app_manifest import (
    load_app_manifest,
    resolve_app_dir,
)
from capabilities.static_web_publishing.publishing_service import (
    StaticSiteValidationError,
    deploy_static_app,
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
        description="Static Web Publishing — provider-neutral static HTML deployment."
    )
    parser.add_argument("--provider", choices=["miaoda", "mock"], default="miaoda")
    parser.add_argument("--profile", default=DEFAULT_PROFILE)
    parser.add_argument(
        "--identity-file",
        default=os.environ.get("MIAODA_IDENTITY_FILE", str(DEFAULT_IDENTITY_FILE)),
    )
    sub = parser.add_subparsers(dest="command", required=True)

    check = sub.add_parser("check", help="Validate a built static site locally.")
    check.add_argument("--path", help="Built static directory; overrides the app manifest.")
    check.add_argument("--app", help="Apps candidate name or directory (uses its deploy.json).")

    setup = sub.add_parser("setup-provider", help="Add Miaoda credentials to an isolated lark-cli profile.")
    setup.add_argument("--acknowledge-rotated-secret", action="store_true")

    deploy = sub.add_parser(
        "deploy",
        help="Validate and deploy one static HTML candidate (default: apps/<name>).",
    )
    deploy.add_argument("--app", help="Apps candidate name or directory (uses its deploy.json).")
    deploy.add_argument("--path", help="Built static directory; overrides the app manifest dist.")
    deploy.add_argument("--app-id", help="Miaoda app ID; overrides the app manifest.")
    deploy.add_argument("--dry-run", action="store_true")
    deploy.add_argument("--no-wait", action="store_true", help="Do not poll the release status.")
    deploy.add_argument("--timeout", type=int, default=300, help="Release poll timeout in seconds.")
    deploy.add_argument("--poll-interval", type=float, default=5.0)

    publish = sub.add_parser("publish", help="Publish a built site by explicit path and target ID.")
    publish.add_argument("--path", required=True)
    publish.add_argument("--target-id", required=True, help="Provider-specific application identifier.")
    publish.add_argument("--dry-run", action="store_true")
    publish.add_argument("--no-wait", action="store_true")
    publish.add_argument("--timeout", type=int, default=300)
    publish.add_argument("--poll-interval", type=float, default=5.0)
    return parser


def _app_site_dir(app: str, path_override: str | None) -> tuple[Path, Path]:
    app_dir = resolve_app_dir(app)
    manifest = load_app_manifest(app_dir)
    return app_dir, manifest.dist_dir(path_override)


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        if args.command == "check":
            if not args.app and not args.path:
                raise ValueError("check 需要 --app 或 --path。")
            app_dir, site_dir = (
                _app_site_dir(args.app, args.path)
                if args.app
                else (None, Path(args.path).expanduser())
            )
            root, files = validate_static_site(site_dir)
            result = {
                "status": "ready",
                "capability": "static_web_publishing",
                "app": app_dir.name if app_dir else None,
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
        elif args.command == "deploy":
            if not args.app and not args.path:
                raise ValueError("deploy 需要 --app 或 --path。")
            if args.app:
                published = deploy_static_app(
                    args.app,
                    app_id=args.app_id,
                    dist=args.path,
                    dry_run=args.dry_run,
                    wait=not args.no_wait,
                    timeout_seconds=args.timeout,
                    poll_interval=args.poll_interval,
                    provider_name=args.provider,
                    profile=args.profile,
                )
                result = published.to_dict()
                result["app"] = resolve_app_dir(args.app).name
            else:
                if not args.app_id:
                    raise ValueError("使用 --path 时必须同时提供 --app-id。")
                published = publish_static_site(
                    StaticPublishRequest(
                        site_dir=args.path,
                        target_id=args.app_id,
                        dry_run=args.dry_run,
                        wait=not args.no_wait,
                        timeout_seconds=args.timeout,
                        poll_interval=args.poll_interval,
                    ),
                    provider_name=args.provider,
                    profile=args.profile,
                )
                result = published.to_dict()
        else:
            request = StaticPublishRequest(
                site_dir=args.path,
                target_id=args.target_id,
                dry_run=args.dry_run,
                wait=not args.no_wait,
                timeout_seconds=args.timeout,
                poll_interval=args.poll_interval,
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
