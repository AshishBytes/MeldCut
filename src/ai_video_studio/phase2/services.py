"""Deterministic Phase 2 validation and manual Flow tracking services."""

from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from ai_video_studio.phase1.models import ArtifactValidationError, ScriptVersion
from ai_video_studio.phase1.storage import ArtifactStorage
from ai_video_studio.phase2.models import (
    ContinuityEntry, FlowPromptPackage, GenerationRecord, ScenePlan, Shot,
)
from ai_video_studio.projects.service import ProjectError


class Phase2Error(ProjectError):
    """An expected Phase 2 artifact or workflow error."""


VERSION_PATTERN = re.compile(r"^(?:scene-plan-|prompts-)?([0-9]{3})\.json$")
FILENAME_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
TRANSITIONS: dict[str, set[str]] = {
    "planned": {"ready_for_flow"},
    "ready_for_flow": {"submitted_manually"},
    "submitted_manually": {"generated", "failed"},
    "generated": {"downloaded", "failed"},
    "downloaded": {"reviewing", "failed"},
    "reviewing": {"approved", "rejected", "failed"},
    "approved": set(),
    "rejected": {"retry_pending"},
    "retry_pending": {"ready_for_flow"},
    "failed": {"retry_pending"},
}


def _model_error(exc: ArtifactValidationError, path: Path) -> Phase2Error:
    return Phase2Error(f"Invalid Phase 2 artifact {path}: {exc}")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class Phase2Storage(ArtifactStorage):
    def ensure_directories(self, project: Path, root: Path = Path("workspaces/projects")) -> Path:
        project_path = self.project_path(project, root)
        for relative in ("scenes", "flow", "flow/generation-records", "flow/reviews", "assets/generated", "assets/references"):
            (project_path / relative).mkdir(parents=True, exist_ok=True)
        return project_path

    def replace_json(self, project: Path, relative_path: str, data: dict[str, Any], root: Path = Path("workspaces/projects")) -> Path:
        project_path = self.project_path(project, root)
        path = self._safe_path(project_path, relative_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, temporary_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
                json.dump(data, handle, indent=2)
                handle.write("\n")
            os.replace(temporary_name, path)
        finally:
            if os.path.exists(temporary_name):
                os.unlink(temporary_name)
        return path


def _hash_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _normalize_text(text: str) -> str:
    return " ".join(text.split())


class ScenePlanService:
    def __init__(self, storage: Phase2Storage | None = None) -> None:
        self.storage = storage or Phase2Storage()

    def latest_path(self, project: Path, root: Path = Path("workspaces/projects")) -> Path:
        project_path = self.storage.project_path(project, root)
        candidates = sorted(project_path.glob("scenes/scene-plan-[0-9][0-9][0-9].json"))
        if not candidates:
            raise Phase2Error(f"No versioned scene plan exists in {project_path / 'scenes'}")
        return candidates[-1]

    def read_latest(self, project: Path, root: Path = Path("workspaces/projects")) -> ScenePlan:
        path = self.latest_path(project, root)
        return self.read_path(project, path, root)

    def read_path(self, project: Path, path: Path, root: Path = Path("workspaces/projects")) -> ScenePlan:
        project_path = self.storage.project_path(project, root)
        safe_path = self.storage._safe_path(project_path, str(path.relative_to(project_path)))
        try:
            data = json.loads(safe_path.read_text(encoding="utf-8"))
            return ScenePlan.from_dict(data)
        except json.JSONDecodeError as exc:
            raise Phase2Error(f"Invalid JSON in {safe_path}: {exc.msg}") from exc
        except ArtifactValidationError as exc:
            raise _model_error(exc, safe_path) from exc

    def validate(self, project: Path, root: Path = Path("workspaces/projects")) -> ScenePlan:
        plan = self.read_latest(project, root)
        project_path = self.storage.project_path(project, root)
        approved_path = project_path / "scripts" / "approved.json"
        if not approved_path.is_file():
            raise Phase2Error("Scene plans must be based on scripts/approved.json")
        try:
            approved = ScriptVersion.from_dict(json.loads(approved_path.read_text(encoding="utf-8")))
        except (json.JSONDecodeError, ArtifactValidationError) as exc:
            raise Phase2Error(f"Invalid approved script: {exc}") from exc
        if approved.approval_status != "approved" or approved.workflow_status != "approved":
            raise Phase2Error("Scene plans require an explicitly approved script")
        if plan.project_id != approved.project_id or plan.script_id != approved.script_id or plan.script_version != approved.version:
            raise Phase2Error("Scene plan does not identify the current approved script")
        if plan.script_content_sha256 != _hash_file(approved_path):
            raise Phase2Error("Scene plan is stale because the approved script content changed")
        self._validate_continuity(project_path, plan)
        self._validate_timeline(plan, approved.narration_text)
        return plan

    @staticmethod
    def _validate_continuity(project_path: Path, plan: ScenePlan) -> dict[str, ContinuityEntry]:
        path = project_path / "scenes" / "continuity.json"
        if not path.is_file():
            raise Phase2Error(f"Missing continuity registry: {path}")
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            entries = raw.get("entries")
            if not isinstance(entries, list):
                raise ArtifactValidationError("entries must be an array")
            parsed = [ContinuityEntry.from_dict(item) for item in entries]
        except (json.JSONDecodeError, ArtifactValidationError) as exc:
            raise Phase2Error(f"Invalid continuity registry: {exc}") from exc
        registry = {}
        for entry in parsed:
            if entry.continuity_id in registry:
                raise Phase2Error(f"Duplicate continuity ID: {entry.continuity_id}")
            registry[entry.continuity_id] = entry
        missing = set(plan.continuity_references) - registry.keys()
        missing.update(cid for shot in plan.shots for cid in shot.continuity_ids if cid not in registry)
        if missing:
            raise Phase2Error(f"Missing continuity references: {', '.join(sorted(missing))}")
        return registry

    @staticmethod
    def _validate_timeline(plan: ScenePlan, narration_text: str) -> None:
        shots = sorted(plan.shots, key=lambda shot: shot.order)
        if not shots:
            raise Phase2Error("Scene plan must contain at least one shot")
        if [shot.order for shot in shots] != list(range(1, len(shots) + 1)):
            raise Phase2Error("Shot order must be unique and contiguous starting at 1")
        if abs(shots[0].estimated_start_time) > 0.01:
            raise Phase2Error("Timeline must start at 0 seconds")
        for previous, current in zip(shots, shots[1:]):
            if abs(previous.estimated_end_time - current.estimated_start_time) > 0.01:
                raise Phase2Error("Timeline contains a gap or overlap between shots")
        if abs(shots[-1].estimated_end_time - plan.estimated_total_duration) > 0.01:
            raise Phase2Error("Last shot must end at estimated_total_duration")
        combined = _normalize_text(" ".join(shot.narration_text for shot in shots))
        if combined != _normalize_text(narration_text):
            raise Phase2Error("Shot narration does not cover the approved script exactly")
        section_ids = {section.scene_id for section in plan.narrative_sections}
        if len(section_ids) != len(plan.narrative_sections):
            raise Phase2Error("Narrative section IDs must be unique")
        shot_ids = {shot.shot_id for shot in shots}
        if len(shot_ids) != len(shots):
            raise Phase2Error("Shot IDs must be unique")
        referenced = {shot_id for section in plan.narrative_sections for shot_id in section.shot_ids}
        if referenced != shot_ids:
            raise Phase2Error("Narrative sections must reference every shot exactly")
        for section in plan.narrative_sections:
            if any(next(shot for shot in shots if shot.shot_id == sid).scene_id != section.scene_id for sid in section.shot_ids):
                raise Phase2Error("Section shot references must match the section scene_id")


class FlowPromptService:
    def __init__(self, storage: Phase2Storage | None = None, scene_service: ScenePlanService | None = None) -> None:
        self.storage = storage or Phase2Storage()
        self.scene_service = scene_service or ScenePlanService(self.storage)

    def latest_path(self, project: Path, root: Path = Path("workspaces/projects")) -> Path:
        project_path = self.storage.project_path(project, root)
        candidates = sorted(project_path.glob("flow/prompts-[0-9][0-9][0-9].json"))
        if not candidates:
            raise Phase2Error(f"No versioned Flow prompt package exists in {project_path / 'flow'}")
        return candidates[-1]

    def read_latest(self, project: Path, root: Path = Path("workspaces/projects")) -> FlowPromptPackage:
        path = self.latest_path(project, root)
        project_path = self.storage.project_path(project, root)
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            package = FlowPromptPackage.from_dict(data)
        except json.JSONDecodeError as exc:
            raise Phase2Error(f"Invalid JSON in {path}: {exc.msg}") from exc
        except ArtifactValidationError as exc:
            raise _model_error(exc, path) from exc
        plan = self.scene_service.validate(project_path, root)
        if package.project_id != plan.project_id or package.scene_plan_id != plan.scene_plan_id or package.scene_plan_version != plan.version:
            raise Phase2Error("Prompt package does not identify the current scene plan")
        shot_sources = {shot.shot_id: shot.asset_source for shot in plan.shots}
        shot_ids = set(shot_sources)
        expected_prompt_shots = {shot_id for shot_id, source in shot_sources.items() if source == "flow_generated"}
        prompt_ids: set[str] = set()
        prompt_shots: set[str] = set()
        for prompt in package.prompts:
            if prompt.prompt_id in prompt_ids:
                raise Phase2Error(f"Duplicate prompt ID: {prompt.prompt_id}")
            if prompt.shot_id not in shot_ids:
                raise Phase2Error(f"Prompt references unknown shot: {prompt.shot_id}")
            if shot_sources[prompt.shot_id] != "flow_generated":
                raise Phase2Error(f"Non-generated shot must not have a Flow prompt: {prompt.shot_id}")
            prompt_ids.add(prompt.prompt_id)
            prompt_shots.add(prompt.shot_id)
        if prompt_shots != expected_prompt_shots:
            raise Phase2Error("Prompt package must contain exactly one prompt for each flow_generated shot")
        return package

    def validate(self, project: Path, root: Path = Path("workspaces/projects")) -> FlowPromptPackage:
        return self.read_latest(project, root)

    def generation_status(self, project: Path, root: Path = Path("workspaces/projects")) -> dict[str, Any]:
        project_path = self.storage.project_path(project, root)
        log_path = project_path / "flow" / "generation-log.json"
        if not log_path.is_file():
            return {"records": 0, "reviews": 0, "by_status": {}}
        try:
            data = json.loads(log_path.read_text(encoding="utf-8"))
            records = [GenerationRecord.from_dict(item) for item in data.get("records", [])]
            reviews = data.get("reviews", [])
            transitions = data.get("transitions", [])
            if not isinstance(reviews, list):
                raise ArtifactValidationError("reviews must be an array")
            if not isinstance(transitions, list):
                raise ArtifactValidationError("transitions must be an array")
        except (json.JSONDecodeError, ArtifactValidationError) as exc:
            raise Phase2Error(f"Invalid generation log: {exc}") from exc
        by_status: dict[str, int] = {}
        latest_reviews: dict[str, str] = {}
        for review in reviews:
            if isinstance(review, dict) and isinstance(review.get("shot_id"), str) and isinstance(review.get("status"), str):
                latest_reviews[review["shot_id"]] = review["status"]
        latest_transitions: dict[str, str] = {}
        for transition in transitions:
            if isinstance(transition, dict) and isinstance(transition.get("record_id"), str) and isinstance(transition.get("to_status"), str):
                latest_transitions[transition["record_id"]] = transition["to_status"]
        for record in records:
            effective_status = latest_transitions.get(record.record_id, record.review_status)
            if record.record_id not in latest_transitions:
                effective_status = latest_reviews.get(record.shot_id, effective_status)
            by_status[effective_status] = by_status.get(effective_status, 0) + 1
        return {"records": len(records), "reviews": len(reviews), "transitions": len(transitions), "by_status": by_status}

    def record(self, project: Path, shot_id: str, model: str | None = None, resolution: str | None = None,
               requested_duration: float | None = None, account_alias: str | None = None,
               downloaded_filename: str | None = None, actual_generation_charge: float | None = None,
               notes: str = "", root: Path = Path("workspaces/projects")) -> GenerationRecord:
        package = self.read_latest(project, root)
        prompt = next((item for item in package.prompts if item.shot_id == shot_id), None)
        if prompt is None:
            raise Phase2Error(f"No prompt found for shot: {shot_id}")
        if downloaded_filename is not None and (Path(downloaded_filename).name != downloaded_filename or not FILENAME_PATTERN.fullmatch(downloaded_filename) or Path(downloaded_filename).suffix.lower() not in {".mp4", ".mov", ".webm"}):
            raise Phase2Error("downloaded_filename must be a safe video filename without path separators")
        if requested_duration is not None and (requested_duration <= 0 or isinstance(requested_duration, bool)):
            raise Phase2Error("requested_duration must be positive")
        if actual_generation_charge is not None and (actual_generation_charge < 0 or isinstance(actual_generation_charge, bool)):
            raise Phase2Error("actual_generation_charge must be non-negative")
        project_path = self.storage.ensure_directories(project, root)
        log = self._read_log(project_path)
        shot_records = [item for item in log["records"] if item.get("shot_id") == shot_id]
        prompt_records = [item for item in shot_records if item.get("prompt_version") == prompt.prompt_version]
        prompt_status = self._prompt_status(prompt.generation_status, shot_id, log["transitions"], prompt.prompt_version)
        if prompt_records:
            latest_record = prompt_records[-1]
            current_status = self._record_status(latest_record, log["transitions"])
            if current_status not in {"retry_pending", "ready_for_flow"}:
                raise Phase2Error("A generation record already exists for this shot; use an explicit retry event first")
        elif prompt_status != "ready_for_flow":
            raise Phase2Error(f"Shot must be ready_for_flow before submission; current status is {prompt_status}")
        record = GenerationRecord(str(uuid4()), shot_id, prompt.prompt_id, prompt.prompt_version, model,
                                  resolution, requested_duration, account_alias, _now(), None,
                                  downloaded_filename, actual_generation_charge, "submitted_manually", notes, _now(), "cli")
        log["records"].append(record.__dict__)
        previous_status = self._record_status(prompt_records[-1], log["transitions"]) if prompt_records else prompt_status
        log["transitions"].append(self._transition_event(shot_id, record.record_id, previous_status,
                                                         "submitted_manually", "cli", notes))
        self._write_log(project_path, log)
        return record

    def review(self, project: Path, shot_id: str, status: str, notes: str = "",
               root: Path = Path("workspaces/projects")) -> dict[str, Any]:
        if status not in {"reviewing", "approved", "rejected"}:
            raise Phase2Error("review status must be reviewing, approved, or rejected")
        event = self.transition(project, shot_id, status, notes, "cli", root=root)
        project_path = self.storage.project_path(project, root)
        log = self._read_log(project_path)
        review_event = {"review_id": str(uuid4()), "shot_id": shot_id, "status": status,
                        "notes": notes, "reviewed_at": event["transitioned_at"],
                        "action_source": "cli", "transition_id": event["transition_id"]}
        log["reviews"].append(review_event)
        self._write_log(project_path, log)
        return review_event

    def transition(self, project: Path, shot_id: str, status: str, notes: str = "",
                   action_source: str = "cli", downloaded_filename: str | None = None,
                   root: Path = Path("workspaces/projects")) -> dict[str, Any]:
        if status not in TRANSITIONS:
            raise Phase2Error(f"Unknown generation status: {status}")
        if not action_source.strip():
            raise Phase2Error("action_source must not be empty")
        if status in {"generated", "downloaded", "approved", "rejected", "failed", "retry_pending"} and not notes.strip():
            raise Phase2Error(f"A note is required for {status} transitions")
        if downloaded_filename is not None and (Path(downloaded_filename).name != downloaded_filename or not FILENAME_PATTERN.fullmatch(downloaded_filename) or Path(downloaded_filename).suffix.lower() not in {".mp4", ".mov", ".webm"}):
            raise Phase2Error("downloaded_filename must be a safe video filename without path separators")
        package = self.read_latest(project, root)
        prompt = next((item for item in package.prompts if item.shot_id == shot_id), None)
        if prompt is None:
            raise Phase2Error(f"No prompt found for shot: {shot_id}")
        project_path = self.storage.ensure_directories(project, root)
        log = self._read_log(project_path)
        shot_records = [item for item in log["records"] if item.get("shot_id") == shot_id]
        prompt_records = [item for item in shot_records if item.get("prompt_version") == prompt.prompt_version]
        if not prompt_records:
            current_status = self._prompt_status(prompt.generation_status, shot_id, log["transitions"], prompt.prompt_version)
            if status != "ready_for_flow" or current_status != "planned":
                raise Phase2Error(f"Shot has no generation record; only planned -> ready_for_flow is allowed (current: {current_status})")
            event = self._transition_event(shot_id, None, current_status, status, action_source, notes, prompt_version=prompt.prompt_version)
            log["transitions"].append(event)
            self._write_log(project_path, log)
            return event
        record = prompt_records[-1]
        current_status = self._record_status(record, log["transitions"])
        if status == "downloaded" and current_status != "generated":
            raise Phase2Error("A shot cannot be downloaded before it is generated")
        if status == "reviewing" and current_status != "downloaded":
            raise Phase2Error("A shot cannot enter review before it is downloaded")
        if status not in TRANSITIONS[current_status]:
            raise Phase2Error(f"Invalid generation transition: {current_status} -> {status}")
        if status == "downloaded":
            if not downloaded_filename:
                raise Phase2Error("downloaded requires --downloaded-filename as manual confirmation")
        asset_service = None
        matching = []
        if status in {"approved", "rejected"}:
            from ai_video_studio.assets.service import AssetService
            asset_service = AssetService()
            asset_manifest = asset_service.read_manifest(project, root)
            matching = [asset for asset in asset_manifest.assets
                        if asset.shot_id == shot_id and asset.asset_type == "flow_video"
                        and asset.generation_attempt_id == record.get("record_id")
                        and asset.validation_status in {"valid", "valid_with_warnings"}
                        and (project_path / asset.relative_path).is_file()]
            if status == "approved" and len(matching) != 1:
                raise Phase2Error("A shot cannot be approved until its downloaded Flow asset is registered and validated")
            from ai_video_studio.assets.inspection import sha256_file
            if status == "approved" and sha256_file(project_path / matching[0].relative_path) != matching[0].sha256:
                raise Phase2Error("A shot cannot be approved because its registered Flow asset checksum is stale")
        event = self._transition_event(shot_id, record["record_id"], current_status, status, action_source, notes, downloaded_filename)
        log["transitions"].append(event)
        self._write_log(project_path, log)
        if status in {"approved", "rejected"} and len(matching) == 1:
            asset_service.record_review(project, matching[0].asset_id, status, notes, root)
        return event

    @staticmethod
    def _transition_event(shot_id: str, record_id: str | None, from_status: str, to_status: str,
                          action_source: str, notes: str, downloaded_filename: str | None = None,
                          prompt_version: str | None = None) -> dict[str, Any]:
        event = {"transition_id": str(uuid4()), "shot_id": shot_id, "record_id": record_id,
                "from_status": from_status, "to_status": to_status, "transitioned_at": _now(),
                "action_source": action_source, "notes": notes, "downloaded_filename": downloaded_filename}
        if prompt_version is not None:
            event["prompt_version"] = prompt_version
        return event

    @staticmethod
    def _record_status(record: dict[str, Any], transitions: list[dict[str, Any]]) -> str:
        status = record.get("review_status", "submitted_manually")
        for transition in transitions:
            if transition.get("record_id") == record.get("record_id"):
                status = transition.get("to_status", status)
        return status

    @classmethod
    def _prompt_status(cls, default_status: str, shot_id: str, transitions: list[dict[str, Any]],
                       prompt_version: str | None = None) -> str:
        status = default_status
        for transition in transitions:
            event_version = transition.get("prompt_version")
            version_matches = (event_version == prompt_version if event_version is not None
                               else prompt_version is None or prompt_version == "001")
            if (transition.get("record_id") is None and transition.get("shot_id") == shot_id
                    and version_matches):
                status = transition.get("to_status", status)
        return status

    @staticmethod
    def _read_log(project_path: Path) -> dict[str, list[dict[str, Any]]]:
        path = project_path / "flow" / "generation-log.json"
        if not path.is_file():
            return {"records": [], "reviews": [], "transitions": []}
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise Phase2Error(f"Invalid generation log: {exc.msg}") from exc
        if not isinstance(data, dict) or not isinstance(data.get("records", []), list) or not isinstance(data.get("reviews", []), list) or not isinstance(data.get("transitions", []), list):
            raise Phase2Error("Generation log must contain records, reviews, and transitions arrays")
        return {"records": data.get("records", []), "reviews": data.get("reviews", []), "transitions": data.get("transitions", [])}

    def _write_log(self, project_path: Path, log: dict[str, list[dict[str, Any]]]) -> None:
        self.storage.replace_json(project_path, "flow/generation-log.json", log, project_path.parent.parent)
