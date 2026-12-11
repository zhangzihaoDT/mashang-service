"""Provider-neutral request and result contracts for static site publication."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any


@dataclass(frozen=True)
class StaticPublishRequest:
    site_dir: str
    target_id: str
    dry_run: bool = False
    wait: bool = True
    timeout_seconds: int = 300
    poll_interval: float = 5.0


@dataclass
class StaticPublishResult:
    capability: str
    adapter: str
    provider: str
    status: str
    ok: bool
    target_id: str
    site_dir: str
    file_count: int
    online_url: str | None = None
    release_id: str | None = None
    message: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
