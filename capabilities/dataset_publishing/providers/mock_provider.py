"""Offline provider for tests and dry-run workflows."""

from pathlib import Path

from capabilities.dataset_publishing.schemas import (
    DatasetPublishRequest,
    DatasetPublishResult,
)


class MockDatasetPublishingProvider:
    name = "mock"

    def publish(
        self,
        request: DatasetPublishRequest,
        file_path: Path,
        file_size_bytes: int,
    ) -> DatasetPublishResult:
        return DatasetPublishResult(
            capability="dataset_publishing",
            provider=self.name,
            status="dry_run" if request.dry_run else "simulated",
            ok=True,
            file_path=str(file_path),
            file_name=file_path.name,
            file_size_bytes=file_size_bytes,
            folder_token=request.folder_token,
            dry_run=request.dry_run,
            message="Mock provider：未连接飞书，未上传文件。",
        )
