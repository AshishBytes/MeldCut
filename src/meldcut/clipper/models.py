"""Typed data models for the Live & VOD AI Clipper."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class TriggerEvent:
    """A single moment-detection trigger (shout, chat spike, hotkey, or manual)."""

    trigger_type: str  # "shout" | "chat_spike" | "chat_hype" | "hotkey" | "manual" | "vod_peak"
    timestamp_seconds: float
    moment_seconds: float
    strength: float = 1.0
    detail: str = ""


@dataclass(frozen=True)
class MergedMoment:
    """One or more triggers merged within the cooldown window."""

    moment_id: str
    moment_seconds: float
    start_seconds: float
    end_seconds: float
    triggers: tuple[TriggerEvent, ...]
    score_boost: float = 0.0


@dataclass(frozen=True)
class WordTiming:
    """Word-level timestamp from Whisper/PyCaps."""

    text: str
    start_seconds: float
    end_seconds: float
    speaker: str = "me"  # "me" | "friend" | "game"


@dataclass(frozen=True)
class ClipAnalysis:
    """Multimodal AI analysis result for a candidate clip."""

    title: str
    hashtags: tuple[str, ...]
    mood: str
    score: float
    caption_language: str
    captions: tuple[WordTiming, ...]
    provider: str
    model: str
    raw_summary: str = ""


@dataclass
class ClipRecord:
    """Persisted state for one generated/reviewed clip."""

    clip_id: str
    channel_id: str
    source_kind: str  # "obs_live" | "vod_file" | "vod_url" | "studio_project"
    source_ref: str
    raw_path: str
    rendered_path: str = ""
    look_id: str = "neon_hype"
    trim_start_seconds: float = 0.0
    trim_end_seconds: float = 0.0
    duration_seconds: float = 0.0
    status: str = "pending_analysis"  # "pending_analysis" | "ready" | "approved" | "rejected" | "uploaded_private" | "retry_wait"
    triggers: list[dict[str, Any]] = field(default_factory=list)
    analysis: dict[str, Any] | None = None
    words: list[dict[str, Any]] = field(default_factory=list)
    upload_results: dict[str, Any] = field(default_factory=dict)
    created_at: str = ""
    updated_at: str = ""
    error: str = ""


@dataclass(frozen=True)
class ClipperStatus:
    """Live telemetry snapshot for the Clipper Review UI."""

    obs_connected: bool
    replay_buffer_active: bool
    mic_connected: bool
    chat_connected: bool
    current_mic_db: float
    shout_threshold_db: float
    chat_msgs_per_10s: int
    current_activity: str
    total_clips: int
