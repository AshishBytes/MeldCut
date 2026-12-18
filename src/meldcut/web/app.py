"""FastAPI application for the local AI Video Studio browser workspace."""

from __future__ import annotations

import asyncio
import hashlib
import json
import mimetypes
import os
import re
import shutil
import tempfile
import threading
import zipfile
from dataclasses import asdict, is_dataclass, replace
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any
from uuid import uuid4

from fastapi import FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from meldcut.assets.service import AssetService
from meldcut.analytics.service import AnalyticsService
from meldcut.assets.inspection import sha256_file
from meldcut.autopilot.service import AutopilotService
from meldcut.brain.models import ControllerBrain, PageBrain
from meldcut.brain.service import BrainService
from meldcut.channels.registry import ChannelProfile, ChannelRegistry, UploadPolicy, load_channels, save_channels
from meldcut.clipper.service import ClipperService
from meldcut.core.config import ConfigError, get_env_with_legacy
from meldcut.core.doctor import run_doctor
from meldcut.editor.service import EditorService
from meldcut.providers.config import TaskRoute, load_ai_providers, save_ai_providers
from meldcut.publishing.service import DistributionService
from meldcut.qc.controller import QCCheckInput, QCController
from meldcut.research.radar import TrendRadarService
from meldcut.phase1.duration import estimate_duration
from meldcut.phase1.models import FactCheckClaim, FactCheckReport, ResearchPackage, ScriptVersion, SourceReference
from meldcut.phase1.services import (
    FactCheckService, ResearchService, ScriptService,
)
from meldcut.phase1.storage import ArtifactStorage
from meldcut.phase2.models import FlowPromptPackage
from meldcut.phase2.services import FlowPromptService, ScenePlanService
from meldcut.phase4.service import AudioService
from meldcut.phase5b.service import SubtitleService
from meldcut.phase5a.service import RenderService
from meldcut.phase5a.audio_mix import resolve_audio_mix
from meldcut.integrations.remotion import (
    generate_captions, pycaps_status, remotion_status, render as remotion_render,
    validate_output as remotion_validate,
)
from meldcut.projects.models import ProjectManifest
from meldcut.projects.service import (
    MANIFEST_FILENAME, SLUG_PATTERN, ProjectError, ProjectService,
)
from meldcut.projects.status import ProjectStatusService

from meldcut.web.jobs import JobManager
from meldcut.web.schemas import (
    AudioGenerate, AudioMixUpdate, CaptionPresetCreate, CaptionPresetUpdate, CaptionStyle, CaptionTimingEdit, FactCheckImport, FlowPromptEdit, FlowRecord, FlowTransition,
    ManualFactCheck, ResearchSourceCreate,
    ProjectConfigUpdate, ProjectCreate, ProjectDuplicate, ProjectRename, ReviewRequest,
    ResearchNotes, ScenePlanCreate, ScriptBuffer, TimelineEdit,
)


REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_PROJECTS_ROOT = REPO_ROOT / "workspaces" / "projects"
MAX_UPLOAD_BYTES = 2 * 1024 * 1024 * 1024
MAX_IMPORT_BYTES = 12 * 1024 * 1024 * 1024
ACTIVE_JOB_STATES = {"queued", "running"}
TERMINAL_JOB_STATES = {"complete", "failed", "interrupted", "cancelled"}
WEB_STATIC = REPO_ROOT / "web" / "dist"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _jsonable(value: Any) -> Any:
    if is_dataclass(value):
        return asdict(value)
    if hasattr(value, "model_dump"):
        return value.model_dump()
    if isinstance(value, Path):
        return str(value)
    return value


def _write_json_atomic(path: Path, value: Any, *, exclusive: bool = False) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    if exclusive and path.exists():
        raise ProjectError(f"Refusing to overwrite existing artifact: {path.name}")
    temporary = path.with_name(f".{path.name}.{uuid4().hex}.tmp")
    try:
        with temporary.open("x", encoding="utf-8", newline="\n") as handle:
            json.dump(value, handle, indent=2, ensure_ascii=False, default=str)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        if exclusive:
            try:
                os.link(temporary, path)
            except FileExistsError as exc:
                raise ProjectError(f"Refusing to overwrite existing artifact: {path.name}") from exc
            temporary.unlink()
        else:
            os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)
    return path


def _read_json(path: Path, fallback: Any = None) -> Any:
    if not path.is_file():
        return fallback
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ProjectError(f"Could not read JSON artifact {path.name}: {exc}") from exc


def _dataclass_dict(value: Any) -> dict[str, Any]:
    return asdict(value) if is_dataclass(value) else value


