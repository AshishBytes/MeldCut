"""Typed project manifest models."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4


@dataclass
class Resolution:
    width: int = 1080
    height: int = 1920


@dataclass
class RenderingConfig:
    codec: str = "h264"
    audio_codec: str = "aac"
    container: str = "mp4"


@dataclass
class ProjectManifest:
    project_id: str
    name: str
    created_at: str
    status: str = "draft"
    language: str = "en"
    platform_targets: list[str] = field(default_factory=lambda: ["instagram_reels", "youtube_shorts"])
    aspect_ratio: str = "9:16"
    resolution: Resolution = field(default_factory=Resolution)
    fps: int = 24
    audio_provider: str = "manual"
    narration_file: str | None = None
    estimated_duration_seconds: float | None = None
    actual_duration_seconds: float | None = None
    scenes: list[str] = field(default_factory=list)
    assets: list[str] = field(default_factory=list)
    rendering: RenderingConfig = field(default_factory=RenderingConfig)

    @classmethod
    def new(cls, name: str) -> "ProjectManifest":
        return cls(
            project_id=str(uuid4()),
            name=name,
            created_at=datetime.now(timezone.utc).isoformat(),
        )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
