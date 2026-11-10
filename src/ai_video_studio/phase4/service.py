from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from ai_video_studio.assets.inspection import AUDIO_EXTENSIONS, sha256_file
from ai_video_studio.assets.service import AssetService
from ai_video_studio.budget.service import BudgetService
from ai_video_studio.phase1.storage import ArtifactStorage
from ai_video_studio.phase1.models import ScriptVersion
from ai_video_studio.projects.service import ProjectError

from .inspection import inspect_audio
from .models import AudioAnalysis, AudioArtifact, AudioProviderMetadata
from .providers import VoiceStudioProvider


class AudioService:
    def __init__(self, storage: ArtifactStorage | None = None) -> None:
        self.storage = storage or ArtifactStorage()
        self.assets = AssetService(self.storage)

    def _project(self, project: Path, root: Path) -> Path:
        path = self.storage.project_path(project, root)
        (path / "audio").mkdir(parents=True, exist_ok=True)
        (path / "assets" / "audio").mkdir(parents=True, exist_ok=True)
        return path

    def _manifest_path(self, path: Path) -> Path:
        return path / "audio" / "manifest.json"

    def _read_manifest(self, path: Path) -> list[AudioArtifact]:
        manifest = self._manifest_path(path)
        if not manifest.is_file():
            return []
        try:
            data = json.loads(manifest.read_text(encoding="utf-8"))
            return [AudioArtifact.from_dict(item) for item in data.get("artifacts", [])]
        except (json.JSONDecodeError, TypeError, ValueError) as exc:
            raise ProjectError(f"Invalid audio manifest: {manifest}") from exc

    def _write_manifest(self, path: Path, artifacts: list[AudioArtifact]) -> None:
        manifest = self._manifest_path(path)
        temp = manifest.with_suffix(".json.tmp")
        temp.write_text(json.dumps({"schema_version": 1, "artifacts": [item.to_dict() for item in artifacts]}, indent=2) + "\n", encoding="utf-8")
        temp.replace(manifest)

    def _read_artifact(self, path: Path, audio_id: str) -> AudioArtifact:
        artifact = next((item for item in self._read_manifest(path) if item.audio_id == audio_id), None)
        if artifact is None:
            raise ProjectError(f"Unknown audio artifact: {audio_id}")
        return artifact

    @staticmethod
    def _current_audio_hash(path: Path, artifact: AudioArtifact) -> str | None:
        media_path = path / artifact.relative_path
        if not media_path.is_file():
            return None
        return sha256_file(media_path)

    def import_manual(self, project: Path, source_file: Path, script_version: str | None = None, root: Path = Path("workspaces/projects")) -> AudioArtifact:
        path = self._project(project, root)
        source_input = Path(source_file).expanduser()
        if source_input.is_symlink():
            raise ProjectError("Symlink audio sources are not allowed")
        source = source_input.resolve()
        if not source.is_file():
            raise ProjectError(f"Audio file does not exist: {source}")
        if source.suffix.lower() not in AUDIO_EXTENSIONS:
            raise ProjectError(f"Unsupported audio extension: {source.suffix}")
        if source.stat().st_size == 0:
            raise ProjectError("Audio file is zero bytes")
        project_manifest = json.loads((path / "project.json").read_text(encoding="utf-8"))
        approved = path / "scripts" / "approved.json"
        if not approved.is_file():
            raise ProjectError("An approved script is required before importing narration")
        approved_bytes = approved.read_bytes()
        approved_data = json.loads(approved_bytes.decode("utf-8"))
        bound_version = script_version or approved_data.get("version")
        if bound_version != approved_data.get("version"):
            raise ProjectError("Audio must be bound to the current approved script version")
        digest = sha256_file(source)
        artifacts = self._read_manifest(path)
        duplicate = any(item.sha256 == digest for item in artifacts)
        audio_id = str(uuid4())
        asset_record = self.assets.register(path, source, asset_type="narration_audio", asset_source="manual_upload", notes="Phase 4 manual narration import", root=path.parent)
        target = path / asset_record.relative_path
        status, metadata, warnings = inspect_audio(target)
        if duplicate:
            warnings.append("duplicate SHA-256 content")
        artifact = AudioArtifact(
            audio_id=audio_id, project_id=project_manifest["project_id"],
            provider=AudioProviderMetadata("manual", "imported", notes="Manual file import"),
            original_filename=source.name, stored_filename=target.name,
            relative_path=str(target.relative_to(path)).replace("\\", "/"), sha256=digest,
            file_size=target.stat().st_size,
            source_provenance={"source_filename": source.name, "source_path_sha256": hashlib.sha256(str(source).encode()).hexdigest()},
            script_version=bound_version, script_sha256=hashlib.sha256(approved_bytes).hexdigest(),
            created_at=datetime.now(timezone.utc).isoformat(),
            technical_metadata=self._technical(status, target.stat().st_size, metadata, warnings),
        )
        artifacts.append(artifact)
        self._write_manifest(path, artifacts)
        return artifact

    def generate_voicestudio(
        self,
        project: Path,
        *,
        voice: str | None = None,
        model: str | None = None,
        speed: float | None = None,
        guidance_scale: float | None = None,
        language: str | None = None,
        retries: int | None = None,
        force: bool = False,
        root: Path = Path("workspaces/projects"),
    ) -> AudioArtifact:
        """Synthesize the exact approved narration and register its immutable audio output."""
        path = self._project(project, root)
        approved = path / "scripts" / "approved.json"
        if not approved.is_file():
            raise ProjectError("An approved script is required before voice generation")
        approved_bytes = approved.read_bytes()
        try:
            script = ScriptVersion.from_dict(json.loads(approved_bytes.decode("utf-8")))
        except (json.JSONDecodeError, UnicodeDecodeError, ValueError) as exc:
            raise ProjectError("The approved script artifact is invalid") from exc
        if script.approval_status != "approved" or script.workflow_status != "approved":
            raise ProjectError("The script artifact is not explicitly approved")
        if script.project_id != json.loads((path / "project.json").read_text(encoding="utf-8"))["project_id"]:
            raise ProjectError("The approved script belongs to a different project")

        provider = VoiceStudioProvider()
        voice = voice or provider.default_voice
        model = model or provider.default_model
        if speed is None:
            speed = provider.default_speed
        if guidance_scale is None:
            guidance_scale = provider.default_guidance_scale
        if retries is None:
            retries = provider.default_retries
        if language is None:
            language = script.language or None
        script_hash = hashlib.sha256(approved_bytes).hexdigest()
        settings = {"provider": VoiceStudioProvider.name, "model": model, "voice": voice,
                    "speed": speed, "guidance_scale": guidance_scale,
                    "language": language, "response_format": "wav"}
        synthesis_hash = hashlib.sha256(json.dumps(
            {"script_sha256": script_hash, **settings}, sort_keys=True, separators=(",", ":")
        ).encode("utf-8")).hexdigest()

        artifacts = self._read_manifest(path)
        if not force:
            for existing in reversed(artifacts):
                media = path / existing.relative_path
                if (existing.script_sha256 == script_hash
                        and existing.provider.provider == VoiceStudioProvider.name
                        and existing.provider.response_metadata.get("synthesis_sha256") == synthesis_hash
                        and media.is_file() and sha256_file(media) == existing.sha256):
                    inspection_status, technical, warnings = inspect_audio(media)
                    if inspection_status == "uninspectable":
                        return existing
                    if inspection_status in {"valid", "valid_with_warnings"}:
                        existing.technical_metadata = self._technical(inspection_status, media.stat().st_size, technical, warnings)
                        if inspection_status in {"valid", "valid_with_warnings"}:
                            existing.provider.provider_status = "generated"
                            self._write_manifest(path, artifacts)
                            self._complete_generation_job(path, existing, inspection_status)
                        return existing

        job_id = str(uuid4())
        job = {
            "job_id": job_id, "status": "running", "started_at": datetime.now(timezone.utc).isoformat(),
            "completed_at": None, "provider": VoiceStudioProvider.name,
            "script_version": script.version, "script_sha256": script_hash,
            "synthesis_sha256": synthesis_hash, "settings": settings,
            "output_path": None, "error": None,
        }
        jobs = self._read_generation_jobs(path)
        jobs.append(job)
        self._write_generation_jobs(path, jobs)

        temporary_output = path / "audio" / f".voiceover-{job_id}.wav"
        try:
            result = provider.synthesize(
                script.narration_text, temporary_output, voice=voice, model=model, speed=speed,
                guidance_scale=guidance_scale, language=language, retries=retries,
            )
            asset_record = self.assets.register(
                path, temporary_output, asset_type="narration_audio",
                asset_source="tts_generated",
                notes=f"Generated from approved script {script.version}", root=path.parent,
            )
            target = path / asset_record.relative_path
            inspection_status, technical, warnings = inspect_audio(target)
            artifact = AudioArtifact(
                audio_id=str(uuid4()), project_id=script.project_id,
                provider=AudioProviderMetadata(
                    VoiceStudioProvider.name,
                    "generated" if inspection_status in {"valid", "valid_with_warnings"} else "generated_unverified",
                    response_metadata={**(result.metadata or {}), "synthesis_sha256": synthesis_hash,
                                       "job_id": job_id},
                    notes="VoiceStudio local speech API; narration bytes are bound to the approved script checksum.",
                ),
                original_filename=target.name, stored_filename=target.name,
                relative_path=target.relative_to(path).as_posix(), sha256=sha256_file(target),
                file_size=target.stat().st_size,
                source_provenance={"approved_script_version": script.version,
                                   "approved_script_sha256": script_hash,
                                   "provider_job_id": job_id},
                script_version=script.version, script_sha256=script_hash,
                created_at=datetime.now(timezone.utc).isoformat(),
                technical_metadata=self._technical(inspection_status, target.stat().st_size, technical, warnings),
            )
            artifacts.append(artifact)
            self._write_manifest(path, artifacts)
            job.update({
                "status": "complete" if inspection_status in {"valid", "valid_with_warnings"} else "needs_attention",
                "completed_at": datetime.now(timezone.utc).isoformat(),
                "output_path": artifact.relative_path,
                "audio_id": artifact.audio_id,
                "inspection_status": inspection_status,
                "error": None if inspection_status in {"valid", "valid_with_warnings"}
                else "Generated audio is preserved but was not technically verified; install/configure FFprobe and validate it.",
            })
            self._replace_generation_job(path, jobs, job)
            return artifact
        except BaseException as exc:
            job.update({
                "status": "interrupted" if isinstance(exc, KeyboardInterrupt) else "failed",
                "completed_at": datetime.now(timezone.utc).isoformat(),
                "error": str(exc)[:500],
            })
            self._replace_generation_job(path, jobs, job)
            raise
        finally:
            temporary_output.unlink(missing_ok=True)

    def generation_status(self, project: Path, root: Path = Path("workspaces/projects")) -> dict:
        path = self._project(project, root)
        return {"jobs": self._read_generation_jobs(path)}

    def _read_generation_jobs(self, path: Path) -> list[dict]:
        log_path = path / "audio" / "generation-log.json"
        if not log_path.is_file():
            return []
        try:
            value = json.loads(log_path.read_text(encoding="utf-8"))
            jobs = value.get("jobs", []) if isinstance(value, dict) else None
            if not isinstance(jobs, list) or not all(isinstance(item, dict) for item in jobs):
                raise ValueError("jobs must be an array of objects")
            return jobs
        except (OSError, json.JSONDecodeError, ValueError) as exc:
            raise ProjectError(f"Invalid audio generation log: {log_path}") from exc

    def _write_generation_jobs(self, path: Path, jobs: list[dict]) -> None:
        log_path = path / "audio" / "generation-log.json"
        temporary = log_path.with_suffix(f".{uuid4().hex}.tmp")
        temporary.write_text(json.dumps({"schema_version": 1, "jobs": jobs}, indent=2) + "\n", encoding="utf-8")
        temporary.replace(log_path)

    def _replace_generation_job(self, path: Path, jobs: list[dict], updated: dict) -> None:
        for index, job in enumerate(jobs):
            if job.get("job_id") == updated.get("job_id"):
                jobs[index] = updated
                break
        self._write_generation_jobs(path, jobs)

    def _complete_generation_job(self, path: Path, artifact: AudioArtifact, inspection_status: str) -> None:
        job_id = artifact.provider.response_metadata.get("job_id")
        jobs = self._read_generation_jobs(path)
        for job in jobs:
            if job.get("job_id") == job_id:
                job.update({"status": "complete", "completed_at": datetime.now(timezone.utc).isoformat(),
                            "output_path": artifact.relative_path, "audio_id": artifact.audio_id,
                            "inspection_status": inspection_status, "error": None})
                self._write_generation_jobs(path, jobs)
                return

    @staticmethod
    def _technical(status: str, size: int, metadata: dict, warnings: list[str]):
        from .models import TechnicalMediaMetadata
        return TechnicalMediaMetadata(status, size, metadata.get("container"), metadata.get("codec"), metadata.get("duration_seconds"), metadata.get("sample_rate_hz"), metadata.get("channels"), metadata.get("bitrate"), metadata.get("stream_metadata", []), warnings)

    def list(self, project: Path, root: Path = Path("workspaces/projects")) -> list[AudioArtifact]:
        return self._read_manifest(self._project(project, root))

    def show(self, project: Path, audio_id: str, root: Path = Path("workspaces/projects")) -> AudioArtifact:
        return self._read_artifact(self._project(project, root), audio_id)

    def validate(self, project: Path, root: Path = Path("workspaces/projects")) -> dict:
        path = self._project(project, root)
        results = []
        for artifact in self._read_manifest(path):
            media_path = path / artifact.relative_path
            status, _, warnings = inspect_audio(media_path)
            results.append({"audio_id": artifact.audio_id, "status": status, "warnings": warnings})
        return {"artifacts": results, "valid": all(item["status"] in {"valid", "valid_with_warnings"} for item in results)}

    def analyze(self, project: Path, audio_id: str, root: Path = Path("workspaces/projects")) -> AudioArtifact:
        path = self._project(project, root)
        artifact = self._read_artifact(path, audio_id)
        artifact.analysis = AudioAnalysis(status="pending", notes=["No verified local speech-analysis or alignment engine is installed or documented."])
        artifacts = [artifact if item.audio_id == audio_id else item for item in self._read_manifest(path)]
        self._write_manifest(path, artifacts)
        return artifact

    def align(self, project: Path, audio_id: str, script_version: str, root: Path = Path("workspaces/projects")) -> AudioArtifact:
        path = self._project(project, root)
        artifact = self._read_artifact(path, audio_id)
        if self._current_audio_hash(path, artifact) != artifact.sha256:
            raise ProjectError("Audio alignment is stale because the stored audio content changed")
        approved = path / "scripts" / "approved.json"
        approved_bytes = approved.read_bytes() if approved.is_file() else b""
        approved_data = json.loads(approved_bytes.decode("utf-8")) if approved_bytes else {}
        if artifact.script_version != script_version or artifact.script_sha256 != hashlib.sha256(approved_bytes).hexdigest() or approved_data.get("version") != script_version:
            raise ProjectError("Audio alignment is stale or bound to a different approved script")
        artifact.analysis.status = "pending"
        artifact.analysis.notes = ["Alignment pending: no verified speech recognition or forced-alignment engine is available."]
        artifacts = [artifact if item.audio_id == audio_id else item for item in self._read_manifest(path)]
        self._write_manifest(path, artifacts)
        return artifact

    def timeline(self, project: Path, audio_id: str, root: Path = Path("workspaces/projects")) -> dict:
        path = self._project(project, root)
        artifact = self._read_artifact(path, audio_id)
        duration = artifact.technical_metadata.duration_seconds
        scene_files = sorted((path / "scenes").glob("scene-plan-*.json"))
        scene_path = (path / "scenes" / "scene-plan.json") if (path / "scenes" / "scene-plan.json").is_file() else (scene_files[-1] if scene_files else None)
        scene_version = None
        scene_hash = None
        if scene_path is not None:
            scene_hash = hashlib.sha256(scene_path.read_bytes()).hexdigest()
            try:
                scene_version = json.loads(scene_path.read_text(encoding="utf-8")).get("version")
            except json.JSONDecodeError as exc:
                raise ProjectError(f"Invalid scene plan JSON: {scene_path}") from exc
        result = {"audio_id": audio_id, "audio_sha256": artifact.sha256, "script_version": artifact.script_version, "script_sha256": artifact.script_sha256, "scene_plan_version": scene_version, "scene_plan_sha256": scene_hash, "timing_basis": "actual_audio", "status": "pending", "actual_duration_seconds": duration, "estimated_duration_seconds": None, "shots": [], "notes": []}
        if self._current_audio_hash(path, artifact) != artifact.sha256:
            result["status"] = "stale_audio"
            result["notes"].append("The stored audio file no longer matches its registered SHA-256 checksum.")
            return result
        if artifact.technical_metadata.inspection_status not in {"valid", "valid_with_warnings"}:
            result["notes"].append("Proportional scaling requires verified FFprobe duration; no timeline was generated.")
            return result
        if duration is None:
            result["notes"].append("Actual audio duration is unavailable until FFprobe can inspect the file.")
            return result
        if scene_path is None:
            result["notes"].append("No scene plan is available for timing recalculation.")
            return result
        scene = json.loads(scene_path.read_text(encoding="utf-8"))
        source_total = float(scene.get("estimated_total_duration", 0))
        result["estimated_duration_seconds"] = source_total or None
        if source_total <= 0:
            result["notes"].append("Scene plan has no positive estimated duration.")
            return result
        scale = duration / source_total
        for shot in scene.get("shots", []):
            result["shots"].append({"shot_id": shot["shot_id"], "start_seconds": shot["estimated_start_time"] * scale, "end_seconds": shot["estimated_end_time"] * scale, "duration_seconds": shot["estimated_duration"] * scale, "mapping_basis": "proportional_scene_estimate"})
        result["status"] = "provisional_mapping" if artifact.analysis.status != "successful" else "successful"
        result["notes"].append("Shot timing is proportionally recalculated from the scene estimate; sentence and word timestamps require verified alignment.")
        return result

    def provider_status(self, provider: str = "voicestudio_local_api") -> dict:
        if provider == "manual":
            return {"provider": "manual", "status": "available"}
        return self._provider(provider).status().__dict__

    def provider_test(self, provider: str = "voicestudio_local_api") -> dict:
        if provider == "manual":
            return {"provider": "manual", "status": "available"}
        return self._provider(provider).test_connection().__dict__

    @staticmethod
    def _provider(provider: str):
        if provider == "voicestudio_local_api":
            return VoiceStudioProvider()
        raise ProjectError(f"Unknown audio provider: {provider}")
