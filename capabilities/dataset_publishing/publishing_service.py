"""Validation and provider dispatch for dataset publishing."""

from __future__ import annotations

from pathlib import Path

from capabilities.dataset_publishing.providers import get_provider
from capabilities.dataset_publishing.schemas import (
    DatasetPublishRequest,
    DatasetPublishResult,
)


def validate_parquet_file(file_path: str | Path) -> tuple[Path, int]:
    path = Path(file_path).expanduser()
    if path.is_symlink():
        raise ValueError(f"不允许通过符号链接发布数据文件：{path}")
    if path.suffix.lower() != ".parquet":
        raise ValueError(f"仅支持单个 .parquet 文件：{path.name}")
    try:
        resolved = path.resolve(strict=True)
    except FileNotFoundError as exc:
        raise FileNotFoundError(f"Parquet 文件不存在：{path}") from exc
    if not resolved.is_file():
        raise ValueError(f"路径不是普通文件：{resolved}")
    size = resolved.stat().st_size
    if size <= 0:
        raise ValueError("Parquet 文件不能为空。")
    if len(resolved.name) > 250:
        raise ValueError("文件名长度超过飞书限制（250 个字符）。")
    return resolved, size


def publish_dataset(
    request: DatasetPublishRequest,
    provider_name: str = "feishu",
) -> DatasetPublishResult:
    if not request.folder_token.strip():
        raise ValueError("folder_token 不能为空。")
    if request.folder_token != request.folder_token.strip():
        raise ValueError("folder_token 不能包含首尾空格。")
    file_path, size = validate_parquet_file(request.file_path)
    provider = get_provider(provider_name)
    return provider.publish(request, file_path, size)
