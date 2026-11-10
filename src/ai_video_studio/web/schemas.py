"""Request models for the local web API."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, HttpUrl


class StrictRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ProjectCreate(StrictRequest):
    slug: str = Field(min_length=1, max_length=80)
    name: str = Field(min_length=1, max_length=120)
    template: Literal["vertical_explainer", "blank"] = "vertical_explainer"


class ProjectRename(StrictRequest):
    slug: str = Field(min_length=1, max_length=80)
    name: str = Field(min_length=1, max_length=120)


class ProjectDuplicate(StrictRequest):
    slug: str = Field(min_length=1, max_length=80)
    name: str = Field(min_length=1, max_length=120)
    include_original_script: bool = True


class ProjectConfigUpdate(StrictRequest):
    language: str = Field(min_length=2, max_length=16)
    platform_targets: list[str] = Field(min_length=1, max_length=5)


class ScriptBuffer(StrictRequest):
    title: str = Field(min_length=1, max_length=180)
    topic: str = Field(min_length=1, max_length=500)
    narration_text: str = Field(max_length=100_000)
    language: str = Field(default="en", min_length=2, max_length=16)
    audience: str = Field(default="general audience", max_length=240)
    tone: str = Field(default="clear", max_length=120)
    hook: str = Field(default="", max_length=1000)
    updated_at: str | None = Field(default=None, max_length=80)
    version_source: str | None = Field(default=None, max_length=20)


class FactCheckImport(StrictRequest):
    report: dict[str, Any]


class ResearchNotes(StrictRequest):
    content: str = Field(max_length=100_000)


class ResearchSourceCreate(StrictRequest):
    title: str = Field(min_length=1, max_length=240)
    publisher: str = Field(min_length=1, max_length=180)
    url: HttpUrl
    publication_date: str | None = Field(default=None, max_length=40)
    source_type: str = Field(default="web", min_length=1, max_length=80)
    relevant_findings: list[str] = Field(default_factory=list, max_length=40)
    reliability_notes: str = Field(default="", max_length=2000)


class ManualFactCheckClaim(StrictRequest):
    statement: str = Field(min_length=1, max_length=4000)
    status: Literal[
        "verified", "partially_verified", "unsupported", "contradicted", "outdated", "opinion", "requires_human_review"
    ] = "requires_human_review"
    evidence_source_ids: list[str] = Field(default_factory=list, max_length=20)
    notes: str = Field(default="", max_length=2000)
    recommended_correction: str | None = Field(default=None, max_length=4000)


class ManualFactCheck(StrictRequest):
    claims: list[ManualFactCheckClaim] = Field(min_length=1, max_length=100)


class SceneShotInput(StrictRequest):
    scene_title: str = Field(min_length=1, max_length=180)
    narration_text: str = Field(min_length=1, max_length=12_000)
    visual_description: str = Field(min_length=1, max_length=4000)
    camera_framing: str = Field(min_length=1, max_length=240)
    camera_movement: str = Field(min_length=1, max_length=240)
    lighting: str = Field(min_length=1, max_length=240)
    environment: str = Field(min_length=1, max_length=1200)
    importance_score: int = Field(default=6, ge=1, le=10)


class ScenePlanCreate(StrictRequest):
    style_notes: str = Field(min_length=1, max_length=2000)
    shots: list[SceneShotInput] = Field(min_length=1, max_length=200)


class ReviewRequest(StrictRequest):
    status: Literal["approved", "rejected"]
    notes: str = Field(default="", max_length=2000)


class FlowTransition(StrictRequest):
    status: Literal[
        "ready_for_flow", "generated", "downloaded", "retry_pending", "failed", "reviewing"
    ]
    notes: str = Field(default="", max_length=2000)
    downloaded_filename: str | None = Field(default=None, max_length=255)


class FlowRecord(StrictRequest):
    model: str = Field(default="Google Flow", min_length=1, max_length=120)
    resolution: str = Field(default="", max_length=80)
    requested_duration: float | None = Field(default=None, gt=0, le=120)
    notes: str = Field(default="", max_length=2000)


class FlowPromptEdit(StrictRequest):
    prompt_text: str = Field(min_length=1, max_length=20_000)
    negative_prompt: str = Field(default="", max_length=5000)


class AudioGenerate(StrictRequest):
    voice: str | None = Field(default=None, max_length=120)
    model: str | None = Field(default=None, max_length=120)
    speed: float | None = Field(default=None, ge=0.25, le=4)
    guidance_scale: float | None = Field(default=None, ge=0, le=20)
    language: str | None = Field(default=None, max_length=16)
    retries: int = Field(default=2, ge=0, le=8)
    force: bool = False


class AudioMixTrackInput(StrictRequest):
    track_id: str = Field(min_length=1, max_length=80)
    asset_id: str = Field(min_length=36, max_length=36)
    asset_type: Literal["music", "sound_effect"]
    start_seconds: float = Field(default=0, ge=0, le=7200, allow_inf_nan=False)
    source_start_seconds: float = Field(default=0, ge=0, le=7200, allow_inf_nan=False)
    source_end_seconds: float | None = Field(default=None, gt=0, le=7200, allow_inf_nan=False)
    volume: float = Field(default=0.2, ge=0, le=2, allow_inf_nan=False)
    fade_in_seconds: float = Field(default=0, ge=0, le=120, allow_inf_nan=False)
    fade_out_seconds: float = Field(default=0, ge=0, le=120, allow_inf_nan=False)
    loop: bool = False
    muted: bool = False


class AudioMixUpdate(StrictRequest):
    tracks: list[AudioMixTrackInput] = Field(default_factory=list, max_length=30)


class CaptionWordInput(StrictRequest):
    text: str = Field(min_length=1, max_length=200)
    start_seconds: float = Field(ge=0, le=7200, allow_inf_nan=False)
    end_seconds: float = Field(gt=0, le=7200, allow_inf_nan=False)


class CaptionTimingEdit(StrictRequest):
    audio_id: str = Field(min_length=36, max_length=36)
    words: list[CaptionWordInput] = Field(min_length=1, max_length=10_000)


class TimelineEdit(StrictRequest):
    shot_order: list[str] = Field(min_length=1, max_length=200)
    transitions: dict[str, Literal["cut", "fade"]] = Field(default_factory=dict)


class CaptionStyle(StrictRequest):
    fontFamily: str = Field(default="Arial, sans-serif", max_length=120)
    fontSize: int = Field(default=64, ge=24, le=120)
    fontWeight: int = Field(default=800, ge=300, le=900)
    color: str = Field(default="#ffffff", pattern=r"^#[0-9a-fA-F]{6}$")
    highlightColor: str = Field(default="#fbbf24", pattern=r"^#[0-9a-fA-F]{6}$")
    backgroundColor: str = Field(default="rgba(0,0,0,.68)", max_length=64)
    position: Literal["top", "center", "bottom"] = "bottom"
    bottom: int = Field(default=230, ge=0, le=800)
    maxWidth: int = Field(default=900, ge=400, le=1080)
    maxWordsPerCaption: int = Field(default=7, ge=1, le=16)
    maxWordsPerLine: int = Field(default=4, ge=1, le=10)
    lineHeight: float = Field(default=1.12, ge=0.8, le=2)
    padding: int = Field(default=22, ge=0, le=80)
    borderRadius: int = Field(default=18, ge=0, le=80)


class CaptionPresetCreate(StrictRequest):
    name: str = Field(min_length=1, max_length=80)
    style: CaptionStyle


class CaptionPresetUpdate(StrictRequest):
    name: str = Field(min_length=1, max_length=80)
    style: CaptionStyle

