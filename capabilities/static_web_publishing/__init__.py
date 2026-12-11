"""Static Web Publishing capability: publish built static sites through providers."""

from capabilities.static_web_publishing.schemas import (
    StaticPublishRequest,
    StaticPublishResult,
)
from capabilities.static_web_publishing.publishing_service import (
    deploy_static_app,
    publish_static_site,
    validate_static_site,
)

__all__ = [
    "StaticPublishRequest",
    "StaticPublishResult",
    "deploy_static_app",
    "publish_static_site",
    "validate_static_site",
]
