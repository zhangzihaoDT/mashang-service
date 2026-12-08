"""Provider implementations for Static Web Publishing."""

from __future__ import annotations

from typing import Any

from capabilities.static_web_publishing.providers.base import StaticPublishingProvider


def get_provider(name: str, **options: Any) -> StaticPublishingProvider:
    if name == "miaoda":
        from capabilities.static_web_publishing.providers.miaoda_deployment_adapter import (
            MiaodaDeploymentAdapter,
        )

        return MiaodaDeploymentAdapter(**options)
    if name == "mock":
        from capabilities.static_web_publishing.providers.mock_provider import (
            MockStaticPublishingProvider,
        )

        return MockStaticPublishingProvider()
    raise ValueError(f"Unknown static publishing provider: {name}")
