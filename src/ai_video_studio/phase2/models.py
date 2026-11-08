"""Typed Phase 2 scene and Flow artifact models."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import date, datetime
import re
from typing import Any, ClassVar
from uuid import UUID, uuid4

from ai_video_studio.phase1.models import ArtifactValidationError


def _required(data: dict[str, Any], name: str) -> Any:
    if name not in data:
        raise ArtifactValidationError(f"Missing required field: {name}")
    return data[name]


def _string(data: dict[str, Any], name: str, non_empty: bool = True) -> str:
    value = _required(data, name)
    if not isinstance(value, str) or (non_empty and not value.strip()):
        raise ArtifactValidationError(f"{name} must be a string")
    return value


def _uuid(data: dict[str, Any], name: str) -> str:
    value = _string(data, name)
    try:
        UUID(value)
    except ValueError as exc:
        raise ArtifactValidationError(f"{name} must be a UUID") from exc
    return value


def _timestamp(data: dict[str, Any], name: str) -> str:
    value = _string(data, name)
    try:
        datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        try:
            date.fromisoformat(value)
        except ValueError as exc:
            raise ArtifactValidationError(f"{name} must be an ISO date or date-time") from exc
    return value


def _strings(data: dict[str, Any], name: str) -> list[str]:
    value = _required(data, name)
    if not isinstance(value, list) or not all(isinstance(item, str) and item.strip() for item in value):
        raise ArtifactValidationError(f"{name} must be an array of strings")
    return value


def _sha256(data: dict[str, Any], name: str) -> str:
    value = _string(data, name)
    if not re.fullmatch(r"[0-9a-fA-F]{64}", value):
        raise ArtifactValidationError(f"{name} must be a SHA-256 hex digest")
    return value.lower()


SHOT_TYPES = {
    "establishing_shot", "wide_shot", "medium_shot", "close_up", "extreme_close_up",
    "aerial_shot", "tracking_shot", "macro_shot", "infographic", "motion_graphic",
    "stock_footage", "generated_video",
}
ASSET_SOURCES = {"flow_generated", "existing_asset", "motion_graphic", "text_overlay", "external_asset"}
GENERATION_STATUSES = {"planned", "ready_for_flow", "submitted_manually", "generated", "downloaded", "reviewing", "approved", "rejected", "retry_pending", "failed"}
QUALITY_TIERS = {"A", "B", "C"}


@dataclass
class ContinuityEntry:
    continuity_id: str
    entity_type: str
    description: str
    attributes: dict[str, str] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ContinuityEntry":
        continuity_id = _string(data, "continuity_id")
        entity_type = _string(data, "entity_type")
        description = _string(data, "description")
        attributes = data.get("attributes", {})
        if not isinstance(attributes, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in attributes.items()):
            raise ArtifactValidationError("continuity attributes must be a string map")
        return cls(continuity_id, entity_type, description, attributes)


@dataclass
class Shot:
    shot_id: str
    scene_id: str
    order: int
    shot_type: str
    asset_source: str
    narration_text: str
    narration_reference: list[str]
    estimated_start_time: float
    estimated_end_time: float
    estimated_duration: float
    timing_confidence: str
    boundary_reason: str
    importance_score: int
    quality_tier: str
    visual_description: str
    camera_framing: str
    camera_movement: str
    lighting: str
    environment: str
    continuity_ids: list[str]
    transition: str
    generation_status: str

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Shot":
        shot_id = _string(data, "shot_id")
        scene_id = _string(data, "scene_id")
        order = _required(data, "order")
        if not isinstance(order, int) or isinstance(order, bool) or order < 1:
            raise ArtifactValidationError("shot order must be a positive integer")
        shot_type = _string(data, "shot_type")
        if shot_type not in SHOT_TYPES:
            raise ArtifactValidationError(f"invalid shot_type: {shot_type}")
        asset_source = _string(data, "asset_source")
        if asset_source not in ASSET_SOURCES:
            raise ArtifactValidationError(f"invalid asset_source: {asset_source}")
        narration_text = _string(data, "narration_text", non_empty=False)
        narration_reference = _strings(data, "narration_reference")
        numbers = {}
        for name in ("estimated_start_time", "estimated_end_time", "estimated_duration"):
            value = _required(data, name)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0:
                raise ArtifactValidationError(f"{name} must be a non-negative number")
            numbers[name] = float(value)
        if numbers["estimated_end_time"] <= numbers["estimated_start_time"]:
            raise ArtifactValidationError("estimated_end_time must be after estimated_start_time")
        if abs((numbers["estimated_end_time"] - numbers["estimated_start_time"]) - numbers["estimated_duration"]) > 0.01:
            raise ArtifactValidationError("estimated_duration must match shot start and end times")
        timing_confidence = _string(data, "timing_confidence")
        boundary_reason = _string(data, "boundary_reason")
        importance = _required(data, "importance_score")
        if not isinstance(importance, int) or isinstance(importance, bool) or not 1 <= importance <= 10:
            raise ArtifactValidationError("importance_score must be an integer from 1 to 10")
        quality_tier = _string(data, "quality_tier")
        if quality_tier not in QUALITY_TIERS:
            raise ArtifactValidationError("quality_tier must be A, B, or C")
        expected_tier = "A" if importance >= 9 else "B" if importance >= 6 else "C"
        if quality_tier != expected_tier:
            raise ArtifactValidationError("quality_tier does not match importance_score")
        for name in ("visual_description", "camera_framing", "camera_movement", "lighting", "environment", "transition"):
            _string(data, name)
        continuity_ids = _strings(data, "continuity_ids")
        generation_status = _string(data, "generation_status")
        if generation_status not in GENERATION_STATUSES:
            raise ArtifactValidationError(f"invalid generation_status: {generation_status}")
        return cls(shot_id, scene_id, order, shot_type, asset_source, narration_text, narration_reference,
                   numbers["estimated_start_time"], numbers["estimated_end_time"], numbers["estimated_duration"],
                   timing_confidence, boundary_reason, importance, quality_tier, data["visual_description"],
                   data["camera_framing"], data["camera_movement"], data["lighting"], data["environment"],
                   continuity_ids, data["transition"], generation_status)


@dataclass
class NarrativeSection:
    scene_id: str
    order: int
    title: str
    narration_text: str
    shot_ids: list[str]
    boundary_reason: str

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "NarrativeSection":
        scene_id = _string(data, "scene_id")
        order = _required(data, "order")
        if not isinstance(order, int) or isinstance(order, bool) or order < 1:
            raise ArtifactValidationError("section order must be a positive integer")
        return cls(scene_id, order, _string(data, "title"), _string(data, "narration_text"),
                   _strings(data, "shot_ids"), _string(data, "boundary_reason"))


@dataclass
class ScenePlan:
    project_id: str
    script_id: str
    script_version: str
    script_content_sha256: str
    scene_plan_id: str
    version: str
    created_at: str
    timing_basis: str
    estimated_total_duration: float
    narrative_sections: list[NarrativeSection]
    shots: list[Shot]
    continuity_references: list[str]
    approval_status: str

    VALID_TIMING_BASES: ClassVar[set[str]] = {"estimated_script", "actual_audio"}
    VALID_APPROVAL: ClassVar[set[str]] = {"pending", "approved", "rejected"}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ScenePlan":
        project_id = _uuid(data, "project_id")
        script_id = _uuid(data, "script_id")
        script_version = _string(data, "script_version")
        script_hash = _sha256(data, "script_content_sha256")
        scene_plan_id = _uuid(data, "scene_plan_id")
        version = _string(data, "version")
        created_at = _timestamp(data, "created_at")
        timing_basis = _string(data, "timing_basis")
        if timing_basis not in cls.VALID_TIMING_BASES:
            raise ArtifactValidationError("timing_basis must be estimated_script or actual_audio")
        total = _required(data, "estimated_total_duration")
        if isinstance(total, bool) or not isinstance(total, (int, float)) or total <= 0:
            raise ArtifactValidationError("estimated_total_duration must be positive")
        raw_sections = _required(data, "narrative_sections")
        raw_shots = _required(data, "shots")
        if not isinstance(raw_sections, list) or not all(isinstance(item, dict) for item in raw_sections):
            raise ArtifactValidationError("narrative_sections must be an array of objects")
        if not isinstance(raw_shots, list) or not all(isinstance(item, dict) for item in raw_shots):
            raise ArtifactValidationError("shots must be an array of objects")
        sections = [NarrativeSection.from_dict(item) for item in raw_sections]
        shots = [Shot.from_dict(item) for item in raw_shots]
        continuity = _strings(data, "continuity_references")
        approval = _string(data, "approval_status")
        if approval not in cls.VALID_APPROVAL:
            raise ArtifactValidationError("invalid scene-plan approval_status")
        return cls(project_id, script_id, script_version, script_hash, scene_plan_id, version, created_at,
                   timing_basis, float(total), sections, shots, continuity, approval)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class FlowPrompt:
    prompt_id: str
    project_id: str
    scene_id: str
    shot_id: str
    prompt_version: str
    prompt_text: str
    negative_prompt: str | None
    aspect_ratio: str
    requested_resolution: str | None
    model_or_generation_mode: str | None
    estimated_duration: float
    reference_assets: list[str]
    continuity_instructions: list[str]
    importance_score: int
    quality_tier: str
    generation_status: str

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "FlowPrompt":
        prompt_id = _uuid(data, "prompt_id")
        project_id = _uuid(data, "project_id")
        scene_id = _string(data, "scene_id")
        shot_id = _string(data, "shot_id")
        prompt_version = _string(data, "prompt_version")
        prompt_text = _string(data, "prompt_text")
        negative = data.get("negative_prompt")
        if negative is not None and not isinstance(negative, str):
            raise ArtifactValidationError("negative_prompt must be a string or null")
        if data.get("aspect_ratio") != "9:16":
            raise ArtifactValidationError("aspect_ratio must be 9:16")
        resolution = data.get("requested_resolution")
        if resolution is not None and not isinstance(resolution, str):
            raise ArtifactValidationError("requested_resolution must be a string or null")
        model = data.get("model_or_generation_mode")
        if model is not None and not isinstance(model, str):
            raise ArtifactValidationError("model_or_generation_mode must be a string or null")
        duration = _required(data, "estimated_duration")
        if isinstance(duration, bool) or not isinstance(duration, (int, float)) or duration <= 0:
            raise ArtifactValidationError("estimated_duration must be positive")
        importance = _required(data, "importance_score")
        if not isinstance(importance, int) or not 1 <= importance <= 10:
            raise ArtifactValidationError("importance_score must be from 1 to 10")
        tier = _string(data, "quality_tier")
        if tier not in QUALITY_TIERS or tier != ("A" if importance >= 9 else "B" if importance >= 6 else "C"):
            raise ArtifactValidationError("quality_tier does not match importance_score")
        status = _string(data, "generation_status")
        if status not in GENERATION_STATUSES:
            raise ArtifactValidationError("invalid generation_status")
        return cls(prompt_id, project_id, scene_id, shot_id, prompt_version, prompt_text, negative,
                   data["aspect_ratio"], resolution, model, float(duration), _strings(data, "reference_assets"),
                   _strings(data, "continuity_instructions"), importance, tier, status)


@dataclass
class FlowPromptPackage:
    prompt_package_id: str
    project_id: str
    scene_plan_id: str
    scene_plan_version: str
    version: str
    created_at: str
    prompts: list[FlowPrompt]

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "FlowPromptPackage":
        package_id = _uuid(data, "prompt_package_id")
        project_id = _uuid(data, "project_id")
        scene_plan_id = _uuid(data, "scene_plan_id")
        scene_plan_version = _string(data, "scene_plan_version")
        version = _string(data, "version")
        created_at = _timestamp(data, "created_at")
        raw_prompts = _required(data, "prompts")
        if not isinstance(raw_prompts, list) or not all(isinstance(item, dict) for item in raw_prompts):
            raise ArtifactValidationError("prompts must be an array of objects")
        prompts = [FlowPrompt.from_dict(item) for item in raw_prompts]
        return cls(package_id, project_id, scene_plan_id, scene_plan_version, version, created_at, prompts)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class GenerationRecord:
    record_id: str
    shot_id: str
    prompt_id: str
    prompt_version: str
    model: str | None
    resolution: str | None
    requested_duration: float | None
    account_alias: str | None
    submission_date: str | None
    download_date: str | None
    downloaded_filename: str | None
    actual_generation_charge: float | None
    review_status: str
    notes: str
    recorded_at: str | None = None
    action_source: str = "cli"

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "GenerationRecord":
        record_id = _uuid(data, "record_id")
        for name in ("shot_id", "prompt_id", "prompt_version"):
            _string(data, name)
        for name in ("model", "resolution", "account_alias", "submission_date", "download_date", "downloaded_filename"):
            if data.get(name) is not None and not isinstance(data[name], str):
                raise ArtifactValidationError(f"{name} must be a string or null")
        for name in ("requested_duration", "actual_generation_charge"):
            value = data.get(name)
            if value is not None and (isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0):
                raise ArtifactValidationError(f"{name} must be a non-negative number or null")
        review = _string(data, "review_status")
        if review not in GENERATION_STATUSES:
            raise ArtifactValidationError("invalid review_status")
        notes = data.get("notes", "")
        if not isinstance(notes, str):
            raise ArtifactValidationError("notes must be a string")
        recorded_at = data.get("recorded_at")
        if recorded_at is not None:
            _timestamp(data, "recorded_at")
        action_source = data.get("action_source", "cli")
        if not isinstance(action_source, str) or not action_source.strip():
            raise ArtifactValidationError("action_source must be a non-empty string")
        return cls(record_id, data["shot_id"], data["prompt_id"], data["prompt_version"], data.get("model"),
                   data.get("resolution"), data.get("requested_duration"), data.get("account_alias"),
                   data.get("submission_date"), data.get("download_date"), data.get("downloaded_filename"),
                   data.get("actual_generation_charge"), review, notes, recorded_at, action_source)
