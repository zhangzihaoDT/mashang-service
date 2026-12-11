"""Provider-neutral static site validation and publish dispatch."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re

from capabilities.static_web_publishing.app_manifest import (
    MANIFEST_NAME,
    load_app_manifest,
    resolve_app_dir,
)
from capabilities.static_web_publishing.providers import (
    StaticPublishingProvider,
    get_provider,
)
from capabilities.static_web_publishing.schemas import (
    StaticPublishRequest,
    StaticPublishResult,
)


SENSITIVE_NAMES = {".env", ".npmrc", "credentials", "credentials.json"}
MANIFEST_NAME = "static-site-manifest.json"
SHA256_PATTERN = re.compile(r"^[a-f0-9]{64}$")


class StaticSiteValidationError(ValueError):
    """Raised when a directory is not safe to pass to a publishing provider."""


def validate_static_site(site_dir: str | Path) -> tuple[Path, list[Path]]:
    root = Path(site_dir).expanduser().resolve(strict=True)
    if not root.is_dir():
        raise StaticSiteValidationError(f"站点路径不是目录：{root}")
    entry = root / "index.html"
    if not entry.is_file() or entry.is_symlink():
        raise StaticSiteValidationError(f"站点必须包含普通文件 index.html：{root}")

    files: list[Path] = []
    for path in sorted(root.rglob("*")):
        relative = path.relative_to(root)
        if path.is_symlink():
            raise StaticSiteValidationError(f"站点不允许符号链接：{relative}")
        if not path.is_file():
            continue
        if any(
            part.lower() in SENSITIVE_NAMES
            or part.lower().startswith(".env.")
            or part.lower().endswith((".pem", ".key"))
            for part in relative.parts
        ):
            raise StaticSiteValidationError(f"站点包含凭证类文件：{relative}")
        if relative.parts[0].lower() in {".git", ".aws", ".ssh"}:
            raise StaticSiteValidationError(f"站点包含不应发布的目录：{relative}")
        files.append(path)
    if not files:
        raise StaticSiteValidationError("站点目录没有可发布文件。")
    _validate_build_manifest(root, files)
    return root, files


def _json_pointer(document: object, pointer: str) -> object:
    if pointer == "":
        return document
    if not pointer.startswith("/"):
        raise StaticSiteValidationError("manifest JSON pointer 必须为空或以 / 开头。")
    current = document
    for token in pointer[1:].split("/"):
        token = token.replace("~1", "/").replace("~0", "~")
        if isinstance(current, dict):
            if token not in current:
                raise StaticSiteValidationError(f"manifest 数据路径不存在：{pointer}")
            current = current[token]
        elif isinstance(current, list):
            try:
                current = current[int(token)]
            except (ValueError, IndexError) as exc:
                raise StaticSiteValidationError(f"manifest 数据路径不存在：{pointer}") from exc
        else:
            raise StaticSiteValidationError(f"manifest 数据路径不存在：{pointer}")
    return current


def _validate_build_manifest(root: Path, files: list[Path]) -> None:
    manifest_path = root / MANIFEST_NAME
    if not manifest_path.is_file():
        raise StaticSiteValidationError(f"静态包缺少构建完整性清单：{MANIFEST_NAME}")
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise StaticSiteValidationError("静态包构建完整性清单无法读取。") from exc
    if not isinstance(manifest, dict) or manifest.get("version") != 1:
        raise StaticSiteValidationError("静态包构建完整性清单版本无效。")
    if manifest.get("entrypoint") != "index.html":
        raise StaticSiteValidationError("静态包清单 entrypoint 必须是 index.html。")

    declared: set[str] = set()
    entries = manifest.get("files")
    if not isinstance(entries, list) or not entries:
        raise StaticSiteValidationError("静态包清单必须列出构建文件。")
    for entry in entries:
        if not isinstance(entry, dict):
            raise StaticSiteValidationError("静态包清单文件项格式无效。")
        relative = entry.get("path")
        digest = entry.get("sha256")
        size = entry.get("bytes")
        if not isinstance(relative, str) or not relative or relative == MANIFEST_NAME:
            raise StaticSiteValidationError("静态包清单文件路径无效。")
        relative_path = Path(relative)
        if relative_path.is_absolute() or ".." in relative_path.parts or relative in declared:
            raise StaticSiteValidationError(f"静态包清单文件路径无效或重复：{relative}")
        if not isinstance(digest, str) or not SHA256_PATTERN.fullmatch(digest):
            raise StaticSiteValidationError(f"静态包清单 SHA-256 无效：{relative}")
        if not isinstance(size, int) or size < 0:
            raise StaticSiteValidationError(f"静态包清单文件大小无效：{relative}")
        target = root / relative_path
        if not target.is_file() or target.is_symlink():
            raise StaticSiteValidationError(f"静态包缺少清单要求的文件：{relative}")
        content = target.read_bytes()
        if len(content) != size or hashlib.sha256(content).hexdigest() != digest:
            raise StaticSiteValidationError(f"静态包文件与构建清单不一致：{relative}")
        declared.add(relative)

    actual = {path.relative_to(root).as_posix() for path in files if path != manifest_path}
    if declared != actual:
        missing = sorted(declared - actual)
        untracked = sorted(actual - declared)
        detail = ", ".join((missing + untracked)[:5])
        raise StaticSiteValidationError(f"静态包文件清单不完整或存在未登记文件：{detail}")

    contracts = manifest.get("data_contract")
    if not isinstance(contracts, list):
        raise StaticSiteValidationError("静态包清单缺少 data_contract 数组。")
    for contract in contracts:
        if not isinstance(contract, dict):
            raise StaticSiteValidationError("静态包数据契约项格式无效。")
        relative = contract.get("path")
        pointer = contract.get("json_pointer")
        minimum = contract.get("min_items")
        exact = contract.get("exact_items")
        if (relative not in declared or not isinstance(pointer, str)
                or (minimum is None and exact is None)
                or (minimum is not None and (not isinstance(minimum, int) or minimum < 1))
                or (exact is not None and (not isinstance(exact, int) or exact < 0))):
            raise StaticSiteValidationError("静态包数据契约项缺少已登记文件、JSON pointer 和有效条数约束。")
        try:
            document = json.loads((root / relative).read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            raise StaticSiteValidationError(f"静态包业务数据无法解析：{relative}") from exc
        value = _json_pointer(document, pointer)
        if (not isinstance(value, list)
                or (minimum is not None and len(value) < minimum)
                or (exact is not None and len(value) != exact)):
            actual_count = len(value) if isinstance(value, list) else "非数组"
            expectation = f"恰好 {exact} 条" if exact is not None else f"至少 {minimum} 条"
            raise StaticSiteValidationError(f"静态包业务数据未达到完整性要求：{relative}#{pointer} 要求{expectation}，当前 {actual_count}。")


def publish_static_site(
    request: StaticPublishRequest,
    provider_name: str = "miaoda",
    *,
    profile: str = "miaoda-deployment",
) -> StaticPublishResult:
    root, files = validate_static_site(request.site_dir)
    if not request.target_id.strip():
        raise ValueError("target_id 不能为空。")
    provider: StaticPublishingProvider = get_provider(provider_name, profile=profile)
    return provider.publish(request, root, len(files))


def deploy_static_app(
    app: str,
    *,
    app_id: str | None = None,
    dist: str | None = None,
    dry_run: bool = False,
    wait: bool = True,
    timeout_seconds: int = 300,
    poll_interval: float = 5.0,
    provider_name: str = "miaoda",
    profile: str = "miaoda-deployment",
) -> StaticPublishResult:
    """Deploy one candidate under ``apps/`` using its ``deploy.json`` manifest."""
    app_dir = resolve_app_dir(app)
    manifest = load_app_manifest(app_dir)
    target_id = (app_id or manifest.app_id or "").strip()
    if not target_id:
        raise ValueError(
            f"应用 {app_dir.name} 未配置 app_id；请在 {app_dir / MANIFEST_NAME} 中填写，"
            "或使用 --app-id 传入。"
        )
    site_dir = manifest.dist_dir(dist)
    if not site_dir.is_dir():
        raise ValueError(f"发布目录不存在：{site_dir}")
    request = StaticPublishRequest(
        site_dir=str(site_dir),
        target_id=target_id,
        dry_run=dry_run,
        wait=wait,
        timeout_seconds=timeout_seconds,
        poll_interval=poll_interval,
    )
    return publish_static_site(request, provider_name, profile=profile)
