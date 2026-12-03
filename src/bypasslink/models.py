"""Typed data models returned by the bypass pipeline."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Literal

BypassStatus = Literal["resolved", "captcha_required", "partial", "unsupported", "error"]


@dataclass(slots=True)
class HopTrace:
    """Single resolution step inside the multi-hop pipeline."""

    step: int
    url: str
    handler: str
    status: str
    next_url: str | None = None
    detail: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class FileMetadata:
    """Extracted metadata and optional multi-file listing for a file hoster."""

    hoster: str
    filename: str | None = None
    size: str | None = None
    mimetype: str | None = None
    items: list[dict[str, str]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class BypassResult:
    """Normalized result returned across CLI, HTTP API, and Telegram bridge."""

    status: BypassStatus
    input_url: str
    final_url: str | None = None
    direct_download_url: str | None = None
    hoster: FileMetadata | None = None
    hops: list[HopTrace] = field(default_factory=list)
    message: str = ""
    elapsed_ms: int = 0
    blockers: list[str] = field(default_factory=list)

    @property
    def best_url(self) -> str | None:
        """Return direct download URL if available, otherwise the resolved page URL."""
        return self.direct_download_url or self.final_url

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["best_url"] = self.best_url
        return data
