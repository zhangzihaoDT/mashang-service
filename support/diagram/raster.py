"""Fixed-environment rasterization for project-owned diagram HTML.

The browser comes from the pinned Playwright package and its bundled Chromium.
No system Chrome path, ad-hoc installation, or fallback renderer is accepted.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Optional

ROOT = Path(__file__).resolve().parents[2]
RUNTIME_MANIFEST = Path(__file__).with_name("render_runtime.json")
SELF_CHECK = ROOT / ".opencode/skills/diagram-design/scripts/self_check.py"


class RasterError(RuntimeError):
    """A stable raster failure code plus human-readable evidence."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def load_runtime_contract() -> dict:
    return json.loads(RUNTIME_MANIFEST.read_text(encoding="utf-8"))


def _font_available(family: str) -> bool:
    fc_list = os.environ.get("FC_LIST")
    if not fc_list:
        # Use PATH resolution, never install anything at render time.
        try:
            result = subprocess.run(
                ["fc-list", ":family=" + family, "family"],
                capture_output=True, text=True, timeout=20,
            )
            if result.returncode == 0 and family in result.stdout:
                return True
        except (OSError, subprocess.SubprocessError):
            pass
    # Fallback for machines without fontconfig: inspect common local font dirs.
    roots = [Path.home() / "Library/Fonts", Path("/Library/Fonts"), Path("/System/Library/Fonts")]
    for root in roots:
        if not root.is_dir():
            continue
        for path in root.iterdir():
            if path.name.startswith("NotoSansCJK") and path.is_file():
                return True
    return False


def check_runtime() -> dict[str, Any]:
    """Return runtime proof or raise a typed RENDER_RUNTIME_UNAVAILABLE."""
    spec = load_runtime_contract()
    version = None
    try:
        version = importlib.metadata.version("playwright")
    except importlib.metadata.PackageNotFoundError as exc:
        raise RasterError(
            "RENDER_RUNTIME_UNAVAILABLE",
            "Python package playwright is not installed in this runtime; "
            "run uv sync --frozen instead of installing during execution",
        ) from exc
    if version != str(spec["playwright_version"]):
        raise RasterError(
            "RENDER_RUNTIME_UNAVAILABLE",
            f"Playwright {version} does not match pinned {spec['playwright_version']}",
        )
    try:
        from playwright.sync_api import sync_playwright
    except Exception as exc:
        raise RasterError("RENDER_RUNTIME_UNAVAILABLE", f"cannot import playwright: {exc}") from exc
    executable = None
    try:
        with sync_playwright() as pw:
            executable = Path(pw.chromium.executable_path)
    except Exception as exc:
        raise RasterError(
            "RENDER_RUNTIME_UNAVAILABLE",
            f"Playwright Chromium is not installed for the pinned runtime: {exc}",
        ) from exc
    if not executable.is_file():
        raise RasterError(
            "RENDER_RUNTIME_UNAVAILABLE",
            f"Playwright Chromium executable is missing: {executable}",
        )
    expected_revision = f"chromium-{spec['chromium_revision']}"
    if expected_revision not in str(executable):
        raise RasterError(
            "RENDER_RUNTIME_UNAVAILABLE",
            f"Chromium revision does not match pinned {expected_revision}: {executable}",
        )
    if not _font_available(str(spec["font_family"])):
        raise RasterError(
            "RENDER_RUNTIME_UNAVAILABLE",
            f"required CJK font family is unavailable: {spec['font_family']}",
        )
    return {
        "python": sys.version.split()[0],
        "playwright": version,
        "browser": spec["browser"],
        "chromium_revision": str(spec["chromium_revision"]),
        "chromium_version": str(spec["chrome_for_testing_version"]),
        "executable": str(executable),
        "font_family": spec["font_family"],
        "manifest": RUNTIME_MANIFEST.name,
    }


