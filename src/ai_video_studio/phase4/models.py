from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any
from uuid import UUID

from ai_video_studio.phase1.models import ArtifactValidationError

ANALYSIS_STATUSES = {"pending", "successful", "partially_successful", "failed"}
# Phase 4 keeps automatic analysis pending when no engine is available. Phase 5B
# adds explicit manual/stale/unavailable states without changing that behavior.
ALIGNMENT_STATUSES = {"pending", "unavailable", "generated", "manually_aligned", "verified", "rejected", "stale", "failed", "successful", "partially_successful"}


def _required(data: dict[str, Any], name: str) -> Any:
    if name not in data:
        raise ArtifactValidationError(f"Missing required field: {name}")
    return data[name]


def _string(data: dict[str, Any], name: str, nullable: bool = False) -> str | None:
    value = _required(data, name)
    if value is None and nullable:
        return None
    if not isinstance(value, str) or not value.strip():
        raise ArtifactValidationError(f"{name} must be a non-empty string")
    return value


def _number(data: dict[str, Any], name: str, nullable: bool = False) -> float | None:
    value = _required(data, name)
    if value is None and nullable:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0:
        raise ArtifactValidationError(f"{name} must be a non-negative number")
    return float(value)


@dataclass
class AudioProviderMetadata:
    provider: str
    provider_status: str
    request_id: str | None = None
    response_metadata: dict[str, Any] = field(default_factory=dict)
    notes: str = ""


@dataclass
class TechnicalMediaMetadata:
    inspection_status: str
    file_size: int
    container: str | None = None
    codec: str | None = None
    duration_seconds: float | None = None
    sample_rate_hz: int | None = None
    channels: int | None = None
    bitrate: int | None = None
    stream_metadata: list[dict[str, Any]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


@dataclass
class SpeechSegment:
    segment_id: str
    start_seconds: float
    end_seconds: float
    text: str | None = None
    confidence: float | None = None
    review_status: str = "pending"


@dataclass
class SentenceAlignment:
    sentence_id: str
    script_text: str
    start_seconds: float | None
    end_seconds: float | None
    recognized_text: str | None
    confidence: float | None
    status: str


@dataclass
class WordAlignment:
    word: str
    start_seconds: float
    end_seconds: float
    confidence: float | None


@dataclass
class AudioAnalysis:
    status: str = "pending"
    engine: str | None = None
    speech_segments: list[SpeechSegment] = field(default_factory=list)
    sentence_alignments: list[SentenceAlignment] = field(default_factory=list)
    word_alignments: list[WordAlignment] = field(default_factory=list)
    uncertain_regions: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


@dataclass
class AudioArtifact:
    audio_id: str
    project_id: str
    provider: AudioProviderMetadata
    original_filename: str
    stored_filename: str
    relative_path: str
    sha256: str
    file_size: int
    source_provenance: dict[str, str]
    script_version: str | None
    script_sha256: str | None
    created_at: str
    technical_metadata: TechnicalMediaMetadata
    analysis: AudioAnalysis = field(default_factory=AudioAnalysis)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "AudioArtifact":
        for key in ("audio_id", "project_id"):
            value = _string(data, key)
            try:
                UUID(value or "")
            except ValueError as exc:
                raise ArtifactValidationError(f"{key} must be a UUID") from exc
        provider_raw = _required(data, "provider")
        technical_raw = _required(data, "technical_metadata")
        analysis_raw = data.get("analysis", {})
        if not all(isinstance(item, dict) for item in (provider_raw, technical_raw, analysis_raw)):
            raise ArtifactValidationError("provider, technical_metadata, and analysis must be objects")
        provider = AudioProviderMetadata(**provider_raw)
        technical = TechnicalMediaMetadata(**technical_raw)
        analysis = AudioAnalysis(
            status=analysis_raw.get("status", "pending"), engine=analysis_raw.get("engine"),
            speech_segments=[SpeechSegment(**item) for item in analysis_raw.get("speech_segments", [])],
            sentence_alignments=[SentenceAlignment(**item) for item in analysis_raw.get("sentence_alignments", [])],
            word_alignments=[WordAlignment(**item) for item in analysis_raw.get("word_alignments", [])],
            uncertain_regions=analysis_raw.get("uncertain_regions", []), notes=analysis_raw.get("notes", []),
        )
        if technical.inspection_status not in {"valid", "valid_with_warnings", "invalid", "missing", "uninspectable"}:
            raise ArtifactValidationError("invalid inspection status")
        if analysis.status not in ANALYSIS_STATUSES:
            raise ArtifactValidationError("invalid analysis status")
        return cls(
            audio_id=data["audio_id"], project_id=data["project_id"], provider=provider,
            original_filename=_string(data, "original_filename") or "", stored_filename=_string(data, "stored_filename") or "",
            relative_path=_string(data, "relative_path") or "", sha256=_string(data, "sha256") or "",
            file_size=int(_required(data, "file_size")), source_provenance=data.get("source_provenance", {}),
            script_version=_string(data, "script_version", True), script_sha256=_string(data, "script_sha256", True),
            created_at=_string(data, "created_at") or "", technical_metadata=technical, analysis=analysis,
        )
