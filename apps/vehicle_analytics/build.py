#!/usr/bin/env python3
"""构建 Vehicle Analytics 静态专题页。

输出为自包含 HTML（内联 CSS/JS/数据），并写出发布用
`static-site-manifest.json`，可直接通过
`python -m capabilities.static_web_publishing.cli check` 校验。

从仓库根目录运行：

    .venv/bin/python -m apps.vehicle_analytics.build --month 2026-11
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
WORKSPACE_ROOT = REPO_ROOT / "workspace"
for _path in (REPO_ROOT, WORKSPACE_ROOT):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

from apps.vehicle_analytics.data import (  # noqa: E402
    build_payload,
    default_build_months,
    load_business_definition,
)
from utils.orders.monthly_lock import DEFAULT_ORDER_PATH  # noqa: E402

APP_ROOT = Path(__file__).resolve().parent
WEB_ROOT = APP_ROOT / "web"
DEFAULT_OUTPUT_DIR = APP_ROOT / "static-dist"
MANIFEST_NAME = "static-site-manifest.json"


def render_html(payload: dict) -> str:
    """把 payload、样式与脚本注入模板，产出单文件页面。"""
    template = (WEB_ROOT / "index.template.html").read_text(encoding="utf-8")
    styles = (WEB_ROOT / "styles.css").read_text(encoding="utf-8")
    scripts = (WEB_ROOT / "app.js").read_text(encoding="utf-8")
    data = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    # 防止数据中的标记字符提前闭合 <script>。
    data = (
        data.replace("&", "\\u0026")
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
    )
    return (
        template.replace("__STYLES__", styles)
        .replace("__SCRIPTS__", scripts)
        .replace("__DATA__", data)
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
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return manifest_path


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    earliest, latest = default_build_months()
    parser = argparse.ArgumentParser(
        description="构建 Vehicle Analytics 车型分析静态页（CDGMix 锁单口径，月度范围筛选）"
    )
    parser.add_argument(
        "--start-month",
        default=earliest,
        help=f"页面可选窗口的起始月 YYYY-MM（默认 {earliest}）",
    )
    parser.add_argument(
        "--end-month",
        default=latest,
        help=f"页面可选窗口的结束月 YYYY-MM（默认 {latest}，即当月）",
    )
    parser.add_argument(
        "--orders",
        type=Path,
        default=DEFAULT_ORDER_PATH,
        help="订单 Parquet 路径（默认 dataset/order_data.parquet）",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT_DIR,
        help="发布包目录（写入 index.html + static-site-manifest.json）",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    bd = load_business_definition()
    payload = build_payload(
        args.start_month,
        args.end_month,
        bd,
        order_path=args.orders,
    )
    html = render_html(payload)

    output_dir = args.output_dir
    output_dir.mkdir(parents=True, exist_ok=True)
    index_path = output_dir / "index.html"
    index_path.write_text(html, encoding="utf-8")
    manifest_path = write_manifest(output_dir, index_path)

    meta = payload["meta"]
    default = meta["default"]
    default_scope = payload["scopes"][f"{default['series']}:{default['order']}"]
    scope_label = next(
        option["label"] for option in payload["series_options"] if option["key"] == default["series"]
    )
    mode_label = next(
        option["label"] for option in payload["order_options"] if option["key"] == default["order"]
    )
    print(f"  HTML: {index_path.resolve()}")
    print(f"  清单: {manifest_path.resolve()}")
    print(
        f"  可选窗口: {meta['available_start']} ~ {meta['available_end']}"
        f"（{len(meta['months'])} 个月）"
    )
    print(
        f"  默认视图: {default['start']} · {scope_label} · {mode_label}口径 · "
        f"{default_scope['totals'][default['start']]:,} 单"
    )
    print(
        f"  该月全部车型: {meta['all_models_by_month'][default['start']]:,} 单 · "
        f"剔除测试单: {meta['excluded_test_orders_by_month'][default['start']]:,} 单"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
