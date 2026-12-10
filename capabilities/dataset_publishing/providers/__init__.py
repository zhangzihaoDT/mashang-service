"""Provider implementations for dataset publishing."""

from __future__ import annotations

from capabilities.dataset_publishing.providers.feishu_drive_provider import (
    FeishuDriveProvider,
)
from capabilities.dataset_publishing.providers.mock_provider import (
    MockDatasetPublishingProvider,
)


def get_provider(name: str):
    if name == "feishu":
        return FeishuDriveProvider()
    if name == "mock":
        return MockDatasetPublishingProvider()
    raise ValueError(f"Unknown dataset publishing provider: {name}")


__all__ = ["FeishuDriveProvider", "MockDatasetPublishingProvider", "get_provider"]
