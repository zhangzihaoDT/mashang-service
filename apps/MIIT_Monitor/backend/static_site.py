"""Build an offline static bundle from the same validated snapshots as the API."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import shutil
import tempfile

from .snapshot import APP, encode, read_snapshot, snapshot_dir, snapshot_lock
from .web import source_status


STATIC_DIR = APP / "static-dist"
MANIFEST = "static-site-manifest.json"


def _write_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(encode(value))


def _write_frontend(stage: Path) -> None:
    source = APP / "frontend"
    for name in ("index.html", "app.css", "app.js"):
        content = (source / name).read_bytes()
        if name == "index.html":
            marker = b'data-data-mode="api"'
            if content.count(marker) != 1:
                raise ValueError("前端 index.html 缺少唯一的数据模式标记")
            content = content.replace(marker, b'data-data-mode="static"', 1)
        (stage / name).write_bytes(content)


def _json_array_contract(path: str, pointer: str, exact: int) -> dict:
    return {"path": path, "json_pointer": pointer, "exact_items": exact}


def _populate_data(stage: Path, directory: Path) -> tuple[list[dict], list[dict]]:
    miit = read_snapshot(directory, "miit")
    if miit is None:
        raise ValueError("MIIT 快照必须存在，才能生成静态站点")

    status = {"sources": {"miit": source_status(directory)}}
    if status["sources"]["miit"].get("state") != "available":
        raise ValueError("MIIT 来源状态必须为 available")
    _write_json(stage / "data/status.json", status)

    if not isinstance(miit.get("record_count"), int) or miit["record_count"] < 1:
        raise ValueError("MIIT 快照记录数无效")
    contracts = [_json_array_contract("data/miit.json", "/data", miit["record_count"])]
    _write_json(stage / "data/miit.json", {"data": miit["records"]})

    photo_ids = sorted({
        row["left_right_photo_id"] for row in miit["records"]
        if row.get("left_right_photo_id")
    })
    photo_dir = directory / "miit_photos"
    for photo_id in photo_ids:
        photo = photo_dir / f"{photo_id}.webp"
        if not photo.is_file() or hashlib.sha256(photo.read_bytes()).hexdigest() != photo_id:
            raise ValueError(f"MIIT 公告图片缺失或内容哈希不匹配：{photo_id}")
        target = stage / "data/miit_photos" / photo.name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(photo, target)

    if len(miit["records"]) != miit["record_count"]:
        raise ValueError("MIIT 实际记录数与快照元数据不一致")
    return contracts, [{"source": "miit", "record_count": miit["record_count"],
                        "record_photo_references": miit["photo_count"],
                        "photo_assets": len(photo_ids)}]


def _manifest(stage: Path, contracts: list[dict], sources: list[dict]) -> dict:
    files = []
    for path in sorted(p for p in stage.rglob("*") if p.is_file()):
        relative = path.relative_to(stage).as_posix()
        content = path.read_bytes()
        files.append({
            "path": relative,
            "bytes": len(content),
            "sha256": hashlib.sha256(content).hexdigest(),
        })
    return {
        "version": 1,
        "entrypoint": "index.html",
        "files": files,
        "data_contract": contracts,
        "source_summary": sources,
    }


def build_static_site(output: str | Path | None = None) -> Path:
    """Create or atomically replace a standalone directory suitable for static hosting."""
    destination = Path(output).expanduser() if output else STATIC_DIR
    destination = destination.resolve()
    app_root = APP.resolve()
    if (destination == app_root or (app_root in destination.parents
                                    and destination != STATIC_DIR.resolve())):
        raise ValueError("静态构建输出目录不能位于应用源码目录内部")
    if destination == snapshot_dir().resolve() or snapshot_dir().resolve() in destination.parents:
        raise ValueError("静态构建输出目录不能覆盖运行时快照目录")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="miit-monitor-static-", dir=destination.parent) as temporary:
        stage = Path(temporary) / "site"
        stage.mkdir()
        _write_frontend(stage)
        directory = snapshot_dir()
        with snapshot_lock(directory):
            contracts, source_summary = _populate_data(stage, directory)
        _write_json(stage / MANIFEST, _manifest(stage, contracts, source_summary))
        backup = None
        try:
            if destination.exists():
                if not destination.is_dir() or not (destination / MANIFEST).is_file():
                    raise ValueError(f"拒绝覆盖非静态构建产物目录：{destination}")
                backup = Path(temporary) / "previous"
                os.replace(destination, backup)
            os.replace(stage, destination)
        except Exception:
            if backup is not None and backup.exists() and not destination.exists():
                os.replace(backup, destination)
            raise
    return destination
