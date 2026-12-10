"""CLI for publishing one Parquet file to a Feishu Drive folder."""

from __future__ import annotations

import argparse
import json
import os
import sys

from capabilities.dataset_publishing.publishing_service import publish_dataset
from capabilities.dataset_publishing.schemas import DatasetPublishRequest
from capabilities.feishu.auth import FeishuAPIError

DEFAULT_FOLDER_TOKEN = "KScufNbL5lvIzUdYholct2SlnEg"


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Publish a Parquet file to a Feishu Drive folder."
    )
    parser.add_argument("file", help="Path to a single .parquet file.")
    parser.add_argument(
        "--provider", choices=("feishu", "mock"), default="feishu"
    )
    parser.add_argument(
        "--folder-token",
        default=os.environ.get(
            "FEISHU_DATASET_PUBLISH_FOLDER_TOKEN", DEFAULT_FOLDER_TOKEN
        ),
        help="Target folder token (defaults to the configured project folder).",
    )
    parser.add_argument(
        "--publish",
        action="store_true",
        help="Perform the remote upload. Without this flag, only local validation runs.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    request = DatasetPublishRequest(
        file_path=args.file,
        folder_token=args.folder_token,
        dry_run=not args.publish,
    )
    try:
        result = publish_dataset(request, provider_name=args.provider).to_dict()
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result["ok"] else 1
    except (OSError, ValueError, RuntimeError, FeishuAPIError) as exc:
        print(
            json.dumps(
                {"status": "error", "capability": "dataset_publishing", "error": str(exc)},
                ensure_ascii=False,
            ),
            file=sys.stderr,
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
