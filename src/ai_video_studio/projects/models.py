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

    def __post_init__(self) -> None:
        if not isinstance(self.project_id, str) or not self.project_id:
            raise ValueError("project_id must be a non-empty string")
        if not isinstance(self.name, str) or not self.name:
            raise ValueError("name must be a non-empty string")
        if self.aspect_ratio != "9:16":
            raise ValueError("aspect_ratio must be '9:16'")
        if self.fps != 24 or isinstance(self.fps, bool):
            raise ValueError("fps must be 24")
        if self.resolution.width != 1080 or self.resolution.height != 1920:
            raise ValueError("resolution must be 1080x1920")
        if self.rendering.codec != "h264" or self.rendering.audio_codec != "aac":
            raise ValueError("rendering must use H.264 video and AAC audio")

    @classmethod
    def new(cls, name: str) -> "ProjectManifest":
        return cls(
            project_id=str(uuid4()),
            name=name,
            created_at=datetime.now(timezone.utc).isoformat(),
        )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