class WebServices:
    """Shared filesystem root and existing deterministic service instances."""

    def __init__(self, projects_root: Path) -> None:
        self.projects_root = Path(projects_root).expanduser().resolve()
        self.projects_root.mkdir(parents=True, exist_ok=True)
        self.project_service = ProjectService()
        self.status_service = ProjectStatusService(self.project_service)
        self.scripts = ScriptService()
        self.fact_checks = FactCheckService()
        self.research = ResearchService()
        self.scenes = ScenePlanService()
        self.flow = FlowPromptService()
        self.assets = AssetService()
        self.audio = AudioService()
        self.subtitles = SubtitleService()
        self.renderer = RenderService()
        database_root = self.projects_root.parent / ".studio-web"
        self.jobs = JobManager(database_root / "jobs.sqlite3")
        self.presets_path = database_root / "presets.json"
        self.preset_lock = threading.RLock()

    def project(self, slug: str) -> Path:
        if not SLUG_PATTERN.fullmatch(slug):
            raise HTTPException(status_code=400, detail="Project slug is invalid")
        try:
            return self.project_service.validate(Path(slug), self.projects_root)
        except ProjectError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    def manifest(self, project_path: Path) -> dict[str, Any]:
        data = _read_json(project_path / MANIFEST_FILENAME)
        if not isinstance(data, dict):
            raise HTTPException(status_code=500, detail="Project manifest is not an object")
        return data

    def workflow_for_browser(
        self, slug: str, project_path: Path, validated_output: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Include an existing validated output without inventing a CLI render manifest or QA report."""
        workflow = self.status_service.status(Path(slug), self.projects_root, persist=False)
        render_stage = next((item for item in workflow["stages"] if item["stage_id"] == "render"), None)
        if not render_stage or render_stage["status"] != "pending":
            return workflow
        render_manifests = list((project_path / "renders").glob("render-*.json"))
        if render_manifests:
            return workflow
        if validated_output is None:
            output_files = sorted(
                (project_path / "outputs").glob("*.mp4"), key=lambda item: item.stat().st_mtime,
            ) if (project_path / "outputs").is_dir() else []
            for output_file in reversed(output_files):
                try:
                    validation = remotion_validate(output_file)
                except Exception:
                    continue
                if validation.get("valid"):
                    validated_output = {
                        "filename": output_file.name,
                        "modified_at": datetime.fromtimestamp(output_file.stat().st_mtime, timezone.utc).isoformat(),
                    }
                    break
        if not validated_output:
            return workflow
        relative = f"outputs/{validated_output['filename']}"
        render_stage.update({
            "status": "complete", "updated_at": validated_output.get("modified_at"),
            "outputs": [relative], "error": None,
            "detail": "An existing output passes technical profile validation; no render manifest was recorded.",
        })
        validation_stage = next((item for item in workflow["stages"] if item["stage_id"] == "validation"), None)
        if validation_stage and validation_stage["status"] == "pending":
            validation_stage["detail"] = (
                "The video passes stream and profile checks. A versioned QA report is not present; "
                "visual and audio review remains open."
            )
        required = [item for item in workflow["stages"] if item["stage_id"] != "research"]
        current = next((item for item in required if item["status"] != "complete"), None)
        workflow["current_stage"] = current["stage_id"] if current else "complete"
        return workflow


def create_app(projects_root: Path | None = None) -> FastAPI:
    root = projects_root or Path(get_env_with_legacy("MELDCUT_PROJECTS", "AI_VIDEO_STUDIO_PROJECTS", str(DEFAULT_PROJECTS_ROOT)))
    services = WebServices(root)
    app = FastAPI(title="MeldCut", version="0.2.0")
    app.state.services = services
    app.state.jobs = services.jobs

    @app.exception_handler(ProjectError)
    async def project_error_handler(_request, exc: ProjectError):
        return JSONResponse(status_code=400, content={"detail": str(exc)})

    @app.get("/api/health")
    def health() -> dict[str, Any]:
        return {
            "application": "MeldCut",
            "status": "ready",
            "workspace_root": str(services.projects_root),
            "providers": {
                "voicestudio": services.audio.provider_status(),
                "pycaps": pycaps_status(),
                "remotion": remotion_status(),
                "flow": {"available": False, "mode": "manual browser workflow"},
            },
        }

    @app.get("/api/doctor")
    def doctor() -> dict[str, Any]:
        return run_doctor().to_dict()

    @app.get("/api/ai-providers")
    def ai_providers() -> dict[str, Any]:
        try:
            registry = load_ai_providers()
        except ConfigError as exc:
            raise HTTPException(status_code=500, detail=str(exc)) from exc
        return {
            "schema_version": registry.schema_version,
            "retry_backoff_minutes": list(registry.retry_backoff_minutes),
            "task_routes": {k: asdict(v) for k, v in registry.task_routes.items()},
            "providers": {
                name: {**asdict(cfg), "configured": cfg.is_configured()}
                for name, cfg in registry.providers.items()
            },
        }

    @app.put("/api/ai-providers")
    def update_ai_providers(payload: dict[str, Any]) -> dict[str, Any]:
        try:
            registry = load_ai_providers()
            routes = dict(registry.task_routes)
            for task, route_obj in (payload.get("task_routes") or {}).items():
                if isinstance(route_obj, dict) and route_obj.get("provider"):
                    prov = str(route_obj["provider"])
                    model = str(route_obj.get("model") or registry.providers[prov].default_model)
                    routes[task] = TaskRoute(task=task, provider=prov, model=model)
            providers = dict(registry.providers)
            for name, enabled in (payload.get("enabled") or {}).items():
                if name in providers:
                    providers[name] = replace(providers[name], enabled=bool(enabled))
            updated = replace(registry, task_routes=routes, providers=providers)
            save_ai_providers(updated)
            return ai_providers()
        except (ConfigError, KeyError) as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @app.get("/api/channels")
    def list_channels() -> dict[str, Any]:
        try:
            registry = load_channels()
        except ConfigError as exc:
            raise HTTPException(status_code=500, detail=str(exc)) from exc
        return {
            "schema_version": registry.schema_version,
            "channels": [
                {**asdict(ch), "target_platforms": list(ch.target_platforms)}
                for ch in registry.channels.values()
            ],
        }

    @app.post("/api/channels", status_code=201)
    def upsert_channel(payload: dict[str, Any]) -> dict[str, Any]:
        try:
            registry = load_channels()
            cid = str(payload.get("channel_id", "")).strip()
            existing = registry.channels.get(cid)
            policy_raw = payload.get("upload_policy") or {}
            policy = UploadPolicy(
                privacy=str(policy_raw.get("privacy", existing.upload_policy.privacy if existing else "private")),
                min_score=float(policy_raw.get("min_score", existing.upload_policy.min_score if existing else 6.0)),
                max_daily_uploads=int(policy_raw.get("max_daily_uploads", existing.upload_policy.max_daily_uploads if existing else 70)),
                bandwidth_cap_mbps=float(policy_raw.get("bandwidth_cap_mbps", existing.upload_policy.bandwidth_cap_mbps if existing else 6.0)),
                require_human_review=bool(policy_raw.get("require_human_review", True)),
            )
            profile = ChannelProfile(
                channel_id=cid,
                name=str(payload.get("name", existing.name if existing else cid)),
                handle=str(payload.get("handle", existing.handle if existing else f"@{cid}")),
                language=str(payload.get("language", existing.language if existing else "English")),
                caption_language=str(payload.get("caption_language", existing.caption_language if existing else "English")),
                style_rules_path=str(payload.get("style_rules_path", existing.style_rules_path if existing else "")),
                caption_preset=str(payload.get("caption_preset", existing.caption_preset if existing else "default")),
                facecam_crop=existing.facecam_crop if existing else None,
                target_platforms=tuple(payload.get("target_platforms") or (existing.target_platforms if existing else ["youtube_shorts"])),
                upload_policy=policy,
                enabled=bool(payload.get("enabled", True)),
            )
            channels = dict(registry.channels)
            channels[cid] = profile
            save_channels(ChannelRegistry(schema_version=registry.schema_version, channels=channels))
            return {**asdict(profile), "target_platforms": list(profile.target_platforms)}
        except (ConfigError, ValueError) as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    brain_service = BrainService()

    def _serialize_controller_brain(brain: ControllerBrain) -> dict[str, Any]:
        return {
            "schema_version": brain.schema_version,
            "global_guidelines": list(brain.global_guidelines),
            "anti_strike_rules": list(brain.anti_strike_rules),
            "default_formats": list(brain.default_formats),
            "min_qc_score": brain.min_qc_score,
            "lessons": [asdict(lsn) for lsn in brain.lessons],
            "updated_at": brain.updated_at,
        }

    def _serialize_page_brain(page: PageBrain) -> dict[str, Any]:
        return {
            "channel_id": page.channel_id,
            "schema_version": page.schema_version,
            "niche": page.niche,
            "target_audience": page.target_audience,
            "tone": page.tone,
            "do_rules": list(page.do_rules),
            "avoid_rules": list(page.avoid_rules),
            "winning_hooks": list(page.winning_hooks),
            "competitors": list(page.competitors),
            "covered_topics": list(page.covered_topics),
            "lessons": [asdict(lsn) for lsn in page.lessons],
            "updated_at": page.updated_at,
        }

    @app.get("/api/brain/controller")
    def get_controller_brain() -> dict[str, Any]:
        return _serialize_controller_brain(brain_service.load_controller())

    @app.put("/api/brain/controller")
    def update_controller_brain(payload: dict[str, Any]) -> dict[str, Any]:
        try:
            current = brain_service.load_controller()
            updated = ControllerBrain(
                schema_version=current.schema_version,
                global_guidelines=tuple(str(x).strip() for x in payload.get("global_guidelines", current.global_guidelines) if str(x).strip()),
                anti_strike_rules=tuple(str(x).strip() for x in payload.get("anti_strike_rules", current.anti_strike_rules) if str(x).strip()),
                default_formats=tuple(str(x).strip() for x in payload.get("default_formats", current.default_formats) if str(x).strip()),
                min_qc_score=float(payload.get("min_qc_score", current.min_qc_score)),
                lessons=current.lessons,
                updated_at=current.updated_at,
            )
            return _serialize_controller_brain(brain_service.save_controller(updated))
        except (ValueError, ProjectError) as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @app.post("/api/brain/controller/lessons", status_code=201)
    def add_controller_lesson(payload: dict[str, Any]) -> dict[str, Any]:
        try:
            saved = brain_service.add_controller_lesson(
                kind=str(payload.get("kind", "rule")),
                summary=str(payload.get("summary", "")),
                source=str(payload.get("source", "manual")),
            )
            return _serialize_controller_brain(saved)
        except (ValueError, ProjectError) as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @app.get("/api/brain/pages")
    def list_page_brains() -> dict[str, Any]:
        return {"pages": [_serialize_page_brain(p) for p in brain_service.list_pages()]}

    @app.get("/api/brain/pages/{channel_id}")
    def get_page_brain(channel_id: str) -> dict[str, Any]:
        try:
            return _serialize_page_brain(brain_service.load_page(channel_id))
        except ProjectError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @app.put("/api/brain/pages/{channel_id}")
    def update_page_brain(channel_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        try:
            current = brain_service.load_page(channel_id)
            updated = PageBrain(
                channel_id=current.channel_id,
                schema_version=current.schema_version,
                niche=str(payload.get("niche", current.niche)),
                target_audience=str(payload.get("target_audience", current.target_audience)),
                tone=str(payload.get("tone", current.tone)),
                do_rules=tuple(str(x).strip() for x in payload.get("do_rules", current.do_rules) if str(x).strip()),
                avoid_rules=tuple(str(x).strip() for x in payload.get("avoid_rules", current.avoid_rules) if str(x).strip()),
                winning_hooks=tuple(str(x).strip() for x in payload.get("winning_hooks", current.winning_hooks) if str(x).strip()),
                competitors=tuple(str(x).strip() for x in payload.get("competitors", current.competitors) if str(x).strip()),
                covered_topics=tuple(str(x).strip() for x in payload.get("covered_topics", current.covered_topics) if str(x).strip()),
                lessons=current.lessons,
                updated_at=current.updated_at,
            )
            return _serialize_page_brain(brain_service.save_page(updated))
        except (ValueError, ProjectError) as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @app.post("/api/brain/pages/{channel_id}/lessons", status_code=201)
    def add_page_lesson(channel_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        try:
            saved = brain_service.add_page_lesson(
                channel_id,
                kind=str(payload.get("kind", "rule")),
                summary=str(payload.get("summary", "")),
                source=str(payload.get("source", "manual")),
            )
            return _serialize_page_brain(saved)
        except (ValueError, ProjectError) as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @app.get("/api/brain/pages/{channel_id}/context")
    def get_page_brain_context(channel_id: str, task: str = "") -> dict[str, Any]:
        try:
            return {
                "channel_id": channel_id,
                "task": task,
                "context": brain_service.compose_prompt_context(channel_id, task=task),
            }
        except ProjectError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    radar_service = TrendRadarService()
    qc_controller = QCController()
    autopilot_service = AutopilotService()
    analytics_service = AnalyticsService()

    @app.get("/api/research/ideas/{channel_id}")
    def list_radar_ideas(channel_id: str) -> dict[str, Any]:
        try:
            ideas = radar_service.list_ideas(channel_id)
            return {"ideas": [{**asdict(i), "source_urls": list(i.source_urls)} for i in ideas]}
        except ProjectError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @app.post("/api/research/radar/{channel_id}", status_code=201)
    def run_radar(channel_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        try:
            added = radar_service.collect(
                channel_id,
                query=str(payload.get("query", "")),
                subreddit=str(payload.get("subreddit", "")),
                include_youtube=bool(payload.get("include_youtube", False)),
                include_news=bool(payload.get("include_news", True)),
                limit=int(payload.get("limit", 10)),
            )
            return {"added": [{**asdict(i), "source_urls": list(i.source_urls)} for i in added]}
        except (ProjectError, ValueError) as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @app.post("/api/research/ideas/{channel_id}/import", status_code=201)
    def import_radar_ideas(channel_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        try:
            added = radar_service.import_csv_or_links(
                channel_id,
                csv_text=str(payload.get("csv_text", "")),
                links=[str(x) for x in payload.get("links", [])],
            )
            return {"added": [{**asdict(i), "source_urls": list(i.source_urls)} for i in added]}
        except ProjectError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @app.post("/api/qc/check")
    def run_qc_check(payload: dict[str, Any]) -> dict[str, Any]:
        try:
            res = qc_controller.evaluate(
                QCCheckInput(
                    channel_id=str(payload.get("channel_id", "default")),
                    title=str(payload.get("title", "")),
                    score=float(payload.get("score", 0.0)),
                    summary=str(payload.get("summary", "")),
                    media_path=str(payload.get("media_path", "")),
                    source_urls=tuple(str(x) for x in payload.get("source_urls", [])),
                    requires_fact_check=bool(payload.get("requires_fact_check", False)),
                    fact_check_verified=bool(payload.get("fact_check_verified", False)),
                    technical_valid=payload.get("technical_valid"),
                )
            )
            return res.to_dict()
        except (ProjectError, ValueError) as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @app.get("/api/autopilot/matrix")
    def autopilot_matrix() -> dict[str, Any]:
        return autopilot_service.matrix()

    @app.get("/api/autopilot/items")
    def autopilot_list_items(channel_id: str = "") -> dict[str, Any]:
        return {"items": [asdict(i) for i in autopilot_service.list_items(channel_id)]}

    @app.post("/api/autopilot/items", status_code=201)
    def autopilot_enqueue(payload: dict[str, Any]) -> dict[str, Any]:
        try:
            item = autopilot_service.enqueue(
                channel_id=str(payload.get("channel_id", "default")),
                title=str(payload.get("title", "")),
                platform=str(payload.get("platform", "youtube_shorts")),
                stage=str(payload.get("stage", "idea")),
                idea_id=str(payload.get("idea_id", "")),
                media_path=str(payload.get("media_path", "")),
                score=float(payload.get("score", 0.0)),
                source_urls=[str(x) for x in payload.get("source_urls", [])],
            )
            return asdict(item)
        except (ProjectError, ValueError) as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @app.post("/api/autopilot/items/{item_id}/qc")
    def autopilot_run_qc(item_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        try:
            item = autopilot_service.run_qc_and_schedule(
                item_id,
                human_approved=bool(payload.get("human_approved", False)),
                requires_fact_check=bool(payload.get("requires_fact_check", False)),
                fact_check_verified=bool(payload.get("fact_check_verified", False)),
                technical_valid=payload.get("technical_valid"),
            )
            return asdict(item)
        except ProjectError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @app.post("/api/autopilot/tick")
    def autopilot_tick(payload: dict[str, Any] | None = None) -> dict[str, Any]:
        execute = bool((payload or {}).get("execute_publish", False))
        return {"processed": [asdict(i) for i in autopilot_service.tick(execute_publish=execute)]}

    @app.get("/api/analytics/{channel_id}")
    def get_channel_analytics(channel_id: str) -> dict[str, Any]:
        try:
            return {"snapshots": [asdict(s) for s in analytics_service.list_snapshots(channel_id)]}
        except ProjectError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @app.post("/api/analytics/sync/{channel_id}")
    def sync_channel_analytics(channel_id: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        try:
            window = str((payload or {}).get("window", "24h"))
            snaps = analytics_service.sync_channel(channel_id, window=window)
            learnings = analytics_service.apply_learnings(channel_id)
            return {"snapshots": [asdict(s) for s in snaps], "learnings": learnings}
        except ProjectError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    clipper_service = ClipperService()

    @app.get("/api/clipper/status")
    def clipper_status() -> dict[str, Any]:
        cfg = clipper_service.load_config()
        return {
            **asdict(clipper_service.status()),
            "looks": cfg.get("looks", []),
        }

    @app.get("/api/clipper/clips")
    def clipper_list_clips() -> dict[str, Any]:
        return {"clips": [asdict(c) for c in clipper_service.list_clips()]}

    @app.post("/api/clipper/ingest", status_code=201)
    def clipper_ingest(payload: dict[str, Any]) -> dict[str, Any]:
        source = str(payload.get("source", "")).strip()
        if not source:
            raise HTTPException(status_code=422, detail="source is required")
        record = clipper_service.create_clip_from_vod(
            channel_id=str(payload.get("channel_id", "default")),
            source=source,
            start_seconds=float(payload.get("start_seconds", 0.0)),
            end_seconds=float(payload.get("end_seconds", 52.0)),
            is_url=bool(payload.get("is_url", False)),
            title=str(payload.get("title", "")),
            score=float(payload.get("score", 0.0)),
        )
        return asdict(record)

    @app.post("/api/clipper/upload", status_code=201)
    async def clipper_upload(
        file: UploadFile = File(...),
        channel_id: str = Form("default"),
        start_seconds: float = Form(0.0),
        end_seconds: float = Form(52.0),
        title: str = Form(""),
    ) -> dict[str, Any]:
        suffix = Path(file.filename or "clip.mp4").suffix.lower() or ".mp4"
        clipper_service.raw_dir.mkdir(parents=True, exist_ok=True)
        staged = clipper_service.raw_dir / f"upload-{uuid4().hex[:8]}{suffix}"
        with staged.open("wb") as handle:
            while chunk := await file.read(1024 * 1024):
                handle.write(chunk)
        try:
            record = clipper_service.create_clip_from_vod(
                channel_id=channel_id,
                source=str(staged),
                start_seconds=start_seconds,
                end_seconds=end_seconds,
                is_url=False,
                title=title or Path(file.filename or "Uploaded Clip").stem,
            )
            return asdict(record)
        finally:
            if staged.is_file():
                staged.unlink()

    @app.patch("/api/clipper/clips/{clip_id}")
    def clipper_update_clip(clip_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        record = clipper_service.update_review(
            clip_id,
            status=payload.get("status"),
            trim_start_seconds=payload.get("trim_start_seconds"),
            trim_end_seconds=payload.get("trim_end_seconds"),
            look_id=payload.get("look_id"),
            words=payload.get("words"),
        )
        return asdict(record)

    @app.post("/api/clipper/clips/{clip_id}/render")
    def clipper_render_clip(clip_id: str) -> dict[str, Any]:
        return asdict(clipper_service.render_clip(clip_id))

    @app.get("/api/clipper/clips/{clip_id}/video")
    def clipper_stream_video(clip_id: str) -> FileResponse:
        record = clipper_service.get_clip(clip_id)
        target = Path(record.rendered_path) if record.rendered_path and Path(record.rendered_path).is_file() else Path(record.raw_path)
        if not target.is_file():
            raise HTTPException(status_code=404, detail="Clip media file not found")
        media_type = mimetypes.guess_type(str(target))[0] or "video/mp4"
        return FileResponse(target, media_type=media_type, filename=target.name)

    editor_service = EditorService()
    distribution_service = DistributionService()

    @app.get("/api/editor/sessions")
    def editor_list_sessions() -> dict[str, Any]:
        return {"sessions": [asdict(s) for s in editor_service.list_sessions()]}

    @app.post("/api/editor/sessions", status_code=201)
    def editor_create_session(payload: dict[str, Any]) -> dict[str, Any]:
        return asdict(
            editor_service.create_session(
                title=str(payload.get("title", "")),
                channel_id=str(payload.get("channel_id", "default")),
                style_rules=str(payload.get("style_rules", "")),
                raw_footage=payload.get("raw_footage"),
            )
        )

    @app.post("/api/editor/sessions/{session_id}/approve-plan")
    def editor_approve_plan(session_id: str) -> dict[str, Any]:
        return asdict(editor_service.approve_plan(session_id))

    @app.post("/api/editor/sessions/{session_id}/critic")
    def editor_record_critic(session_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        return asdict(
            editor_service.record_critic_review(
                session_id,
                score=float(payload.get("score", 0.0)),
                blockers=payload.get("blockers") or [],
                notes=str(payload.get("notes", "")),
            )
        )

    @app.post("/api/editor/sessions/{session_id}/approve-final")
    def editor_approve_final(session_id: str) -> dict[str, Any]:
        return asdict(editor_service.approve_final(session_id))

    @app.get("/api/publish/readiness")
    def publish_readiness() -> dict[str, Any]:
        return {"readiness": distribution_service.platform_readiness()}

    @app.get("/api/publish/sources")
    def publish_sources() -> dict[str, Any]:
        sources: list[dict[str, Any]] = []
        for clip in clipper_service.list_clips():
            media = clip.rendered_path if clip.rendered_path and Path(clip.rendered_path).is_file() else clip.raw_path
            if media and Path(media).is_file():
                sources.append({
                    "kind": "clip",
                    "id": clip.clip_id,
                    "label": f"[Clip] {clip.analysis.get('title') if clip.analysis else clip.clip_id} ({clip.status})",
                    "path": media,
                    "title": (clip.analysis or {}).get("title") or clip.clip_id,
                    "score": float((clip.analysis or {}).get("score") or 7.0),
                })
        if services.projects_root.is_dir():
            for proj_dir in sorted(services.projects_root.iterdir()):
                for out_dir in (proj_dir / "outputs", proj_dir / "renders"):
                    if out_dir.is_dir():
                        for mp4 in sorted(out_dir.glob("*.mp4"), reverse=True):
                            sources.append({
                                "kind": "project_render",
                                "id": f"{proj_dir.name}/{mp4.name}",
                                "label": f"[Studio] {proj_dir.name} / {mp4.name}",
                                "path": str(mp4),
                                "title": f"{proj_dir.name} - {mp4.stem}",
                                "score": 8.0,
                            })
        return {"sources": sources}

    @app.get("/api/publish/jobs")
    def publish_list_jobs() -> dict[str, Any]:
        return {"jobs": [asdict(j) for j in distribution_service.list_jobs()]}

    @app.post("/api/publish/syndicate", status_code=201)
    def publish_syndicate(payload: dict[str, Any]) -> dict[str, Any]:
        media_path = str(payload.get("media_path", "")).strip()
        if not media_path:
            raise HTTPException(status_code=422, detail="media_path is required")
        jobs = distribution_service.syndicate(
            media_path=Path(media_path),
            title=str(payload.get("title", "Untitled")),
            channel_ids=list(payload.get("channel_ids") or ["default"]),
            platforms=payload.get("platforms"),
            description=str(payload.get("description", "")),
            hashtags=list(payload.get("hashtags") or []),
            score=float(payload.get("score", 10.0)),
            enforce_score_gate=bool(payload.get("enforce_score_gate", True)),
        )
        return {"jobs": [asdict(j) for j in jobs]}

    @app.post("/api/publish/jobs/{job_id}/execute")
    def publish_execute(job_id: str) -> dict[str, Any]:
        return asdict(distribution_service.execute_job(job_id))

    @app.get("/api/projects")
    def list_projects(
        search: str = Query(default="", max_length=120),
        status: str | None = Query(default=None, max_length=40),
    ) -> list[dict[str, Any]]:
        results: list[dict[str, Any]] = []
        for folder in sorted(services.projects_root.iterdir(), key=lambda item: item.name.casefold()):
            manifest_path = folder / MANIFEST_FILENAME
            if not folder.is_dir() or not manifest_path.is_file():
                continue
            try:
                manifest = services.manifest(folder)
                if search and search.casefold() not in f"{manifest.get('name', '')} {folder.name}".casefold():
                    continue
                if status and manifest.get("status") != status:
                    continue
                output_files = sorted((folder / "outputs").glob("*.mp4"), key=lambda item: item.stat().st_mtime) if (folder / "outputs").is_dir() else []
                workflow = services.workflow_for_browser(folder.name, folder)
                render_stage = next((item for item in workflow["stages"] if item["stage_id"] == "render"), {})
                validation_stage = next((item for item in workflow["stages"] if item["stage_id"] == "validation"), {})
                production_status = "complete" if validation_stage.get("status") == "complete" else "rendered" if render_stage.get("status") == "complete" else "in_progress"
                results.append({
                    "slug": folder.name,
                    "name": manifest.get("name", folder.name),
                    "project_id": manifest.get("project_id"),
                    "status": manifest.get("status", "draft"),
                    "production_status": production_status,
                    "created_at": manifest.get("created_at"),
                    "current_stage": workflow.get("current_stage"),
                    "workflow_status": workflow,
                    "output_count": len(output_files),
                    "latest_output": output_files[-1].name if output_files else None,
                    "modified_at": datetime.fromtimestamp(folder.stat().st_mtime, timezone.utc).isoformat(),
                })
            except Exception as exc:
                results.append({"slug": folder.name, "name": folder.name, "error": str(exc)})
        return results

    @app.post("/api/projects", status_code=201)
    def create_project(request: ProjectCreate) -> dict[str, Any]:
        if not SLUG_PATTERN.fullmatch(request.slug):
            raise HTTPException(status_code=422, detail="Slug must contain letters, numbers, '-' or '_'.")
        if request.template not in {"vertical_explainer", "blank"}:
            raise HTTPException(status_code=422, detail="Unknown project template")
        path = services.project_service.initialize(request.slug, services.projects_root)
        manifest = services.manifest(path)
        manifest["name"] = request.name.strip()
        _write_json_atomic(path / MANIFEST_FILENAME, manifest)
        return {"slug": request.slug, "name": request.name.strip(), "project_id": manifest["project_id"]}

    @app.post("/api/projects/{slug}/duplicate", status_code=201)
    def duplicate_project(slug: str, request: ProjectDuplicate) -> dict[str, Any]:
        source = services.project(slug)
        if not SLUG_PATTERN.fullmatch(request.slug):
            raise HTTPException(status_code=422, detail="Slug must contain letters, numbers, '-' or '_'.")
        target = services.project_service.initialize(request.slug, services.projects_root)
        manifest = services.manifest(target)
        source_manifest = services.manifest(source)
        for field in ("language", "platform_targets", "aspect_ratio", "resolution", "fps", "audio_provider", "rendering"):
            if field in source_manifest:
                manifest[field] = source_manifest[field]
        manifest["name"] = request.name.strip()
        _write_json_atomic(target / MANIFEST_FILENAME, manifest)
        if request.include_original_script:
            original = source / "input" / "original-script.md"
            if original.is_file():
                destination = target / "input" / "original-script.md"
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(original, destination)
        return {"slug": request.slug, "name": request.name.strip(), "project_id": manifest["project_id"],
                "copied_from": slug, "copied_artifacts": ["project configuration", "optional original script"]}

    @app.patch("/api/projects/{slug}")
    def rename_project(slug: str, request: ProjectRename) -> dict[str, Any]:
        path = services.project(slug)
        if request.slug != slug and not SLUG_PATTERN.fullmatch(request.slug):
            raise HTTPException(status_code=422, detail="Slug must contain letters, numbers, '-' or '_'.")
        target = services.projects_root / request.slug
        if target.exists() and target.resolve() != path.resolve():
            raise HTTPException(status_code=409, detail="A project with that slug already exists")
        if request.slug != slug and any(job["status"] in ACTIVE_JOB_STATES for job in services.jobs.list(slug)):
            raise HTTPException(status_code=409, detail="Wait for this project's active job to finish before renaming it")
        manifest = services.manifest(path)
        manifest["name"] = request.name.strip()
        if target.resolve() != path.resolve():
            path.rename(target)
            path = target
            services.jobs.rename_project(slug, request.slug)
        _write_json_atomic(path / MANIFEST_FILENAME, manifest)
        return {"slug": path.name, "name": request.name.strip(), "project_id": manifest["project_id"]}

    @app.post("/api/projects/{slug}/archive")
    def archive_project(slug: str) -> dict[str, Any]:
        path = services.project(slug)
        if any(job["status"] in ACTIVE_JOB_STATES for job in services.jobs.list(slug)):
            raise HTTPException(status_code=409, detail="Wait for this project's active job to finish before archiving it")
        manifest = services.manifest(path)
        manifest["status"] = "archived"
        _write_json_atomic(path / MANIFEST_FILENAME, manifest)
        return {"slug": slug, "status": "archived"}

    @app.patch("/api/projects/{slug}/configuration")
    def update_project_configuration(slug: str, request: ProjectConfigUpdate) -> dict[str, Any]:
        path = services.project(slug)
        manifest = services.manifest(path)
        targets = [item.strip() for item in request.platform_targets if item.strip()]
        if len(set(targets)) != len(targets):
            raise HTTPException(status_code=422, detail="Platform targets must be unique")
        manifest["language"] = request.language.strip()
        manifest["platform_targets"] = targets
        _write_json_atomic(path / MANIFEST_FILENAME, manifest)
        return manifest

    @app.get("/api/projects/{slug}")
    def get_project(slug: str) -> dict[str, Any]:
        path = services.project(slug)
        manifest = services.manifest(path)
        assets = services.assets.read_manifest(Path(slug), services.projects_root)
        audio = services.audio.list(Path(slug), services.projects_root)
        scene_plan = None
        try:
            scene_plan = services.scenes.read_latest(Path(slug), services.projects_root)
        except (ProjectError, FileNotFoundError):
            pass
        outputs = []
        for item in sorted((path / "outputs").glob("*")) if (path / "outputs").is_dir() else []:
            if not item.is_file():
                continue
            output: dict[str, Any] = {"filename": item.name, "size_bytes": item.stat().st_size,
                                      "modified_at": datetime.fromtimestamp(item.stat().st_mtime, timezone.utc).isoformat()}
            if item.suffix.lower() == ".mp4":
                try:
                    output["validation"] = remotion_validate(item)
                except Exception as exc:
                    output["validation"] = {"valid": False, "error": str(exc)}
            outputs.append(output)
        validated_outputs = [item for item in outputs if item.get("validation", {}).get("valid")]
        validated_outputs.sort(key=lambda item: item["modified_at"])
        workflow = services.workflow_for_browser(slug, path, validated_outputs[-1] if validated_outputs else None)
        render_stage = next((item for item in workflow["stages"] if item["stage_id"] == "render"), {})
        validation_stage = next((item for item in workflow["stages"] if item["stage_id"] == "validation"), {})
        production_status = "complete" if validation_stage.get("status") == "complete" else "rendered" if render_stage.get("status") == "complete" else "in_progress"
        latest_script = None
        approved_path = path / "scripts" / "approved.json"
        if approved_path.is_file():
            latest_script = _read_json(approved_path)
        elif services.scripts.list(Path(slug), services.projects_root):
            latest_script = _dataclass_dict(services.scripts.list(Path(slug), services.projects_root)[-1])
        return {
            "slug": slug,
            "manifest": manifest,
            "workflow": workflow,
            "production_status": production_status,
            "asset_count": len(assets.assets),
            "approved_asset_count": sum(1 for item in assets.assets if services.assets.effective_review_status(assets, item) == "approved"),
            "audio_count": len(audio),
            "scene_count": len(scene_plan.shots) if scene_plan else 0,
            "latest_script": latest_script,
            "outputs": outputs,
            "project_path": str(path),
        }

    @app.get("/api/projects/{slug}/history")
    def project_history(slug: str) -> list[dict[str, Any]]:
        path = services.project(slug)
        events: list[dict[str, Any]] = []
        for relative in ("scripts", "scenes", "flow", "captions", "renders", "outputs", "qa", "reports"):
            folder = path / relative
            if not folder.is_dir():
                continue
            for item in folder.rglob("*"):
                if item.is_file():
                    events.append({
                        "area": relative,
                        "name": item.name,
                        "path": str(item.relative_to(path)).replace("\\", "/"),
                        "size_bytes": item.stat().st_size,
                        "modified_at": datetime.fromtimestamp(item.stat().st_mtime, timezone.utc).isoformat(),
                    })
        return sorted(events, key=lambda item: item["modified_at"], reverse=True)[:500]

    @app.post("/api/projects/{slug}/backup")
    def backup_project(slug: str) -> FileResponse:
        path = services.project(slug)
        if any(job["status"] in ACTIVE_JOB_STATES for job in services.jobs.list(slug)):
            raise HTTPException(status_code=409, detail="Wait for this project's active job to finish before creating a backup")
        backup_dir = services.projects_root.parent / ".studio-web" / "backups"
        backup_dir.mkdir(parents=True, exist_ok=True)
        destination = backup_dir / f"{slug}-{datetime.now().strftime('%Y%m%d-%H%M%S')}-{uuid4().hex[:6]}.zip"
        with zipfile.ZipFile(destination, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=4) as archive:
            for item in path.rglob("*"):
                if item.is_file():
                    archive.write(item, arcname=f"{slug}/{item.relative_to(path).as_posix()}")
        return FileResponse(destination, filename=destination.name, media_type="application/zip")

    @app.post("/api/projects/import", status_code=201)
    async def import_project(archive: UploadFile = File(...)) -> dict[str, Any]:
        temp_zip = services.projects_root.parent / ".studio-web" / f"import-{uuid4().hex}.zip"
        temp_zip.parent.mkdir(parents=True, exist_ok=True)
        total = 0
        try:
            with temp_zip.open("xb") as output:
                while chunk := await archive.read(1024 * 1024):
                    total += len(chunk)
                    if total > MAX_UPLOAD_BYTES:
                        raise HTTPException(status_code=413, detail="Project archive exceeds the upload limit")
                    output.write(chunk)
            with zipfile.ZipFile(temp_zip) as bundle:
                files = bundle.infolist()
                if not files:
                    raise HTTPException(status_code=400, detail="Archive is empty")
                roots: set[str] = set()
                uncompressed = 0
                for entry in files:
                    pure = PurePosixPath(entry.filename)
                    mode = entry.external_attr >> 16
                    if pure.is_absolute() or ".." in pure.parts or (pure.parts and ":" in pure.parts[0]):
                        raise HTTPException(status_code=400, detail="Archive contains an unsafe path")
                    if mode & 0o170000 == 0o120000:
                        raise HTTPException(status_code=400, detail="Archive symlinks are not allowed")
                    if pure.parts:
                        roots.add(pure.parts[0])
                    uncompressed += entry.file_size
                    if uncompressed > MAX_IMPORT_BYTES:
                        raise HTTPException(status_code=413, detail="Archive expands beyond the import limit")
                if len(roots) != 1:
                    raise HTTPException(status_code=400, detail="Archive must contain one top-level project folder")
                slug = next(iter(roots))
                if not SLUG_PATTERN.fullmatch(slug) or (services.projects_root / slug).exists():
                    raise HTTPException(status_code=409, detail="Project slug is invalid or already exists")
                staging = services.projects_root / f".import-{uuid4().hex}"
                staging.mkdir()
                try:
                    top = staging / slug
                    top.mkdir()
                    for entry in files:
                        pure = PurePosixPath(entry.filename)
                        if len(pure.parts) == 1 or entry.is_dir():
                            continue
                        target = top.joinpath(*pure.parts[1:])
                        target.parent.mkdir(parents=True, exist_ok=True)
                        with bundle.open(entry) as source, target.open("xb") as destination:
                            shutil.copyfileobj(source, destination, length=1024 * 1024)
                    services.project_service.validate(top, staging)
                    final_path = services.projects_root / slug
                    top.rename(final_path)
                finally:
                    shutil.rmtree(staging, ignore_errors=True)
            manifest = services.manifest(services.projects_root / slug)
            return {"slug": slug, "name": manifest.get("name", slug), "project_id": manifest.get("project_id")}
        except zipfile.BadZipFile as exc:
            raise HTTPException(status_code=400, detail="The uploaded file is not a valid ZIP archive") from exc
        finally:
            temp_zip.unlink(missing_ok=True)

    @app.get("/api/projects/{slug}/research")
    def get_research(slug: str) -> dict[str, Any]:
        path = services.project(slug)
        package = path / "research" / "research.json"
        sources = path / "research" / "sources.json"
        notes = path / "research" / "notes.md"
        if package.is_file() and sources.is_file():
            research_package, references = services.research.read(Path(slug), services.projects_root)
            data = {"package": _dataclass_dict(research_package), "sources": [_dataclass_dict(item) for item in references], "status": research_package.research_status}
        elif sources.is_file():
            source_data = _read_json(sources, {"schema_version": 1, "sources": []})
            if not isinstance(source_data, dict) or not isinstance(source_data.get("sources"), list):
                raise HTTPException(status_code=422, detail="Research source registry is invalid")
            try:
                references = [SourceReference.from_dict(item) for item in source_data["sources"]]
            except (AttributeError, TypeError, ValueError) as exc:
                raise HTTPException(status_code=422, detail=f"Research source registry is invalid: {exc}") from exc
            data = {"package": None, "sources": [_dataclass_dict(item) for item in references], "status": "sources_only"}
        else:
            data = {"package": None, "sources": [], "status": "not_started"}
        input_root = path / "input" / "research"
        data["source_files"] = [
            {"name": item.name, "size_bytes": item.stat().st_size, "path": f"input/research/{item.name}"}
            for item in sorted(input_root.iterdir()) if item.is_file()
        ] if input_root.is_dir() else []
        web_notes = sorted((path / "research").glob("web-notes-[0-9][0-9][0-9].md"))
        latest_web_notes = web_notes[-1] if web_notes else None
        data["notes"] = latest_web_notes.read_text(encoding="utf-8") if latest_web_notes else (notes.read_text(encoding="utf-8") if notes.is_file() else "")
        data["notes_version"] = latest_web_notes.stem[-3:] if latest_web_notes else None
        return data

    @app.post("/api/projects/{slug}/research/sources", status_code=201)
    def add_research_source(slug: str, request: ResearchSourceCreate) -> dict[str, Any]:
        path = services.project(slug)
        sources_path = path / "research" / "sources.json"
        previous = _read_json(sources_path, {"schema_version": 1, "sources": []})
        if not isinstance(previous, dict) or not isinstance(previous.get("sources"), list):
            raise HTTPException(status_code=422, detail="The existing research source registry is invalid")
        source = SourceReference(
            source_id=f"source-{uuid4().hex[:12]}", title=request.title, publisher=request.publisher,
            url=str(request.url), publication_date=request.publication_date, access_date=_now(),
            source_type=request.source_type, relevant_findings=request.relevant_findings,
            supported_claim_ids=[], reliability_notes=request.reliability_notes,
        )
        updated = json.loads(json.dumps(previous))
        updated["sources"].append(_dataclass_dict(source))
        _write_json_atomic(sources_path, updated)
        try:
            if (path / "research" / "research.json").is_file():
                services.research.validate(Path(slug), services.projects_root)
        except Exception:
            _write_json_atomic(sources_path, previous)
            raise
        return _dataclass_dict(source)

    @app.put("/api/projects/{slug}/research/notes", status_code=201)
    def save_research_notes(slug: str, request: ResearchNotes) -> dict[str, Any]:
        path = services.project(slug)
        folder = path / "research"
        folder.mkdir(exist_ok=True)
        versions = sorted(folder.glob("web-notes-[0-9][0-9][0-9].md"))
        next_version = int(versions[-1].stem[-3:]) + 1 if versions else 1
        target = folder / f"web-notes-{next_version:03d}.md"
        with target.open("x", encoding="utf-8", newline="\n") as handle:
            handle.write(request.content.rstrip() + "\n")
        return {"saved": True, "version": f"{next_version:03d}"}

    @app.post("/api/projects/{slug}/research/artifacts", status_code=201)
    def import_research_artifacts(slug: str, payload: dict[str, Any]) -> dict[str, Any]:
        path = services.project(slug)
        try:
            package = ResearchPackage.from_dict(payload.get("package", {}))
            source_data = payload.get("sources")
            if not isinstance(source_data, list):
                raise ValueError("sources must be an array")
            sources = [SourceReference.from_dict(item) for item in source_data]
            source_ids = {item.source_id for item in sources}
            if package.project_id != services.manifest(path)["project_id"]:
                raise ValueError("research package project_id does not match this project")
            if not set(package.source_ids).issubset(source_ids):
                raise ValueError("research package references missing source IDs")
        except (ValueError, TypeError, KeyError) as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        package_path, sources_path = path / "research" / "research.json", path / "research" / "sources.json"
        if package_path.exists() or sources_path.exists():
            raise HTTPException(status_code=409, detail="Research artifacts already exist; preserve them and create a new package version separately")
        _write_json_atomic(package_path, _dataclass_dict(package), exclusive=True)
        try:
            _write_json_atomic(sources_path, {"schema_version": 1, "sources": [_dataclass_dict(item) for item in sources]}, exclusive=True)
            services.research.validate(Path(slug), services.projects_root)
        except Exception:
            package_path.unlink(missing_ok=True)
            sources_path.unlink(missing_ok=True)
            raise
        return {"status": "imported", "source_count": len(sources)}

    @app.post("/api/projects/{slug}/research/files", status_code=201)
    async def upload_research_file(slug: str, file: UploadFile = File(...)) -> dict[str, Any]:
        path = services.project(slug)
        extension = Path(file.filename or "").suffix.lower()
        allowed = {".pdf", ".docx", ".txt", ".md", ".csv", ".json", ".html", ".rtf"}
        if extension not in allowed:
            raise HTTPException(status_code=415, detail="Supported source files are PDF, DOCX, TXT, MD, CSV, JSON, HTML and RTF")
        folder = path / "input" / "research"
        folder.mkdir(parents=True, exist_ok=True)
        safe_stem = re.sub(r"[^A-Za-z0-9_-]+", "-", Path(file.filename or "source").stem).strip("-_")[:90] or "source"
        target = folder / f"{safe_stem}-{uuid4().hex[:8]}{extension}"
        size = await _copy_upload(file, target, max_bytes=100 * 1024 * 1024)
        return {"name": target.name, "path": f"input/research/{target.name}", "size_bytes": size}

    @app.get("/api/projects/{slug}/scripts")
    def list_scripts(slug: str) -> dict[str, Any]:
        path = services.project(slug)
        versions = [_dataclass_dict(item) for item in services.scripts.list(Path(slug), services.projects_root)]
        approved_file = path / "scripts" / "approved.json"
        approved = _read_json(approved_file) if approved_file.is_file() else None
        return {"versions": versions, "approved": approved}

    @app.get("/api/projects/{slug}/scripts/editor-buffer")
    def read_script_buffer(slug: str) -> dict[str, Any]:
        path = services.project(slug)
        buffer_path = path / "web" / "editor-buffer.json"
        saved = _read_json(buffer_path)
        if saved:
            return saved
        versions = services.scripts.list(Path(slug), services.projects_root)
        approved_path = path / "scripts" / "approved.json"
        base = _read_json(approved_path) if approved_path.is_file() else (_dataclass_dict(versions[-1]) if versions else {})
        return {
            "title": base.get("title", ""), "topic": base.get("topic", ""),
            "narration_text": base.get("narration_text", ""), "language": base.get("language", "en"),
            "audience": base.get("target_audience", base.get("audience", "general audience")),
            "tone": base.get("tone", "clear"), "hook": base.get("hook", ""),
            "updated_at": None, "version_source": base.get("version"),
        }

    @app.put("/api/projects/{slug}/scripts/editor-buffer")
    def save_script_buffer(slug: str, request: ScriptBuffer) -> dict[str, Any]:
        path = services.project(slug)
        data = request.model_dump()
        data["updated_at"] = _now()
        _write_json_atomic(path / "web" / "editor-buffer.json", data)
        return {"saved": True, "updated_at": data["updated_at"]}

    @app.post("/api/projects/{slug}/scripts/save", status_code=201)
    def create_script_version(slug: str) -> dict[str, Any]:
        path = services.project(slug)
        buffer_path = path / "web" / "editor-buffer.json"
        data = _read_json(buffer_path)
        if not data:
            raise HTTPException(status_code=409, detail="Save script text in the editor before creating a version")
        manifest = services.manifest(path)
        script = services.scripts.create(
            Path(slug), manifest["project_id"], data["title"], data["topic"], data["narration_text"],
            data.get("language", "en"), data.get("audience", "general audience"),
            data.get("tone", "clear"), data.get("hook", ""), root=services.projects_root,
        )
        return _dataclass_dict(script)

    @app.get("/api/projects/{slug}/scripts/{version}/estimate")
    def estimate_script(slug: str, version: str) -> dict[str, Any]:
        services.project(slug)
        return services.scripts.estimate(Path(slug), version, services.projects_root)

    @app.get("/api/projects/{slug}/scripts/{version}/fact-check")
    def get_fact_check(slug: str, version: str) -> dict[str, Any]:
        services.project(slug)
        try:
            return _dataclass_dict(services.fact_checks.read(Path(slug), version, services.projects_root))
        except ProjectError:
            return {"status": "missing", "version": version}

    @app.post("/api/projects/{slug}/scripts/{version}/fact-check", status_code=201)
    def import_fact_check(slug: str, version: str, request: FactCheckImport) -> dict[str, Any]:
        path = services.project(slug)
        number, _ = services.scripts.normalize_version(version)
        try:
            report = FactCheckReport.from_dict(request.report)
            script = services.scripts.read(Path(slug), number, services.projects_root)
        except (ValueError, ProjectError) as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        script_path = path / "scripts" / f"draft-{number}.json"
        digest = hashlib.sha256(script_path.read_bytes()).hexdigest()
        if report.project_id != script.project_id or report.script_id != script.script_id or report.version != script.version:
            raise HTTPException(status_code=422, detail="Fact-check report does not identify this script version")
        if report.script_sha256.lower() != digest:
            raise HTTPException(status_code=409, detail="Fact-check report checksum does not match the exact script bytes")
        target = path / "scripts" / f"fact-check-{number}.json"
        _write_json_atomic(target, _dataclass_dict(report), exclusive=True)
        try:
            services.fact_checks.validate(Path(slug), number, services.projects_root)
        except Exception:
            target.unlink(missing_ok=True)
            raise
        return {"status": report.overall_status, "version": number, "claim_count": len(report.claims)}

    @app.post("/api/projects/{slug}/scripts/{version}/fact-check/manual", status_code=201)
    def create_manual_fact_check(slug: str, version: str, request: ManualFactCheck) -> dict[str, Any]:
        path = services.project(slug)
        script = services.scripts.read(Path(slug), version, services.projects_root)
        number = max((int(item.version) for item in services.scripts.list(Path(slug), services.projects_root)), default=0) + 1
        next_version = f"{number:03d}"
        source_path = path / "research" / "sources.json"
        source_data = _read_json(source_path, {"schema_version": 1, "sources": []})
        if not isinstance(source_data, dict) or not isinstance(source_data.get("sources"), list):
            raise HTTPException(status_code=422, detail="Research source registry is invalid")
        available_source_ids = {
            item.get("source_id") for item in source_data["sources"] if isinstance(item, dict)
        }
        for claim in request.claims:
            unknown = set(claim.evidence_source_ids) - available_source_ids
            if unknown:
                raise HTTPException(status_code=422, detail=f"Unknown evidence source ID(s): {', '.join(sorted(unknown))}")
        claims = [FactCheckClaim(
            claim_id=f"claim-{uuid4().hex[:12]}", statement=item.statement, status=item.status,
            evidence_source_ids=item.evidence_source_ids, notes=item.notes,
            recommended_correction=item.recommended_correction,
        ) for item in request.claims]
        complete = bool(claims) and all(
            item.status in {"verified", "partially_verified", "outdated", "opinion"} for item in claims
        )
        overall_status = "fact_check_complete" if complete else "requires_human_review"
        checked_script = replace(
            script, script_id=str(uuid4()), version=next_version, fact_check_status=("fact_check_complete" if complete else "fact_check_pending"),
            workflow_status="awaiting_approval", approval_status="pending", created_at=_now(),
            revision_history=[*script.revision_history, f"Fact-check review copy of draft {script.version} created in the web workspace."],
        )
        script_path = path / "scripts" / f"draft-{next_version}.json"
        markdown_path = path / "scripts" / f"draft-{next_version}.md"
        report_path = path / "scripts" / f"fact-check-{next_version}.json"
        script_created = markdown_created = report_created = False
        try:
            _write_json_atomic(script_path, checked_script.to_dict(), exclusive=True)
            script_created = True
            services.scripts.storage.write_text_new(
                Path(slug), f"scripts/draft-{next_version}.md", ScriptService._markdown(checked_script),
                services.projects_root,
            )
            markdown_created = True
            digest = hashlib.sha256(script_path.read_bytes()).hexdigest()
            report = FactCheckReport(
                report_id=str(uuid4()), project_id=script.project_id, script_id=checked_script.script_id,
                version=next_version, script_sha256=digest, checked_at=_now(), claims=claims,
                overall_status=overall_status,
            )
            _write_json_atomic(report_path, _dataclass_dict(report), exclusive=True)
            report_created = True
            services.fact_checks.validate(Path(slug), next_version, services.projects_root)
        except Exception:
            if script_created:
                script_path.unlink(missing_ok=True)
            if markdown_created:
                markdown_path.unlink(missing_ok=True)
            if report_created:
                report_path.unlink(missing_ok=True)
            raise
        return {"version": next_version, "source_version": script.version,
                "overall_status": overall_status, "claim_count": len(claims)}

    @app.post("/api/projects/{slug}/scripts/{version}/approve")
    def approve_script(slug: str, version: str) -> dict[str, Any]:
        services.project(slug)
        result = services.scripts.approve(Path(slug), version, services.projects_root)
        return {"approved": True, "path": str(result.relative_to(services.projects_root / slug)).replace("\\", "/")}

    @app.get("/api/projects/{slug}/scenes")
    def get_scenes(slug: str) -> dict[str, Any]:
        path = services.project(slug)
        try:
            plan = services.scenes.validate(Path(slug), services.projects_root)
        except ProjectError:
            return {"plan": None, "continuity": [], "status": "not_planned", "error": "No current validated scene plan exists."}
        continuity = _read_json(path / "scenes" / "continuity.json", {"entries": []})
        return {"plan": _dataclass_dict(plan), "continuity": continuity.get("entries", []), "status": "ready"}

    @app.post("/api/projects/{slug}/scenes", status_code=201)
    def create_scene_plan(slug: str, request: ScenePlanCreate) -> dict[str, Any]:
        path = services.project(slug)
        approved_path = path / "scripts" / "approved.json"
        if not approved_path.is_file():
            raise HTTPException(status_code=409, detail="Approve a script before creating a scene plan")
        try:
            approved = ScriptVersion.from_dict(_read_json(approved_path))
        except (TypeError, ValueError) as exc:
            raise HTTPException(status_code=422, detail=f"Approved script is invalid: {exc}") from exc
        if approved.approval_status != "approved" or approved.workflow_status != "approved":
            raise HTTPException(status_code=409, detail="The approved script artifact does not have an approved workflow state")
        total_script = " ".join(segment.narration_text.strip() for segment in request.shots)
        if " ".join(total_script.split()) != " ".join(approved.narration_text.split()):
            raise HTTPException(status_code=422, detail="Shot narration must cover the approved script in order and without omissions")

        plan_dir = path / "scenes"
        plan_dir.mkdir(parents=True, exist_ok=True)
        existing_plans = sorted(plan_dir.glob("scene-plan-[0-9][0-9][0-9].json"))
        latest_number = max((int(item.stem.rsplit("-", 1)[1]) for item in existing_plans), default=0)
        number = latest_number + 1
        version = f"{number:03d}"
        style_id = f"web-style-{version}"
        continuity_path = plan_dir / "continuity.json"
        had_continuity = continuity_path.is_file()
        previous_continuity = _read_json(continuity_path, {"entries": []})
        if not isinstance(previous_continuity, dict) or not isinstance(previous_continuity.get("entries", []), list):
            raise HTTPException(status_code=422, detail="The existing continuity registry is invalid")
        continuity_data = json.loads(json.dumps(previous_continuity))
        if any(item.get("continuity_id") == style_id for item in continuity_data["entries"] if isinstance(item, dict)):
            raise HTTPException(status_code=409, detail=f"Continuity ID already exists: {style_id}")
        continuity_data["entries"].append({
            "continuity_id": style_id, "entity_type": "visual_style",
            "description": request.style_notes,
            "attributes": {"source": "web scene editor", "aspect_ratio": "9:16"},
        })

        sections_by_title: dict[str, dict[str, Any]] = {}
        shots: list[dict[str, Any]] = []
        current_time = 0.0
        for index, segment in enumerate(request.shots, start=1):
            scene_id = next((section["scene_id"] for section in sections_by_title.values()
                             if section["title"] == segment.scene_title), None)
            if scene_id is None:
                scene_id = f"scene-{len(sections_by_title) + 1:03d}"
                sections_by_title[scene_id] = {
                    "scene_id": scene_id, "order": len(sections_by_title) + 1,
                    "title": segment.scene_title, "narration_text": "", "shot_ids": [],
                    "boundary_reason": "Scene grouping edited in the browser workspace.",
                }
            estimate = estimate_duration(segment.narration_text, approved.language).estimated_seconds
            duration = max(0.25, round(estimate, 2))
            start = round(current_time, 2)
            end = round(start + duration, 2)
            shot_id = f"shot-{index:03d}"
            shot_narration = segment.narration_text.strip()
            shot = {
                "shot_id": shot_id, "scene_id": scene_id, "order": index,
                "shot_type": "generated_video", "asset_source": "flow_generated",
                "narration_text": shot_narration, "narration_reference": [f"web-segment-{index:03d}"],
                "estimated_start_time": start, "estimated_end_time": end,
                "estimated_duration": round(end - start, 2), "timing_confidence": "medium",
                "boundary_reason": "Segment boundary reviewed in the browser scene editor.",
                "importance_score": segment.importance_score,
                "quality_tier": "A" if segment.importance_score >= 9 else "B" if segment.importance_score >= 6 else "C",
                "visual_description": segment.visual_description,
                "camera_framing": segment.camera_framing, "camera_movement": segment.camera_movement,
                "lighting": segment.lighting, "environment": segment.environment,
                "continuity_ids": [style_id], "transition": "straight cut", "generation_status": "planned",
            }
            shots.append(shot)
            section = sections_by_title[scene_id]
            section["narration_text"] = (section["narration_text"] + " " + shot_narration).strip()
            section["shot_ids"].append(shot_id)
            current_time = end
        plan_data = {
            "project_id": approved.project_id, "script_id": approved.script_id,
            "script_version": approved.version,
            "script_content_sha256": hashlib.sha256(approved_path.read_bytes()).hexdigest(),
            "scene_plan_id": str(uuid4()), "version": version, "created_at": _now(),
            "timing_basis": "estimated_script", "estimated_total_duration": current_time,
            "narrative_sections": list(sections_by_title.values()), "shots": shots,
            "continuity_references": [style_id], "approval_status": "pending",
        }
        target = plan_dir / f"scene-plan-{version}.json"
        try:
            _write_json_atomic(continuity_path, continuity_data)
            _write_json_atomic(target, plan_data, exclusive=True)
            plan = services.scenes.validate(Path(slug), services.projects_root)
        except Exception:
            target.unlink(missing_ok=True)
            if had_continuity:
                _write_json_atomic(continuity_path, previous_continuity)
            else:
                continuity_path.unlink(missing_ok=True)
            raise
        return {"version": plan.version, "shot_count": len(plan.shots), "duration_seconds": plan.estimated_total_duration}

    @app.get("/api/projects/{slug}/flow")
    def get_flow(slug: str) -> dict[str, Any]:
        path = services.project(slug)
        try:
            package = services.flow.read_latest(Path(slug), services.projects_root)
            prompts = _dataclass_dict(package)
        except ProjectError:
            prompts = None
        log = _read_json(path / "flow" / "generation-log.json", {"records": [], "reviews": [], "transitions": []})
        return {"package": prompts, "records": log.get("records", []), "reviews": log.get("reviews", []),
                "transitions": log.get("transitions", []), "status": "ready" if prompts else "not_started"}

    @app.post("/api/projects/{slug}/flow/prompts/generate", status_code=201)
    def generate_flow_prompts(slug: str) -> dict[str, Any]:
        path = services.project(slug)
        plan = services.scenes.validate(Path(slug), services.projects_root)
        prompt_dir = path / "flow"
        prompt_dir.mkdir(parents=True, exist_ok=True)
        existing_packages = sorted(prompt_dir.glob("prompts-[0-9][0-9][0-9].json"))
        latest_data = _read_json(existing_packages[-1], {}) if existing_packages else {}
        latest_number = max((int(item.stem.rsplit("-", 1)[1]) for item in existing_packages), default=0)
        version_number = latest_number + 1
        package_version = f"{version_number:03d}"
        previous_by_shot = {item.get("shot_id"): item for item in latest_data.get("prompts", []) if isinstance(item, dict)}
        continuity = _read_json(path / "scenes" / "continuity.json", {"entries": []}).get("entries", [])
        continuity_by_id = {item["continuity_id"]: item for item in continuity if isinstance(item, dict) and isinstance(item.get("continuity_id"), str)}
        prompts: list[dict[str, Any]] = []
        for shot in plan.shots:
            if shot.asset_source != "flow_generated":
                continue
            previous = previous_by_shot.get(shot.shot_id, {})
            prior_version = previous.get("prompt_version", "000")
            prompt_version = f"{(int(prior_version) if str(prior_version).isdigit() else 0) + 1:03d}"
            style_notes = "; ".join(
                continuity_by_id[item].get("description", "") for item in shot.continuity_ids
                if item in continuity_by_id and continuity_by_id[item].get("description")
            )
            prompt_text = (
                f"{shot.visual_description} Subject and story beat: {shot.narration_text} "
                f"Environment: {shot.environment}. Camera: {shot.camera_framing}; {shot.camera_movement}. "
                f"Lighting: {shot.lighting}. Visual continuity: {style_notes or 'Keep the scene coherent.'}"
            )
            prompts.append({
                "prompt_id": str(uuid4()), "project_id": plan.project_id,
                "scene_id": shot.scene_id, "shot_id": shot.shot_id,
                "prompt_version": prompt_version, "prompt_text": prompt_text,
                "negative_prompt": "No captions, logos, watermarks, or unintended readable text.",
                "aspect_ratio": "9:16", "requested_resolution": None,
                "model_or_generation_mode": None, "estimated_duration": shot.estimated_duration,
                "reference_assets": [], "continuity_instructions": [
                    continuity_by_id[item]["description"] for item in shot.continuity_ids
                    if item in continuity_by_id and continuity_by_id[item].get("description")
                ] or ["Maintain the visual details described in the approved scene plan."],
                "importance_score": shot.importance_score, "quality_tier": shot.quality_tier,
                "generation_status": "planned",
            })
        package_data = {
            "prompt_package_id": str(uuid4()), "project_id": plan.project_id,
            "scene_plan_id": plan.scene_plan_id, "scene_plan_version": plan.version,
            "version": package_version, "created_at": _now(), "prompts": prompts,
        }
        try:
            FlowPromptPackage.from_dict(package_data)
            target = prompt_dir / f"prompts-{package_version}.json"
            _write_json_atomic(target, package_data, exclusive=True)
            services.flow.validate(Path(slug), services.projects_root)
            markdown = "\n\n".join(
                f"## {item['shot_id']} (prompt {item['prompt_version']})\n\n{item['prompt_text']}"
                for item in prompts
            ) + "\n"
            with target.with_suffix(".md").open("x", encoding="utf-8", newline="\n") as handle:
                handle.write(markdown)
        except Exception:
            if "target" in locals():
                target.unlink(missing_ok=True)
            raise
        log_path = path / "flow" / "generation-log.json"
        log = _read_json(log_path, {"records": [], "reviews": [], "transitions": []})
        for prompt in prompts:
            previous = previous_by_shot.get(prompt["shot_id"], {})
            old_version = previous.get("prompt_version")
            if old_version is None:
                previous_status = "planned"
            else:
                previous_records = [record for record in log.get("records", [])
                                    if record.get("shot_id") == prompt["shot_id"]
                                    and record.get("prompt_version") == old_version]
                previous_status = (services.flow._record_status(previous_records[-1], log.get("transitions", []))
                                   if previous_records else services.flow._prompt_status(
                                       previous.get("generation_status", "planned"), prompt["shot_id"],
                                       log.get("transitions", []), old_version))
            log.setdefault("transitions", []).append({
                "transition_id": str(uuid4()), "shot_id": prompt["shot_id"], "record_id": None,
                "from_status": previous_status, "to_status": "planned", "transitioned_at": _now(),
                "action_source": "web", "notes": "Prompt package generated for the current scene plan; prior attempts retained.",
                "downloaded_filename": None, "prompt_version": prompt["prompt_version"],
            })
        _write_json_atomic(log_path, log)
        return {"version": package_version, "prompt_count": len(prompts), "scene_plan_version": plan.version}

    @app.put("/api/projects/{slug}/flow/prompts/{shot_id}")
    def version_flow_prompt(slug: str, shot_id: str, request: FlowPromptEdit) -> dict[str, Any]:
        path = services.project(slug)
        package = services.flow.read_latest(Path(slug), services.projects_root)
        package_data = _dataclass_dict(package)
        match = next((item for item in package_data["prompts"] if item["shot_id"] == shot_id), None)
        if not match:
            raise HTTPException(status_code=404, detail="No Flow prompt exists for this shot")
        old_prompt_version = match["prompt_version"]
        old_prompt_status = match.get("generation_status", "planned")
        next_version = int(package.version) + 1
        prompt_version = int(match["prompt_version"]) + 1 if match["prompt_version"].isdigit() else next_version
        match.update({
            "prompt_id": str(uuid4()),
            "prompt_version": f"{prompt_version:03d}",
            "prompt_text": request.prompt_text,
            "negative_prompt": request.negative_prompt or None,
            "generation_status": "planned",
        })
        package_data.update({"prompt_package_id": str(uuid4()), "version": f"{next_version:03d}", "created_at": _now()})
        try:
            FlowPromptPackage.from_dict(package_data)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        target = path / "flow" / f"prompts-{next_version:03d}.json"
        _write_json_atomic(target, package_data, exclusive=True)
        try:
            services.flow.validate(Path(slug), services.projects_root)
        except Exception:
            target.unlink(missing_ok=True)
            raise
        markdown = "\n\n".join(
            f"## {item['shot_id']} (prompt {item['prompt_version']})\n\n{item['prompt_text']}"
            for item in package_data["prompts"]
        ) + "\n"
        markdown_path = target.with_suffix(".md")
        with markdown_path.open("x", encoding="utf-8", newline="\n") as handle:
            handle.write(markdown)
        log_path = path / "flow" / "generation-log.json"
        log = _read_json(log_path, {"records": [], "reviews": [], "transitions": []})
        previous_records = [record for record in log.get("records", [])
                            if record.get("shot_id") == shot_id
                            and record.get("prompt_version") == old_prompt_version]
        previous_status = (services.flow._record_status(previous_records[-1], log.get("transitions", []))
                           if previous_records else services.flow._prompt_status(
                               old_prompt_status, shot_id, log.get("transitions", []), old_prompt_version))
        log.setdefault("transitions", []).append({
            "transition_id": str(uuid4()), "shot_id": shot_id, "record_id": None,
            "from_status": previous_status, "to_status": "planned", "transitioned_at": _now(),
            "action_source": "web", "notes": "New prompt version created; prior generation history retained.",
            "downloaded_filename": None, "prompt_version": match["prompt_version"],
        })
        _write_json_atomic(log_path, log)
        return {"version": package_data["version"], "prompt_version": match["prompt_version"], "shot_id": shot_id}

    @app.post("/api/projects/{slug}/flow/shots/{shot_id}/record", status_code=201)
    def record_flow_submission(slug: str, shot_id: str, request: FlowRecord) -> dict[str, Any]:
        services.project(slug)
        return _dataclass_dict(services.flow.record(
            Path(slug), shot_id, model=request.model, resolution=request.resolution or None,
            requested_duration=request.requested_duration, notes=request.notes,
            root=services.projects_root,
        ))

    @app.post("/api/projects/{slug}/flow/shots/{shot_id}/transition")
    def transition_flow(slug: str, shot_id: str, request: FlowTransition) -> dict[str, Any]:
        services.project(slug)
        return services.flow.transition(
            Path(slug), shot_id, request.status, request.notes, action_source="web",
            downloaded_filename=request.downloaded_filename, root=services.projects_root,
        )

    @app.get("/api/projects/{slug}/assets")
    def list_assets(slug: str, query: str = Query(default="", max_length=120), kind: str | None = None) -> dict[str, Any]:
        services.project(slug)
        manifest = services.assets.read_manifest(Path(slug), services.projects_root)
        records = []
        for asset in manifest.assets:
            data = _dataclass_dict(asset)
            data["effective_review_status"] = services.assets.effective_review_status(manifest, asset)
            data["file_url"] = f"/api/projects/{slug}/assets/{asset.asset_id}/file"
            if query and query.casefold() not in f"{asset.original_filename} {asset.shot_id or ''} {asset.asset_type} {asset.notes}".casefold():
                continue
            if kind and asset.asset_type != kind:
                continue
            records.append(data)
        return {"assets": records, "events": manifest.events, "manifest_version": manifest.manifest_version,
                "storage_bytes": sum(item.file_size for item in manifest.assets)}

    @app.post("/api/projects/{slug}/assets", status_code=201)
    async def upload_asset(
        slug: str,
        file: UploadFile = File(...),
        asset_type: str = Form(default="flow_video"),
        asset_source: str = Form(default="flow_generated"),
        shot_id: str | None = Form(default=None),
        attempt_id: str | None = Form(default=None),
        notes: str = Form(default=""),
    ) -> dict[str, Any]:
        path = services.project(slug)
        extension = Path(file.filename or "").suffix.lower()
        allowed_by_type = {
            "flow_video": {".mp4", ".mov", ".webm"}, "stock_footage": {".mp4", ".mov", ".webm"},
            "reference_image": {".png", ".jpg", ".jpeg", ".webp"},
            "motion_graphic": {".png", ".jpg", ".jpeg", ".webp", ".mp4", ".mov"},
            "thumbnail": {".png", ".jpg", ".jpeg", ".webp"},
            "music": {".wav", ".mp3", ".m4a", ".aac", ".flac", ".ogg"},
            "sound_effect": {".wav", ".mp3", ".m4a", ".aac", ".flac", ".ogg"},
        }
        allowed = allowed_by_type.get(asset_type)
        if not allowed:
            raise HTTPException(status_code=422, detail="Unsupported asset type for browser upload")
        if extension not in allowed:
            raise HTTPException(status_code=415, detail=f"Unsupported {asset_type} file type")
        if asset_type == "flow_video" and (not shot_id or not attempt_id):
            raise HTTPException(status_code=422, detail="Flow clips require a shot ID and manually recorded attempt ID")
        temp = path / "tmp" / f"web-upload-{uuid4().hex}" / _safe_upload_name(file.filename, extension)
        try:
            size = await _copy_upload(file, temp, max_bytes=MAX_UPLOAD_BYTES)
            record = services.assets.register(
                Path(slug), temp, shot_id, asset_type=asset_type, asset_source=asset_source,
                attempt_id=attempt_id, notes=notes, root=services.projects_root,
            )
        finally:
            temp.unlink(missing_ok=True)
            try:
                temp.parent.rmdir()
            except OSError:
                pass
        data = _dataclass_dict(record)
        data["effective_review_status"] = "unreviewed"
        data["upload_size_bytes"] = size
        data["file_url"] = f"/api/projects/{slug}/assets/{record.asset_id}/file"
        return data

    @app.get("/api/projects/{slug}/assets/{asset_id}/file")
    def asset_file(slug: str, asset_id: str) -> FileResponse:
        path = services.project(slug)
        manifest = services.assets.read_manifest(Path(slug), services.projects_root)
        asset = next((item for item in manifest.assets if item.asset_id == asset_id), None)
        if not asset:
            raise HTTPException(status_code=404, detail="Asset not found")
        media = (path / asset.relative_path).resolve()
        try:
            media.relative_to(path.resolve())
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="Asset path escapes its project") from exc
        if not media.is_file():
            raise HTTPException(status_code=404, detail="Asset file is missing")
        return FileResponse(media, media_type=asset.mime_type or "application/octet-stream", filename=asset.original_filename)

    @app.post("/api/projects/{slug}/assets/{asset_id}/review")
    def review_asset(slug: str, asset_id: str, request: ReviewRequest) -> dict[str, Any]:
        services.project(slug)
        manifest = services.assets.read_manifest(Path(slug), services.projects_root)
        asset = next((item for item in manifest.assets if item.asset_id == asset_id), None)
        if not asset:
            raise HTTPException(status_code=404, detail="Asset not found")
        if asset.asset_type == "flow_video" and asset.generation_attempt_id:
            event = services.flow.review(Path(slug), asset.shot_id, request.status, request.notes, services.projects_root)
        else:
            event = services.assets.record_review(Path(slug), asset_id, request.status, request.notes, services.projects_root)
        return event

    @app.get("/api/projects/{slug}/audio")
    def list_audio(slug: str) -> dict[str, Any]:
        services.project(slug)
        artifacts = [_dataclass_dict(item) for item in services.audio.list(Path(slug), services.projects_root)]
        for artifact in artifacts:
            artifact["file_url"] = f"/api/projects/{slug}/audio/{artifact['audio_id']}/file"
        return {"artifacts": artifacts, "provider": services.audio.provider_status()}

    @app.get("/api/projects/{slug}/audio/mix")
    def get_audio_mix(slug: str) -> dict[str, Any]:
        path = services.project(slug)
        try:
            timeline = services.renderer.timeline(Path(slug), services.projects_root)
        except ProjectError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        mix_files = sorted((path / "timeline").glob("audio-mix-[0-9][0-9][0-9].json")) if (path / "timeline").is_dir() else []
        mix = _read_json(mix_files[-1], {}) if mix_files else {
            "schema_version": 1, "version": None, "audio_id": timeline["audio_id"], "tracks": [],
        }
        try:
            resolved = resolve_audio_mix(path, timeline, mix, root=services.projects_root, assets=services.assets)
            error = None
        except ProjectError as exc:
            resolved = []
            error = str(exc)
        manifest = services.assets.read_manifest(Path(slug), services.projects_root)
        available = []
        for asset in manifest.assets:
            if asset.asset_type not in {"music", "sound_effect"}:
                continue
            record = _dataclass_dict(asset)
            record["effective_review_status"] = services.assets.effective_review_status(manifest, asset)
            record["file_url"] = f"/api/projects/{slug}/assets/{asset.asset_id}/file"
            available.append(record)
        return {"version": mix.get("version"), "audio_id": timeline["audio_id"],
                "duration_seconds": timeline["actual_duration_seconds"], "tracks": mix.get("tracks", []),
                "resolved_tracks": resolved, "available_assets": available, "error": error,
                "status": "ready" if error is None else "needs_attention"}

    @app.post("/api/projects/{slug}/audio/mix", status_code=201)
    def save_audio_mix(slug: str, request: AudioMixUpdate) -> dict[str, Any]:
        path = services.project(slug)
        try:
            timeline = services.renderer.timeline(Path(slug), services.projects_root)
        except ProjectError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        track_ids = [item.track_id for item in request.tracks]
        if len(track_ids) != len(set(track_ids)):
            raise HTTPException(status_code=422, detail="Audio track IDs must be unique")
        folder = path / "timeline"
        folder.mkdir(exist_ok=True)
        versions = sorted(folder.glob("audio-mix-[0-9][0-9][0-9].json"))
        next_version = int(versions[-1].stem[-3:]) + 1 if versions else 1
        version = f"{next_version:03d}"
        mix = {"schema_version": 1, "version": version, "created_at": _now(),
               "audio_id": timeline["audio_id"], "timeline_duration_seconds": timeline["actual_duration_seconds"],
               "tracks": [item.model_dump() for item in request.tracks]}
        try:
            resolve_audio_mix(path, timeline, mix, root=services.projects_root, assets=services.assets)
        except ProjectError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        target = folder / f"audio-mix-{version}.json"
        _write_json_atomic(target, mix, exclusive=True)
        return {"saved": True, "version": version, "path": str(target.relative_to(path)).replace("\\", "/")}

    @app.post("/api/projects/{slug}/audio/generate", status_code=202)
    def generate_audio(slug: str, request: AudioGenerate) -> dict[str, Any]:
        services.project(slug)
        def operation(_job_id, progress):
            progress(5, "Checking approved script and VoiceStudio provider")
            artifact = services.audio.generate_voicestudio(
                Path(slug), voice=request.voice, model=request.model, speed=request.speed,
                guidance_scale=request.guidance_scale, language=request.language,
                retries=request.retries, force=request.force, root=services.projects_root,
            )
            progress(95, "Narration generated and verified")
            return _dataclass_dict(artifact)
        try:
            return services.jobs.submit(slug, "audio.generate", operation)
        except RuntimeError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @app.post("/api/projects/{slug}/audio/import", status_code=201)
    async def import_audio(slug: str, file: UploadFile = File(...), script_version: str | None = Form(default=None)) -> dict[str, Any]:
        path = services.project(slug)
        extension = Path(file.filename or "").suffix.lower()
        if extension not in {".wav", ".mp3", ".m4a", ".aac", ".flac", ".ogg"}:
            raise HTTPException(status_code=415, detail="Unsupported audio file type")
        temp = path / "tmp" / f"web-audio-{uuid4().hex}" / _safe_upload_name(file.filename, extension)
        try:
            await _copy_upload(file, temp, max_bytes=MAX_UPLOAD_BYTES)
            artifact = services.audio.import_manual(Path(slug), temp, script_version, services.projects_root)
        finally:
            temp.unlink(missing_ok=True)
            try:
                temp.parent.rmdir()
            except OSError:
                pass
        data = _dataclass_dict(artifact)
        data["file_url"] = f"/api/projects/{slug}/audio/{artifact.audio_id}/file"
        return data

    @app.get("/api/projects/{slug}/audio/{audio_id}/file")
    def audio_file(slug: str, audio_id: str) -> FileResponse:
        path = services.project(slug)
        artifact = services.audio.show(Path(slug), audio_id, services.projects_root)
        media = (path / artifact.relative_path).resolve()
        try:
            media.relative_to(path.resolve())
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="Audio path escapes its project") from exc
        if not media.is_file():
            raise HTTPException(status_code=404, detail="Audio file is missing")
        return FileResponse(media, media_type="audio/wav", filename=artifact.original_filename)

    @app.post("/api/projects/{slug}/captions/generate", status_code=202)
    def generate_project_captions(slug: str, audio_id: str, model: str = "tiny", language: str | None = None) -> dict[str, Any]:
        path = services.project(slug)
        audio = services.audio.show(Path(slug), audio_id, services.projects_root)
        audio_path = (path / audio.relative_path).resolve()
        if not audio_path.is_file() or hashlib.sha256(audio_path.read_bytes()).hexdigest() != audio.sha256:
            raise HTTPException(status_code=409, detail="Narration file is missing or its checksum is stale")
        def operation(job_id, progress):
            progress(5, "Starting PyCaps transcription")
            destination = path / "captions" / f"words-web-{job_id[:8]}.json"
            result = generate_captions(audio_path, destination, model=model, language=language)
            progress(95, "Word timings saved with narration provenance")
            result["project_path"] = str(destination.relative_to(path)).replace("\\", "/")
            return result
        try:
            return services.jobs.submit(slug, "captions.generate", operation)
        except RuntimeError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @app.get("/api/projects/{slug}/captions")
    def list_captions(slug: str) -> dict[str, Any]:
        path = services.project(slug)
        audios_by_hash = {item.sha256: item.audio_id for item in services.audio.list(Path(slug), services.projects_root)}
        items = []
        folder = path / "captions"
        if folder.is_dir():
            for file in sorted(folder.glob("*.json"), key=lambda item: item.stat().st_mtime, reverse=True):
                try:
                    raw = _read_json(file, {})
                except ProjectError:
                    raw = {}
                items.append({"name": file.name, "path": str(file.relative_to(path)).replace("\\", "/"),
                              "word_count": raw.get("word_count", len(raw.get("words", []))),
                              "provider": raw.get("provider"), "audio_sha256": raw.get("audio_sha256"),
                              "audio_id": audios_by_hash.get(raw.get("audio_sha256")),
                              "timestamp_provenance": raw.get("timestamp_provenance"),
                              "manual_edit": bool(raw.get("manual_edit")),
                              "updated_at": datetime.fromtimestamp(file.stat().st_mtime, timezone.utc).isoformat()})
        subtitle_state = None
        try:
            subtitle_state = services.subtitles.status(Path(slug), services.projects_root)
        except (ProjectError, TypeError):
            pass
        return {"timings": items, "subtitle_state": subtitle_state}

    @app.get("/api/projects/{slug}/captions/timing/{filename}")
    def get_caption_timing(slug: str, filename: str) -> dict[str, Any]:
        path = services.project(slug)
        if Path(filename).name != filename or not filename.lower().endswith(".json"):
            raise HTTPException(status_code=400, detail="Invalid caption timing filename")
        folder = (path / "captions").resolve()
        source = (folder / filename).resolve()
        try:
            source.relative_to(folder)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="Caption path escapes the project") from exc
        data = _read_json(source)
        if not isinstance(data, dict) or not isinstance(data.get("words"), list):
            raise HTTPException(status_code=422, detail="Caption artifact does not contain word timings")
        audio_id = next((item.audio_id for item in services.audio.list(Path(slug), services.projects_root)
                         if item.sha256 == data.get("audio_sha256")), None)
        return {**data, "filename": filename, "audio_id": audio_id}

    @app.put("/api/projects/{slug}/captions/timing/{filename}", status_code=201)
    def save_caption_timing(slug: str, filename: str, request: CaptionTimingEdit) -> dict[str, Any]:
        path = services.project(slug)
        if Path(filename).name != filename or not filename.lower().endswith(".json"):
            raise HTTPException(status_code=400, detail="Invalid caption timing filename")
        caption_dir = (path / "captions").resolve()
        source = (caption_dir / filename).resolve()
        try:
            source.relative_to(caption_dir)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="Caption path escapes the project") from exc
        original = _read_json(source)
        if not isinstance(original, dict) or original.get("provider") != "pycaps" or not isinstance(original.get("words"), list):
            raise HTTPException(status_code=422, detail="Only PyCaps word timing artifacts can be edited here")
        try:
            audio = services.audio.show(Path(slug), request.audio_id, services.projects_root)
        except ProjectError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        if audio.sha256 != original.get("audio_sha256"):
            raise HTTPException(status_code=409, detail="Caption timing source is bound to a different narration checksum")
        audio_path = (path / audio.relative_path).resolve()
        try:
            audio_path.relative_to(path.resolve())
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="Narration path escapes the project") from exc
        if not audio_path.is_file() or sha256_file(audio_path) != audio.sha256:
            raise HTTPException(status_code=409, detail="Bound narration is missing or its checksum is stale")
        duration = audio.technical_metadata.get("duration_seconds")
        words = []
        previous_end = 0.0
        for index, word in enumerate(request.words, start=1):
            text = word.text.strip()
            if not text or word.end_seconds <= word.start_seconds:
                raise HTTPException(status_code=422, detail=f"Caption word {index} must have text and a positive time range")
            if word.start_seconds < previous_end:
                raise HTTPException(status_code=422, detail=f"Caption word {index} overlaps the previous word")
            if not isinstance(duration, (int, float)) or word.end_seconds > duration + 0.05:
                raise HTTPException(status_code=422, detail=f"Caption word {index} exceeds the verified narration duration")
            words.append({"text": text, "start_seconds": word.start_seconds, "end_seconds": word.end_seconds})
            previous_end = word.end_seconds
        folder = (path / "captions").resolve()
        try:
            folder.relative_to(path.resolve())
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="Caption directory escapes the project") from exc
        folder.mkdir(parents=True, exist_ok=True)
        versions = sorted(folder.glob("words-edit-[0-9][0-9][0-9].json"))
        next_version = int(versions[-1].stem[-3:]) + 1 if versions else 1
        version = f"{next_version:03d}"
        edited = dict(original)
        edited.update({"words": words, "word_count": len(words), "manual_edit": True,
                       "timestamp_provenance": "manual_review_of_asr",
                       "source_timestamp_provenance": original.get("source_timestamp_provenance", original.get("timestamp_provenance")),
                       "edited_from": filename, "edit_version": version, "edited_at": _now()})
        target = folder / f"words-edit-{version}.json"
        _write_json_atomic(target, edited, exclusive=True)
        return {"saved": True, "filename": target.name, "version": version,
                "word_count": len(words), "audio_id": audio.audio_id,
                "timestamp_provenance": edited["timestamp_provenance"]}

    @app.get("/api/projects/{slug}/captions/style")
    def get_caption_style(slug: str) -> dict[str, Any]:
        path = services.project(slug)
        saved = _read_json(path / "remotion" / "caption-style.json")
        if saved is not None:
            return saved
        return CaptionStyle().model_dump()

    @app.put("/api/projects/{slug}/captions/style")
    def save_caption_style(slug: str, request: CaptionStyle) -> dict[str, Any]:
        path = services.project(slug)
        data = request.model_dump()
        _write_json_atomic(path / "remotion" / "caption-style.json", data)
        return data

    @app.get("/api/presets/captions")
    def list_caption_presets() -> dict[str, Any]:
        with services.preset_lock:
            payload = _read_json(services.presets_path, {"schema_version": 1, "caption_styles": []})
            if not isinstance(payload, dict) or payload.get("schema_version") != 1 or not isinstance(payload.get("caption_styles"), list):
                raise HTTPException(status_code=500, detail="Caption preset library is malformed")
            return {"presets": payload["caption_styles"]}

    @app.post("/api/presets/captions", status_code=201)
    def create_caption_preset(request: CaptionPresetCreate) -> dict[str, Any]:
        name = request.name.strip()
        if not name:
            raise HTTPException(status_code=422, detail="Preset name cannot be blank")
        with services.preset_lock:
            payload = _read_json(services.presets_path, {"schema_version": 1, "caption_styles": []})
            if not isinstance(payload, dict) or payload.get("schema_version") != 1 or not isinstance(payload.get("caption_styles"), list):
                raise HTTPException(status_code=500, detail="Caption preset library is malformed")
            if any(item.get("name", "").casefold() == name.casefold() for item in payload["caption_styles"] if isinstance(item, dict)):
                raise HTTPException(status_code=409, detail="A caption preset with that name already exists")
            now = _now()
            preset = {"preset_id": uuid4().hex, "name": name, "created_at": now,
                      "updated_at": now, "style": request.style.model_dump()}
            payload["caption_styles"].append(preset)
            _write_json_atomic(services.presets_path, payload)
            return preset

    @app.put("/api/presets/captions/{preset_id}")
    def update_caption_preset(preset_id: str, request: CaptionPresetUpdate) -> dict[str, Any]:
        name = request.name.strip()
        if not name:
            raise HTTPException(status_code=422, detail="Preset name cannot be blank")
        with services.preset_lock:
            payload = _read_json(services.presets_path, {"schema_version": 1, "caption_styles": []})
            if not isinstance(payload, dict) or payload.get("schema_version") != 1 or not isinstance(payload.get("caption_styles"), list):
                raise HTTPException(status_code=500, detail="Caption preset library is malformed")
            presets = payload["caption_styles"]
            target = next((item for item in presets if isinstance(item, dict) and item.get("preset_id") == preset_id), None)
            if target is None:
                raise HTTPException(status_code=404, detail="Caption preset was not found")
            if any(item.get("preset_id") != preset_id and item.get("name", "").casefold() == name.casefold()
                   for item in presets if isinstance(item, dict)):
                raise HTTPException(status_code=409, detail="A caption preset with that name already exists")
            target.update({"name": name, "style": request.style.model_dump(), "updated_at": _now()})
            _write_json_atomic(services.presets_path, payload)
            return target

    @app.get("/api/projects/{slug}/timeline")
    def get_timeline(slug: str) -> dict[str, Any]:
        services.project(slug)
        try:
            timeline = services.renderer.timeline(Path(slug), services.projects_root)
        except ProjectError as exc:
            return {"available": False, "error": str(exc), "shots": []}
        custom_path = _latest_timeline_edit(services.project(slug))
        custom = _read_json(custom_path) if custom_path else None
        timeline = _apply_timeline_edit(timeline, custom)
        timeline["available"] = True
        timeline["editable_features"] = ["shot order", "cut", "fade"]
        timeline["unsupported_features"] = ["clip trimming", "text overlays", "keyframes"]
        timeline["audio_mix_location"] = "Audio Studio"
        return timeline

    @app.put("/api/projects/{slug}/timeline")
    def save_timeline(slug: str, request: TimelineEdit) -> dict[str, Any]:
        path = services.project(slug)
        try:
            timeline = services.renderer.timeline(Path(slug), services.projects_root)
        except ProjectError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        valid_ids = {shot["shot_id"] for shot in timeline["shots"]}
        if len(set(request.shot_order)) != len(request.shot_order) or set(request.shot_order) != valid_ids:
            raise HTTPException(status_code=422, detail="Timeline must contain each current shot exactly once")
        if not set(request.transitions).issubset(valid_ids):
            raise HTTPException(status_code=422, detail="Timeline transition references an unknown shot")
        folder = path / "timeline"
        folder.mkdir(exist_ok=True)
        candidates = sorted(folder.glob("edits-[0-9][0-9][0-9].json"))
        next_version = int(candidates[-1].stem[-3:]) + 1 if candidates else 1
        target = folder / f"edits-{next_version:03d}.json"
        data = {"schema_version": 1, "version": f"{next_version:03d}", "created_at": _now(),
                "audio_id": timeline["audio_id"], "shot_order": request.shot_order,
                "transitions": {shot_id: request.transitions.get(shot_id, "cut") for shot_id in valid_ids}}
        _write_json_atomic(target, data, exclusive=True)
        return {"saved": True, "version": data["version"], "path": str(target.relative_to(path)).replace("\\", "/")}

    @app.get("/api/projects/{slug}/render/preflight")
    def render_preflight(slug: str) -> dict[str, Any]:
        path = services.project(slug)
        checks: list[dict[str, Any]] = []
        try:
            timeline = services.renderer.timeline(Path(slug), services.projects_root)
            checks.append({"id": "timeline", "status": "ready", "detail": f"{len(timeline['shots'])} validated shots"})
        except ProjectError as exc:
            timeline = None
            checks.append({"id": "timeline", "status": "blocked", "detail": str(exc)})
        try:
            plan = services.scenes.validate(Path(slug), services.projects_root)
            checks.append({"id": "scene_plan", "status": "ready", "detail": f"Scene plan {plan.version}"})
        except ProjectError as exc:
            checks.append({"id": "scene_plan", "status": "blocked", "detail": str(exc)})
        ready = bool(timeline)
        try:
            status = remotion_status()
            checks.append({"id": "remotion", "status": "ready" if status.get("available") else "blocked",
                           "detail": status.get("version") or status.get("error") or "Remotion is not installed"})
            ready = ready and bool(status.get("available"))
        except Exception as exc:
            checks.append({"id": "remotion", "status": "blocked", "detail": str(exc)})
            ready = False
        captions = sorted((path / "captions").glob("*.json")) if (path / "captions").is_dir() else []
        if timeline:
            expected_audio = next((item for item in services.audio.list(Path(slug), services.projects_root) if item.audio_id == timeline["audio_id"]), None)
            caption_ok = False
            for caption in captions:
                raw = _read_json(caption, {})
                if expected_audio and raw.get("provider") == "pycaps" and raw.get("audio_sha256") == expected_audio.sha256 and raw.get("words"):
                    caption_ok = True
                    break
            checks.append({"id": "captions", "status": "ready" if caption_ok else "blocked",
                           "detail": "Checksum-bound PyCaps word timing found" if caption_ok else "Generate PyCaps word timings for the current narration"})
            ready = ready and caption_ok
            mix_files = sorted((path / "timeline").glob("audio-mix-[0-9][0-9][0-9].json")) if (path / "timeline").is_dir() else []
            if mix_files:
                try:
                    mix_data = _read_json(mix_files[-1], {})
                    resolve_audio_mix(path, timeline, mix_data, root=services.projects_root, assets=services.assets)
                    checks.append({"id": "audio_mix", "status": "ready", "detail": f"{len(mix_data.get('tracks', []))} reviewed audio tracks"})
                except ProjectError as exc:
                    checks.append({"id": "audio_mix", "status": "blocked", "detail": str(exc)})
                    ready = False
        output_count = len(list((path / "outputs").glob("*.mp4"))) if (path / "outputs").is_dir() else 0
        return {"ready": ready, "checks": checks, "existing_output_count": output_count,
                "profile": {"width": 1080, "height": 1920, "fps": 24, "container": "MP4", "video_codec": "H.264", "audio_codec": "AAC"},
                "unsupported": ["custom render resolution/FPS/codecs", "publisher upload"]}

    @app.post("/api/projects/{slug}/render", status_code=202)
    def start_render(slug: str) -> dict[str, Any]:
        path = services.project(slug)
        preflight = render_preflight(slug)
        if not preflight["ready"]:
            raise HTTPException(status_code=409, detail={"message": "Render preflight has blockers", "checks": preflight["checks"]})
        def operation(job_id, progress):
            progress(5, "Preflight passed; preparing Remotion composition")
            destination = f"outputs/remotion-web-{job_id[:8]}.mp4"
            result = remotion_render(Path(slug), Path(destination), title=services.manifest(path).get("name", slug), root=services.projects_root)
            progress(90, "Render finished; validating the output")
            validation = remotion_validate(path / destination)
            if not validation.get("valid"):
                raise RuntimeError("Render output failed FFprobe validation")
            result["validation"] = validation
            return result
        try:
            return services.jobs.submit(slug, "render.remotion", operation)
        except RuntimeError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @app.get("/api/projects/{slug}/outputs/{filename}")
    def output_file(slug: str, filename: str) -> FileResponse:
        path = services.project(slug)
        if Path(filename).name != filename or not filename.lower().endswith(".mp4"):
            raise HTTPException(status_code=400, detail="Invalid output filename")
        output = (path / "outputs" / filename).resolve()
        try:
            output.relative_to((path / "outputs").resolve())
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="Output path escapes the project outputs directory") from exc
        if not output.is_file():
            raise HTTPException(status_code=404, detail="Output not found")
        return FileResponse(output, media_type="video/mp4", filename=filename)

    @app.get("/api/projects/{slug}/settings")
    def project_settings(slug: str) -> dict[str, Any]:
        path = services.project(slug)
        return {
            "manifest": services.manifest(path),
            "voice_provider": services.audio.provider_status(),
            "pycaps": pycaps_status(),
            "remotion": remotion_status(),
            "flow": {"available": False, "mode": "manual browser workflow"},
            "workspace_root": str(services.projects_root),
        }

    @app.get("/api/jobs")
    def list_jobs(project: str | None = None, limit: int = Query(default=100, ge=1, le=500)) -> list[dict[str, Any]]:
        if project:
            services.project(project)
        return services.jobs.list(project, limit)

    @app.get("/api/jobs/{job_id}")
    def get_job(job_id: str) -> dict[str, Any]:
        job = services.jobs.get(job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Job not found")
        return job

    @app.get("/api/jobs/{job_id}/events")
    async def job_events(job_id: str) -> StreamingResponse:
        if not services.jobs.get(job_id):
            raise HTTPException(status_code=404, detail="Job not found")
        async def stream():
            last_update = None
            while True:
                job = services.jobs.get(job_id)
                if not job:
                    yield "event: error\ndata: {\"detail\":\"Job disappeared\"}\n\n"
                    break
                if job["updated_at"] != last_update:
                    yield f"data: {json.dumps(job, ensure_ascii=False)}\n\n"
                    last_update = job["updated_at"]
                if job["status"] in TERMINAL_JOB_STATES:
                    break
                await asyncio.sleep(1)
        return StreamingResponse(stream(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

    @app.post("/api/jobs/{job_id}/cancel")
    def cancel_job(job_id: str) -> dict[str, Any]:
        try:
            return services.jobs.cancel(job_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Job not found") from exc
        except RuntimeError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    if WEB_STATIC.is_dir() and (WEB_STATIC / "index.html").is_file():
        app.mount("/assets", StaticFiles(directory=WEB_STATIC / "assets"), name="web-assets")

        @app.get("/{path:path}", include_in_schema=False)
        def frontend(path: str) -> Any:
            if path.startswith("api/"):
                raise HTTPException(status_code=404, detail="API route not found")
            requested = (WEB_STATIC / path).resolve()
            try:
                requested.relative_to(WEB_STATIC.resolve())
            except ValueError:
                requested = WEB_STATIC / "index.html"
            if path and requested.is_file():
                return FileResponse(requested)
            return FileResponse(WEB_STATIC / "index.html", media_type="text/html")

    return app


async def _copy_upload(file: UploadFile, destination: Path, *, max_bytes: int) -> int:
    destination.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    try:
        with destination.open("xb") as output:
            while chunk := await file.read(1024 * 1024):
                count += len(chunk)
                if count > max_bytes:
                    raise HTTPException(status_code=413, detail="Uploaded file exceeds the size limit")
                output.write(chunk)
            output.flush()
            os.fsync(output.fileno())
    except Exception:
        destination.unlink(missing_ok=True)
        raise
    finally:
        await file.close()
    if count == 0:
        destination.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail="Uploaded file is empty")
    return count


def _safe_upload_name(filename: str | None, extension: str) -> str:
    """Keep a safe display basename while uploads use a unique temporary directory."""
    basename = str(filename or "").replace("\\", "/").rsplit("/", 1)[-1]
    stem = re.sub(r"[^A-Za-z0-9._-]+", "_", Path(basename).stem).strip("._")[:120]
    return f"{stem or 'upload'}{extension}"


def _latest_timeline_edit(project_path: Path) -> Path | None:
    folder = project_path / "timeline"
    candidates = sorted(folder.glob("edits-[0-9][0-9][0-9].json")) if folder.is_dir() else []
    return candidates[-1] if candidates else None


def _apply_timeline_edit(timeline: dict[str, Any], edit: dict[str, Any] | None) -> dict[str, Any]:
    if not edit:
        for shot in timeline.get("shots", []):
            shot.setdefault("transition", "cut")
        return timeline
    by_id = {shot["shot_id"]: shot for shot in timeline.get("shots", [])}
    order = edit.get("shot_order", [])
    if set(order) != set(by_id) or len(order) != len(by_id):
        raise ProjectError("Saved timeline edit no longer matches the current validated scene plan")
    current = 0.0
    shots = []
    transitions = edit.get("transitions", {})
    for shot_id in order:
        shot = dict(by_id[shot_id])
        duration = float(shot["end_seconds"]) - float(shot["start_seconds"])
        shot["start_seconds"] = current
        shot["end_seconds"] = current + duration
        shot["transition"] = transitions.get(shot_id, "cut")
        current += duration
        shots.append(shot)
    timeline = dict(timeline)
    timeline["shots"] = shots
    timeline["editor_version"] = edit.get("version")
    return timeline


app = create_app()

