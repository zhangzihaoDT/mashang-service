"""Static Web Publishing capability: publish built static sites through providers."""

from capabilities.static_web_publishing.schemas import (
    StaticPublishRequest,
    StaticPublishResult,
)
from capabilities.static_web_publishing.publishing_service import (
    publish_static_site,
    validate_static_site,
)

__all__ = [
    "StaticPublishRequest",
    "StaticPublishResult",
    "publish_static_site",
    "validate_static_site",
]
