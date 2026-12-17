from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

ALIGNMENT_STATUSES = {"pending", "unavailable", "generated", "manually_aligned", "verified", "rejected", "stale", "failed"}
SUBTITLE_STATUSES = {"generated", "validated", "approved", "stale", "failed"}


@dataclass
class AlignedWord:
    word_id: str
    text: str
    start_seconds: float
    end_seconds: float
    timestamp_provenance: str
    confidence: float | None = None


@dataclass
class AlignedSentence:
    sentence_id: str
    text: str
    start_seconds: float
    end_seconds: float
    word_ids: list[str] = field(default_factory=list)
    timestamp_provenance: str = "manual_verified"


@dataclass
class AlignmentArtifact:
    alignment_id: str
    project_id: str
    audio_id: str
    audio_sha256: str
    script_version: str
    script_sha256: str
    status: str
    provider: str
    provider_version: str | None
    words: list[AlignedWord]
    sentences: list[AlignedSentence]
    created_at: str
    source_filename: str | None = None
    raw_input_sha256: str | None = None
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class SubtitleConfig:
    words_per_caption: int = 8
    max_line_length: int = 34
    min_caption_duration: float = 0.6
    max_caption_duration: float = 5.0
    max_words_per_minute: int = 220
    word_highlight: bool = True
    font_name: str = "Arial"
    font_size: int = 72
    primary_colour: str = "&H00FFFFFF"
    highlight_colour: str = "&H0000D7FF"
    outline_colour: str = "&H00000000"
    back_colour: str = "&H80000000"
    outline: int = 3
    shadow: int = 1
    margin_v: int = 220

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class SubtitleArtifact:
    subtitle_id: str
    project_id: str
    audio_id: str
    audio_sha256: str
    alignment_id: str
    alignment_sha256: str
    script_version: str
    script_sha256: str
    config_sha256: str
    generation_version: str
    ass_relative_path: str
    ass_sha256: str
    status: str
    validation: dict[str, Any]
    created_at: str
    approved_at: str | None = None
    selected_font: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
