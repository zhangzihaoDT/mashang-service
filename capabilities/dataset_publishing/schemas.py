"""Request and result contracts for Parquet dataset publishing."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any


@dataclass(frozen=True)
class DatasetPublishRequest:
    file_path: str
    folder_token: str
    dry_run: bool = True


@dataclass
class DatasetPublishResult:
    capability: str
    provider: str
    status: str
    ok: bool
    file_path: str
    file_name: str
    file_size_bytes: int
    folder_token: str
    dry_run: bool
    file_token: str | None = None
    message: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