def _self_check(html_path: Path) -> str:
    if not SELF_CHECK.is_file():
        raise RasterError(
            "RENDER_RUNTIME_UNAVAILABLE",
            f"upstream self_check.py is unavailable at {SELF_CHECK}",
        )
    result = subprocess.run(
        [sys.executable, str(SELF_CHECK), str(html_path)],
        capture_output=True, text=True, timeout=60,
    )
    if result.returncode != 0:
        raise RasterError(
            "RENDER_SELF_CHECK_FAILED",
            (result.stdout + "\n" + result.stderr).strip()[-1200:] or "self_check failed",
        )
    return (result.stdout or "").strip()


def rasterize_html(
    html_path: str | os.PathLike,
    png_path: str | os.PathLike,
    *,
    scale: int = 2,
    timeout_ms: int = 30000,
) -> dict[str, Any]:
    """Validate then rasterize one delivered HTML's first SVG to PNG."""
    if scale < 1 or scale > 3:
        raise RasterError("RENDER_INPUT_INVALID", "scale must be between 1 and 3")
    html_file, png_file = Path(html_path), Path(png_path)
    if not html_file.is_file():
        raise RasterError("RENDER_INPUT_INVALID", f"HTML not found: {html_file}")
    runtime = check_runtime()
    self_check_output = _self_check(html_file)
    png_file.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".render-", suffix=".png", dir=str(png_file.parent))
    os.close(fd)
    tmp_file = Path(tmp_name)
    tmp_file.unlink(missing_ok=True)
    try:
        from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeoutError
    except Exception as exc:
        raise RasterError("RENDER_RUNTIME_UNAVAILABLE", f"cannot import playwright: {exc}") from exc
    try:
        with sync_playwright() as pw:
            try:
                browser = pw.chromium.launch(headless=True, timeout=timeout_ms)
            except Exception as exc:
                raise RasterError("RENDER_RUNTIME_UNAVAILABLE", f"Chromium launch failed: {exc}") from exc
            try:
                page = browser.new_page(device_scale_factor=scale)
                page.set_default_timeout(timeout_ms)
                page.goto(html_file.resolve().as_uri(), wait_until="load", timeout=timeout_ms)
                page.evaluate("() => document.fonts.ready.then(() => true)")
                count = page.locator("svg").count()
                if count == 0:
                    raise RasterError("RENDER_FAILED", "HTML contains no SVG to rasterize")
                page.locator("svg").first.screenshot(path=str(tmp_file), omit_background=False)
            except PlaywrightTimeoutError as exc:
                raise RasterError("RENDER_TIMEOUT", str(exc)) from exc
            except RasterError:
                raise
            except Exception as exc:
                raise RasterError("RENDER_FAILED", f"Chromium rasterization failed: {exc}") from exc
            finally:
                try:
                    browser.close()
                except Exception:
                    pass
        from PIL import Image

        try:
            with Image.open(tmp_file) as image:
                width, height = image.size
                image.verify()
        except Exception as exc:
            raise RasterError("RENDER_FAILED", f"rasterized file is not a valid PNG: {exc}") from exc
        if width <= 0 or height <= 0 or tmp_file.stat().st_size == 0:
            raise RasterError("RENDER_FAILED", "rasterized PNG is empty")
        os.replace(tmp_file, png_file)
    except Exception:
        tmp_file.unlink(missing_ok=True)
        raise
    data = png_file.read_bytes()
    return {
        "status": "success",
        "source_html": str(html_file),
        "output_png": str(png_file),
        "width": width,
        "height": height,
        "bytes": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
        "scale": scale,
        "self_check": self_check_output,
        "runtime": runtime,
    }


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Rasterize validated diagram HTML to PNG with the pinned Chromium")
    parser.add_argument("--html", required=True, help="Self-contained diagram HTML")
    parser.add_argument("--png", required=True, help="Final PNG path")
    parser.add_argument("--scale", type=int, default=2)
    parser.add_argument("--timeout-ms", type=int, default=30000)
    args = parser.parse_args(argv)
    try:
        result = rasterize_html(args.html, args.png, scale=args.scale, timeout_ms=args.timeout_ms)
    except RasterError as exc:
        print(json.dumps({"status": "error", "errors": [{"code": exc.code, "message": exc.message}]}, ensure_ascii=False))
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
