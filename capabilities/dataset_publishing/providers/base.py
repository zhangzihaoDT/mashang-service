"""Provider interface for publishing a single dataset file."""

from __future__ import annotations

from pathlib import Path
from typing import Protocol

from capabilities.dataset_publishing.schemas import (
    DatasetPublishRequest,
    DatasetPublishResult,
)


class DatasetPublishingProvider(Protocol):
    name: str

    def publish(
        self,
        request: DatasetPublishRequest,
        file_path: Path,
        file_size_bytes: int,
    ) -> DatasetPublishResult: ...
