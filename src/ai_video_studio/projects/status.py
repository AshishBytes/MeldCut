"""Pipeline status derived from the project's existing authoritative artifacts."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from ai_video_studio.phase1.services import ResearchService
from ai_video_studio.phase2.services import ScenePlanService
from ai_video_studio.projects.service import ProjectError, ProjectService


class ProjectStatusService:
    """Summarize stages without asserting success for unconfirmed external work."""

    def __init__(self, projects: ProjectService | None = None) -> None:
        self.projects = projects or ProjectService()

    def status(
        self,
        project: Path,
        root: Path = Path("workspaces/projects"),
        *,
        persist: bool = True,
    ) -> dict[str, Any]:
        path = self.projects.validate(project, root)
        manifest = self._read_json(path / "project.json") or {}
        stages = [self._stage("project", "complete", manifest.get("created_at"), ["project.json"])]

        research_status, research_error = self._research(path, project, root)
        stages.append(self._stage(
            "research", research_status, self._mtime(path / "research" / "research.json"),
            self._existing(path, "research/research.json", "research/sources.json"), research_error,
            "Optional: skip research when the supplied script is complete.",
        ))

        approved = path / "scripts" / "approved.json"
        drafts = sorted((path / "scripts").glob("draft-*.json"))
        if approved.is_file():
            narration = self._stage("narration", "complete", self._json_time(approved), ["scripts/approved.json"])
        elif drafts:
            narration = self._stage("narration", "needs_attention", self._json_time(drafts[-1]),
                                    [self._relative(path, drafts[-1])],
                                    "A draft exists but it has not been explicitly approved.")
        else:
            narration = self._stage("narration", "pending", None, [],
                                    "Create a draft, fact-check it, and approve it before production.")
        stages.append(narration)

        audio_status, audio_time, audio_outputs, audio_error = self._audio(path)
        stages.append(self._stage(
            "voiceover", audio_status, audio_time, audio_outputs, audio_error,
            "Generate from the approved script with VoiceStudio, or import narration recorded elsewhere.",
        ))

        plan, scene_error = self._scene_plan(project, root)
        if plan is None:
            stages.append(self._stage("scene_plan", "needs_attention" if scene_error else "pending", None, [],
                                      scene_error or "Create and validate a scene plan from approved narration."))
            stages.append(self._stage("clips", "pending", None, [], "A valid scene plan is required first."))
        else:
            plan_path = path / "scenes" / f"scene-plan-{plan['version']}.json"
            stages.append(self._stage("scene_plan", "complete", plan.get("created_at"),
                                      [self._relative(path, plan_path)]))
            clips = self._clip_status(path, plan)
            stages.append(self._stage("clips", clips["status"], clips["updated_at"], clips["outputs"],
                                      clips["error"], clips["detail"]))

        render = self._render(path)
        stages.append(self._stage("render", render["status"], render["updated_at"], render["outputs"],
                                  render["error"], render["detail"]))
        qa = self._qa(path, render.get("render_id"))
        stages.append(self._stage("validation", qa["status"], qa["updated_at"], qa["outputs"],
                                  qa["error"], qa["detail"]))

        required = [item for item in stages if item["stage_id"] != "research"]
        current = next((item for item in required if item["status"] != "complete"), None)
        snapshot = {
            "project_id": manifest.get("project_id"),
            "project_name": manifest.get("name"),
            "project_path": ".",
            "snapshot_at": datetime.now(timezone.utc).isoformat(),
            "current_stage": current["stage_id"] if current else "complete",
            "stages": stages,
        }
        if persist:
            self._write_snapshot(path / "reports" / "workflow-state.json", snapshot)
        return snapshot

    def _research(self, path: Path, project: Path, root: Path) -> tuple[str, str | None]:
        research = path / "research" / "research.json"
        sources = path / "research" / "sources.json"
        if not research.exists() and not sources.exists():
            return "optional", None
        try:
            ResearchService().validate(project, root)
            return "complete", None
        except (ProjectError, ValueError) as exc:
            return "needs_attention", str(exc)

    def _audio(self, path: Path) -> tuple[str, str | None, list[str], str | None]:
        manifest = self._read_json(path / "audio" / "manifest.json")
        artifacts = manifest.get("artifacts", []) if manifest else []
        if not artifacts:
            log = self._read_json(path / "audio" / "generation-log.json") or {}
            jobs = log.get("jobs", [])
            if jobs:
                job = jobs[-1]
                status = job.get("status")
                if status == "running":
                    return "running", job.get("started_at"), [], "VoiceStudio generation job is still running."
                if status in {"failed", "interrupted", "needs_attention"}:
                    return "needs_attention", job.get("completed_at"), [], job.get("error") or f"Voice generation job ended with status {status}."
            return "pending", None, [], "Generate narration with `studio audio generate` or import it with `studio audio import`."
        artifact = artifacts[-1]
        relative = artifact.get("relative_path")
        media = self._inside(path, relative) if isinstance(relative, str) else None
        outputs = [relative] if isinstance(relative, str) else []
        if media is None or not media.is_file():
            return "needs_attention", artifact.get("created_at"), outputs, "Narration file is missing."
        if self._sha256(media) != artifact.get("sha256"):
            return ("needs_attention", artifact.get("created_at"), outputs,
                    "Imported narration checksum does not match its manifest.")
        approved = path / "scripts" / "approved.json"
        if approved.is_file():
            approved_hash = hashlib.sha256(approved.read_bytes()).hexdigest()
            approved_data = self._read_json(approved) or {}
            if (artifact.get("script_version") != approved_data.get("version")
                    or artifact.get("script_sha256") != approved_hash):
                return ("needs_attention", artifact.get("created_at"), outputs,
                        "Narration is bound to an older or different approved script.")
        inspection = artifact.get("technical_metadata", {}).get("inspection_status")
        if inspection not in {"valid", "valid_with_warnings"}:
            return ("needs_attention", artifact.get("created_at"), outputs,
                    f"Narration is not technically verified (inspection status: {inspection or 'unknown'}).")
        return "complete", artifact.get("created_at"), outputs, None

    @staticmethod
    def _scene_plan(project: Path, root: Path) -> tuple[dict[str, Any] | None, str | None]:
        path = Path(project) if Path(project).is_absolute() else Path(root) / project
        scenes = path / "scenes"
        if not any(scenes.glob("scene-plan-*.json")) and not (scenes / "scene-plan.json").is_file():
            return None, None
        try:
            plan = ScenePlanService().validate(project, root)
            return plan.to_dict(), None
        except (ProjectError, ValueError, OSError) as exc:
            return None, str(exc)

    def _clip_status(self, path: Path, plan: dict[str, Any]) -> dict[str, Any]:
        manifest = self._read_json(path / "assets" / "manifest.json") or {}
        assets = manifest.get("assets", [])
        review_statuses = {}
        for event in manifest.get("events", []):
            if event.get("event") == "reviewed" and isinstance(event.get("asset_id"), str):
                review_statuses[event["asset_id"]] = event.get("review_status")
        outputs: list[str] = []
        errors: list[str] = []
        attention_required = False
        last_time = None
        required = [shot for shot in plan.get("shots", []) if shot.get("asset_source") == "flow_generated"]
        unsupported = [shot for shot in plan.get("shots", []) if shot.get("asset_source") != "flow_generated"]
        for shot in required:
            candidates = [asset for asset in assets if asset.get("shot_id") == shot.get("shot_id")
                          and asset.get("asset_type") == "flow_video"
                          and review_statuses.get(asset.get("asset_id"), asset.get("review_status")) == "approved"]
            if len(candidates) != 1:
                errors.append(f"{shot.get('shot_id')}: expected one approved clip, found {len(candidates)}")
                attention_required = attention_required or len(candidates) > 1
                continue
            asset = candidates[0]
            relative = asset.get("relative_path")
            media = self._inside(path, relative) if isinstance(relative, str) else None
            if not relative or media is None or not media.is_file():
                errors.append(f"{shot.get('shot_id')}: registered clip is missing")
                attention_required = True
                continue
            if asset.get("validation_status") not in {"valid", "valid_with_warnings"}:
                errors.append(f"{shot.get('shot_id')}: clip has not passed technical validation")
                attention_required = True
                continue
            if self._sha256(media) != asset.get("sha256"):
                errors.append(f"{shot.get('shot_id')}: clip checksum is stale")
                attention_required = True
                continue
            outputs.append(relative)
            last_time = asset.get("registered_at") or last_time
        if unsupported:
            sources = sorted({shot.get("asset_source", "unknown") for shot in unsupported})
            errors.append("Current rendering does not support asset sources: " + ", ".join(sources))
            attention_required = True
        if errors:
            return {"status": "needs_attention" if attention_required else "pending", "updated_at": last_time,
                    "outputs": outputs, "error": "; ".join(errors),
                    "detail": "Flow generation/download is manual; clips must be registered and approved."}
        return {"status": "complete", "updated_at": last_time, "outputs": outputs, "error": None,
                "detail": "All required clips are registered, verified, and approved."}

    def _render(self, path: Path) -> dict[str, Any]:
        manifests = []
        for file in (path / "renders").glob("render-*.json"):
            data = self._read_json(file)
            if data:
                manifests.append((file, data))
        if not manifests:
            return {"status": "pending", "updated_at": None, "outputs": [], "error": None,
                    "detail": "Run `studio render execute` after the voiceover and clips are ready."}
        _, render = max(manifests, key=lambda pair: pair[1].get("created_at", ""))
        relative = render.get("output_path")
        output = self._inside(path, relative) if isinstance(relative, str) else None
        updated = render.get("completed_at") or render.get("created_at")
        if render.get("status") == "failed":
            return {"status": "needs_attention", "updated_at": updated, "outputs": [relative] if relative else [],
                    "error": render.get("error") or "Render failed.",
                    "detail": "Correct the reported prerequisite or FFmpeg error, then retry rendering.",
                    "render_id": render.get("render_id")}
        if render.get("status") != "complete" or output is None or not output.is_file():
            return {"status": "needs_attention", "updated_at": updated, "outputs": [relative] if relative else [],
                    "error": "Latest render is incomplete or its output is missing.",
                    "detail": "Check project status and rerun render after fixing the reported issue.",
                    "render_id": render.get("render_id")}
        if self._sha256(output) != render.get("output_sha256"):
            return {"status": "needs_attention", "updated_at": updated, "outputs": [relative],
                    "error": "Rendered output checksum is stale.", "detail": "The output changed after render validation.",
                    "render_id": render.get("render_id")}
        return {"status": "complete", "updated_at": updated, "outputs": [relative], "error": None,
                "detail": None, "render_id": render.get("render_id")}

    def _qa(self, path: Path, render_id: str | None) -> dict[str, Any]:
        if not render_id:
            return {"status": "pending", "updated_at": None, "outputs": [], "error": None,
                    "detail": "A completed current render is required before final QA."}
        files = sorted((path / "qa").glob("qa-*.json"), key=lambda item: item.stat().st_mtime)
        if render_id:
            files = [file for file in files if (self._read_json(file) or {}).get("render_id") == render_id]
        if not files:
            return {"status": "pending", "updated_at": None, "outputs": [], "error": None,
                    "detail": "Run `studio qa validate` for the completed render, then review it manually."}
        file = files[-1]
        report = self._read_json(file) or {}
        valid = report.get("valid") is True
        return {"status": "complete" if valid else "needs_attention", "updated_at": report.get("created_at"),
                "outputs": [self._relative(path, file)],
                "error": None if valid else "Automated QA reported one or more failures.",
                "detail": "Automated checks pass; visual quality and semantic synchronization still need human review."}

    @staticmethod
    def _stage(stage_id: str, status: str, updated_at: str | None, outputs: list[str],
               error: str | None = None, detail: str | None = None) -> dict[str, Any]:
        return {"stage_id": stage_id, "status": status, "updated_at": updated_at,
                "outputs": outputs, "error": error, "detail": detail}

    @staticmethod
    def _read_json(path: Path) -> dict[str, Any] | None:
        try:
            value = json.loads(path.read_text(encoding="utf-8"))
            return value if isinstance(value, dict) else None
        except (OSError, json.JSONDecodeError):
            return None

    @classmethod
    def _json_time(cls, path: Path) -> str | None:
        data = cls._read_json(path)
        value = data.get("created_at") if data else None
        return value if isinstance(value, str) else cls._mtime(path)

    @staticmethod
    def _mtime(path: Path) -> str | None:
        if not path.is_file():
            return None
        return datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).isoformat()

    @staticmethod
    def _existing(path: Path, *relative_paths: str) -> list[str]:
        return [relative for relative in relative_paths if (path / relative).is_file()]

    @staticmethod
    def _relative(path: Path, file: Path) -> str:
        return file.resolve().relative_to(path.resolve()).as_posix()

    @staticmethod
    def _inside(path: Path, relative: str | None) -> Path | None:
        if not relative:
            return None
        candidate = (path / relative).resolve()
        try:
            candidate.relative_to(path.resolve())
        except ValueError:
            return None
        return candidate

    @staticmethod
    def _sha256(path: Path) -> str:
        digest = hashlib.sha256()
        with path.open("rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest()

    @staticmethod
    def _write_snapshot(path: Path, data: dict[str, Any]) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(path.suffix + f".{uuid4().hex}.tmp")
        temporary.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        temporary.replace(path)
