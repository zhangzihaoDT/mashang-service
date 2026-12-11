#!/usr/bin/env python3
"""Build the standalone CPCA Weekly report from its reviewed snapshot.

从仓库根目录运行：

    .venv/bin/python -m apps.CPCA_weekly.build

产物为自包含 HTML（内联 CSS/JS/数据）和 `static-site-manifest.json`。
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

APP_ROOT = Path(__file__).resolve().parent
WEB_ROOT = APP_ROOT / "web"
DEFAULT_SNAPSHOT = APP_ROOT / "data" / "reviewed_snapshot.json"
DEFAULT_OUTPUT_DIR = APP_ROOT / "static-dist"
MANIFEST_NAME = "static-site-manifest.json"


def _safe_json(value: Any) -> str:
    return (
        json.dumps(value, ensure_ascii=False, separators=(",", ":"))
        .replace("&", "\\u0026")
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
    )


def render_html(snapshot: dict[str, Any]) -> str:
    """Inject reviewed rows and app assets into the self-contained page."""
    template = (WEB_ROOT / "index.template.html").read_text(encoding="utf-8")
    styles = (WEB_ROOT / "styles.css").read_text(encoding="utf-8")
    scripts = (WEB_ROOT / "app.js").read_text(encoding="utf-8")
    return (
        template.replace("__STYLES__", styles)
        .replace("__APP_SCRIPT__", scripts)
        .replace("__SNAPSHOT__", _safe_json(snapshot))
    )


def write_manifest(output_dir: Path, index_path: Path) -> Path:
    content = index_path.read_bytes()
    manifest = {
        "version": 1,
        "entrypoint": "index.html",
        "files": [
            {
                "path": "index.html",
                "bytes": len(content),
                "sha256": hashlib.sha256(content).hexdigest(),
            }
        ],
        "data_contract": [],
    }
    manifest_path = output_dir / MANIFEST_NAME
    manifest_path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return manifest_path


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Build the standalone CPCA Weekly page.")
    parser.add_argument("--snapshot", type=Path, default=DEFAULT_SNAPSHOT)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    snapshot = json.loads(args.snapshot.read_text(encoding="utf-8"))
    output_dir = args.output_dir.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    index_path = output_dir / "index.html"
    index_path.write_text(render_html(snapshot), encoding="utf-8")
    manifest_path = write_manifest(output_dir, index_path)

    rows = snapshot["queries"]["retail"]["rows"]
    editions = {row["edition"] for row in rows}
    print(f"  HTML: {index_path}")
    print(f"  清单: {manifest_path}")
    print(f"  已嵌入: {len(editions)} 期 / {len(rows)} 行")
    print(f"  数据截止: {snapshot.get('dataThrough')} · 快照 {snapshot.get('generatedAt')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
