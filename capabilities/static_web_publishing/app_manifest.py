"""Resolve ``apps/<candidate>/deploy.json`` manifests for static HTML deployment."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
APPS_ROOT = REPO_ROOT / "apps"
MANIFEST_NAME = "deploy.json"
DEFAULT_DIST = "static-dist"
APP_ID_PATTERN = re.compile(r"^app_[A-Za-z0-9_-]+$")
ALLOWED_KEYS = {"version", "app_id", "dist", "description"}


@dataclass(frozen=True)
class AppDeployManifest:
    app_dir: Path
    app_id: str | None
    dist: str
    manifest_path: Path | None

    def dist_dir(self, override: str | None = None) -> Path:
        if override:
            candidate = Path(override).expanduser()
            return (candidate if candidate.is_absolute() else self.app_dir / candidate).resolve()
        return (self.app_dir / self.dist).resolve()


def resolve_app_dir(app: str) -> Path:
    """Resolve an app name (``CPCA_weekly``) or an explicit app directory."""
    raw = app.strip()
    candidate = Path(raw).expanduser()
    if candidate.is_dir():
        return candidate.resolve()
    if raw.startswith("apps/"):
        raw = raw[len("apps/"):]
    named = APPS_ROOT / raw
    if named.is_dir():
        return named.resolve()
    raise ValueError(
        f"找不到候选应用：{app}。请传入 apps/ 下的应用目录或应用名（已查找 {APPS_ROOT}）。"
    )


def load_app_manifest(app_dir: str | Path) -> AppDeployManifest:
    root = Path(app_dir).expanduser().resolve()
    manifest_path = root / MANIFEST_NAME
    if not manifest_path.exists():
        return AppDeployManifest(
            app_dir=root,
            app_id=None,
            dist=DEFAULT_DIST,
            manifest_path=None,
        )
    try:
        payload = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"部署清单无法读取：{manifest_path}") from exc
    if not isinstance(payload, dict):
        raise ValueError(f"部署清单必须是 JSON 对象：{manifest_path}")
    unknown = sorted(set(payload) - ALLOWED_KEYS)
    if unknown:
        raise ValueError(f"部署清单包含未知字段：{', '.join(unknown)}")
    if payload.get("version") != 1:
        raise ValueError("部署清单 version 必须为 1。")

    app_id = payload.get("app_id")
    if app_id is not None:
        if not isinstance(app_id, str) or not APP_ID_PATTERN.fullmatch(app_id):
            raise ValueError("部署清单 app_id 格式无效，应为妙搭应用 ID（app_...）。")

    dist = payload.get("dist", DEFAULT_DIST)
    if not isinstance(dist, str) or not dist.strip():
        raise ValueError("部署清单 dist 必须是非空相对路径。")
    dist_path = Path(dist)
    if dist_path.is_absolute() or ".." in dist_path.parts:
        raise ValueError("部署清单 dist 必须是应用目录内的相对路径，且不能包含 ..。")

    return AppDeployManifest(
        app_dir=root,
        app_id=app_id,
        dist=dist,
        manifest_path=manifest_path,
    )
