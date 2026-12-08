"""Offline provider for static publishing contract tests and dry-run workflows."""

from pathlib import Path

from capabilities.static_web_publishing.schemas import (
    StaticPublishRequest,
    StaticPublishResult,
)


class MockStaticPublishingProvider:
    name = "mock"
    adapter_name = "mock_adapter"

    def publish(
        self, request: StaticPublishRequest, site_dir: Path, file_count: int
    ) -> StaticPublishResult:
        return StaticPublishResult(
            capability="static_web_publishing",
            adapter=self.adapter_name,
            provider=self.name,
            status="dry_run" if request.dry_run else "simulated",
            ok=True,
            target_id=request.target_id,
            site_dir=str(site_dir),
            file_count=file_count,
            message="Mock provider：未连接外部平台。",
        )
