from __future__ import annotations

from dataclasses import dataclass, asdict, field
from typing import Any


@dataclass(frozen=True)
class OutputProfile:
    width: int = 1080
    height: int = 1920
    fps: int = 24
    container: str = "mp4"
    video_codec: str = "h264"
    audio_codec: str = "aac"
    pixel_format: str = "yuv420p"


@dataclass
class RenderTimeline:
    project_id: str
    scene_plan_version: str
    scene_plan_sha256: str
    timing_basis: str
    estimated_duration_seconds: float
    actual_duration_seconds: float | None
    audio_id: str | None
    audio_sha256: str | None
    shots: list[dict[str, Any]] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class RenderManifest:
    render_id: str
    project_id: str
    scene_plan_version: str
    scene_plan_sha256: str
    audio_id: str
    audio_sha256: str
    timing_basis: str
    output_profile: dict[str, Any]
    encoder_settings: dict[str, Any]
    sources: list[dict[str, Any]]
    output_path: str
    status: str
    created_at: str
    completed_at: str | None = None
    validation: dict[str, Any] | None = None
    error: str | None = None
    process_id: int | None = None
    subtitle_provenance: dict[str, Any] | None = None
    output_sha256: str | None = None
    output_metadata: dict[str, Any] | None = None
    tool_versions: dict[str, str] | None = None
    qa: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
