"""Read-only TP&MIX-ways catalog and local version checks."""
import hashlib
import json
import stat
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SERVICE_ROOT = Path(__file__).resolve().parents[2]
CATALOG_PATH = SERVICE_ROOT / "data/contracts/query_catalog.json"
CATALOG = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
LOCAL_ASSET = Path("data/production/TP&MIX-ways")
LOCAL_REGISTRY = LOCAL_ASSET / "registry/tp_and_mix_ways_tables.json"
LOCAL_SOURCE = {
    "mode": "service-local",
    "dataset": "tp_and_mix_ways",
    "registry_path": LOCAL_REGISTRY.as_posix(),
}
TABLES: dict[str, dict[str, Any]] = CATALOG["tables"]
QUERIES: dict[str, dict[str, Any]] = CATALOG["queries"]


class QueryFailure(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def _fail(code: str, message: str) -> None:
    raise QueryFailure(code, message)


def _parse_datetime(value: Any, label: str) -> datetime:
    if not isinstance(value, str) or not value.strip():
        _fail("DATA_VERSION_UNVERIFIED", f"本地 registry 缺少 {label}")
    normalized = value.strip()
    if normalized.endswith("Z"):
        normalized = normalized[:-1] + "+00:00"
    try:
        return datetime.fromisoformat(normalized)
    except ValueError:
        _fail("DATA_VERSION_UNVERIFIED", f"{label} 不是可识别的 ISO 日期时间：{value}")


def _local_fingerprint(root: Path, relative: Path, missing_code: str) -> tuple[int, int, int, int, int]:
    path = root / relative
    try:
        metadata = path.stat()
        if path.resolve() != path or not stat.S_ISREG(metadata.st_mode):
            _fail("DATA_VERSION_UNVERIFIED", f"本地资产路径不符合约定：{relative}")
    except OSError:
        _fail(missing_code, f"本地资产不可读：{relative}")
    return (metadata.st_dev, metadata.st_ino, metadata.st_size,
            metadata.st_mtime_ns, metadata.st_ctime_ns)


def _check_local_update(root) -> None:
    if (root / LOCAL_ASSET / "staging/.update.lock").exists():
        _fail("DATASET_BUSY", "TP&MIX-ways 正在更新，请在更新完成后重试")


def local_inputs(root: Path, tables: list[str]) -> tuple[dict[str, Any], dict[str, dict[str, Any]], dict]:
    _check_local_update(root)
    fingerprints = {LOCAL_REGISTRY: _local_fingerprint(root, LOCAL_REGISTRY, "DATA_VERSION_UNVERIFIED")}
    try:
        registry_bytes = (root / LOCAL_REGISTRY).read_bytes()
        registry = json.loads(registry_bytes)
    except (OSError, ValueError):
        _fail("DATA_VERSION_UNVERIFIED", "TP&MIX-ways registry 不可读或不是有效 JSON")
    if (not isinstance(registry, dict) or registry.get("dataset_name") != LOCAL_SOURCE["dataset"]
            or not isinstance(registry.get("tables"), list)
            or any(not isinstance(entry, dict) for entry in registry["tables"])):
        _fail("DATA_VERSION_UNVERIFIED", "TP&MIX-ways registry 不符合数据契约")
    build_timestamp = registry.get("build_timestamp")
    _parse_datetime(build_timestamp, "registry.build_timestamp")
    source = {
        **LOCAL_SOURCE,
        "registry_build_timestamp": build_timestamp,
        "registry_sha256": hashlib.sha256(registry_bytes).hexdigest(),
    }
    files = {}
    for table in tables:
        entries = [entry for entry in registry["tables"] if entry.get("table_name") == table]
        filename = TABLES[table]["file_name"]
        if (len(entries) != 1 or entries[0].get("build_status") != "success"
                or entries[0].get("parquet_path") != filename
                or entries[0].get("grain") != TABLES[table]["grain"]):
            _fail("DATA_VERSION_UNVERIFIED", f"{table} 在 registry 中缺少唯一且有效的版本")
        relative = LOCAL_ASSET / "parquet" / filename
        fingerprint = _local_fingerprint(root, relative, "LOCAL_DATA_UNAVAILABLE")
        fingerprints[relative] = fingerprint
        files[table] = {
            "table": table,
            "file_name": filename,
            "parquet_path": relative.as_posix(),
            "path": root / relative,
            "modified_at": datetime.fromtimestamp(fingerprint[3] / 1e9, timezone.utc).isoformat(),
            "size_bytes": fingerprint[2],
            "registry_entry": entries[0],
            "source": source,
        }
    return source, files, fingerprints


def check_local_version(root: Path, fingerprints: dict) -> None:
    _check_local_update(root)
    for path, before in fingerprints.items():
        if _local_fingerprint(root, path, "DATA_VERSION_UNVERIFIED") != before:
            _fail("DATA_VERSION_UNVERIFIED", f"查询期间本地资产发生变化：{path}")
