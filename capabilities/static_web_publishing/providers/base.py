"""Provider interface for Static Web Publishing."""

from __future__ import annotations

from pathlib import Path
from typing import Protocol

from capabilities.static_web_publishing.schemas import (
    StaticPublishRequest,
    StaticPublishResult,
)


class StaticPublishingProvider(Protocol):
    name: str
    adapter_name: str

    def publish(
        self,
        request: StaticPublishRequest,
        site_dir: Path,
        file_count: int,
    ) -> StaticPublishResult: ...
