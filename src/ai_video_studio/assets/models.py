from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any
from uuid import UUID, uuid4

from ai_video_studio.phase1.models import ArtifactValidationError

ASSET_TYPES = {"flow_video", "reference_image", "stock_footage", "motion_graphic", "narration_audio", "music", "sound_effect", "thumbnail", "other"}
ASSET_SOURCES = {"flow_generated", "tts_generated", "reference", "stock", "motion_graphic", "manual_upload", "external"}
VALIDATION_STATUSES = {"valid", "valid_with_warnings", "invalid", "missing", "uninspectable"}
REVIEW_STATUSES = {"unreviewed", "approved", "rejected"}

def _str(data: dict[str, Any], key: str, required: bool = True) -> str | None:
    value = data.get(key)
    if required and (not isinstance(value, str) or not value.strip()):
        raise ArtifactValidationError(f"{key} must be a non-empty string")
    if value is not None and not isinstance(value, str):
        raise ArtifactValidationError(f"{key} must be a string or null")
    return value

@dataclass
class AssetRecord:
    asset_id: str
    project_id: str
    shot_id: str | None
    scene_id: str | None
    asset_type: str
    original_filename: str
    stored_filename: str
    relative_path: str
    file_size: int
    sha256: str
    mime_type: str | None
    extension: str
    registered_at: str
    asset_source: str
    generation_attempt_id: str | None = None
    prompt_id: str | None = None
    prompt_version: str | None = None
    validation_status: str = "uninspectable"
    review_status: str = "unreviewed"
    metadata: dict[str, Any] = field(default_factory=dict)
    notes: str = ""

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "AssetRecord":
        for key in ("asset_id", "project_id"):
            value = _str(data, key)
            try: UUID(value or "")
            except ValueError as exc: raise ArtifactValidationError(f"{key} must be a UUID") from exc
        asset_type = _str(data, "asset_type")
        if asset_type not in ASSET_TYPES: raise ArtifactValidationError("invalid asset_type")
        source = _str(data, "asset_source")
        if source not in ASSET_SOURCES: raise ArtifactValidationError("invalid asset_source")
        validation = _str(data, "validation_status")
        if validation not in VALIDATION_STATUSES: raise ArtifactValidationError("invalid validation_status")
        review = _str(data, "review_status")
        if review not in REVIEW_STATUSES: raise ArtifactValidationError("invalid review_status")
        size = data.get("file_size")
        if not isinstance(size, int) or isinstance(size, bool) or size < 0: raise ArtifactValidationError("file_size must be a non-negative integer")
        digest = _str(data, "sha256")
        if len(digest or "") != 64 or any(c not in "0123456789abcdefABCDEF" for c in digest or ""): raise ArtifactValidationError("sha256 must be a SHA-256 hex digest")
        metadata = data.get("metadata", {})
        if not isinstance(metadata, dict): raise ArtifactValidationError("metadata must be an object")
        return cls(asset_id=data["asset_id"], project_id=data["project_id"], shot_id=_str(data, "shot_id", False), scene_id=_str(data, "scene_id", False), asset_type=asset_type, original_filename=_str(data, "original_filename") or "", stored_filename=_str(data, "stored_filename") or "", relative_path=_str(data, "relative_path") or "", file_size=size, sha256=(digest or "").lower(), mime_type=_str(data, "mime_type", False), extension=_str(data, "extension") or "", registered_at=_str(data, "registered_at") or "", asset_source=source, generation_attempt_id=_str(data, "generation_attempt_id", False), prompt_id=_str(data, "prompt_id", False), prompt_version=_str(data, "prompt_version", False), validation_status=validation, review_status=review, metadata=metadata, notes=_str(data, "notes", False) or "")

    def to_dict(self) -> dict[str, Any]: return asdict(self)

@dataclass
class AssetManifest:
    schema_version: int = 1
    manifest_version: int = 1
    assets: list[AssetRecord] = field(default_factory=list)
    events: list[dict[str, Any]] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "AssetManifest":
        raw = data.get("assets", [])
        if not isinstance(raw, list) or not all(isinstance(v, dict) for v in raw): raise ArtifactValidationError("assets must be an array of objects")
        return cls(int(data.get("schema_version", 1)), int(data.get("manifest_version", 1)), [AssetRecord.from_dict(v) for v in raw], data.get("events", []))

    def to_dict(self) -> dict[str, Any]:
        return {"schema_version": self.schema_version, "manifest_version": self.manifest_version, "assets": [a.to_dict() for a in self.assets], "events": self.events}
