"""Typed data models for Controller Brain and per-channel Page Brains."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class BrainLesson:
    """One recorded lesson (winning pattern, QC rejection, or manual rule)."""

    lesson_id: str
    kind: str  # "win" | "avoid" | "qc_reject" | "rule"
    summary: str
    source: str = "manual"  # "manual" | "qc" | "analytics"
    created_at: str = ""

    def __post_init__(self) -> None:
        if self.kind not in {"win", "avoid", "qc_reject", "rule"}:
            raise ValueError(f"Unsupported lesson kind '{self.kind}'.")
        if not self.summary.strip():
            raise ValueError("BrainLesson summary cannot be empty.")


@dataclass(frozen=True)
class ControllerBrain:
    """Global memory shared across all channels and workflows."""

    schema_version: int = 1
    global_guidelines: tuple[str, ...] = (
        "Target 9:16 vertical (1080x1920, 24 FPS) with clean -14 LUFS audio.",
        "Never publish unverified news or unsupported factual claims.",
        "Keep captions inside safe vertical bounds and never cover the speaker's face.",
        "Cut on natural pauses; never mid-word.",
    )
    anti_strike_rules: tuple[str, ...] = (
        "No misleading metadata, fabricated quotes, or unattributed claims.",
        "Respect platform copyright and community guidelines.",
    )
    default_formats: tuple[str, ...] = ("youtube_shorts", "instagram_reels")
    min_qc_score: float = 6.0
    lessons: tuple[BrainLesson, ...] = ()
    updated_at: str = ""


@dataclass(frozen=True)
class PageBrain:
    """Per-channel memory storing niche, tone, competitors, and learned rules."""

    channel_id: str
    schema_version: int = 1
    niche: str = ""
    target_audience: str = ""
    tone: str = ""
    do_rules: tuple[str, ...] = ()
    avoid_rules: tuple[str, ...] = ()
    winning_hooks: tuple[str, ...] = ()
    competitors: tuple[str, ...] = ()
    covered_topics: tuple[str, ...] = ()
    lessons: tuple[BrainLesson, ...] = field(default_factory=tuple)
    updated_at: str = ""
