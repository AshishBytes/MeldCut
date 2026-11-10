from __future__ import annotations

import hashlib
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from ai_video_studio.assets.inspection import sha256_file
from ai_video_studio.assets.service import AssetService
from ai_video_studio.phase1.storage import ArtifactStorage
from ai_video_studio.phase2.services import ScenePlanService
from ai_video_studio.phase4.service import AudioService
from ai_video_studio.projects.service import ProjectError

from .executables import MediaToolchain
from .inspection import inspect_video
from .models import OutputProfile, RenderManifest, RenderTimeline


class RenderService:
    def __init__(self, storage: ArtifactStorage | None = None, tools: MediaToolchain | None = None) -> None:
        self.storage = storage or ArtifactStorage()
        self.tools = tools
        self.assets = AssetService(self.storage)
        self.audio = AudioService(self.storage)
        self.scenes = ScenePlanService()
        self.profile = OutputProfile()

    def toolchain(self) -> MediaToolchain:
        if self.tools is None:
            self.tools = MediaToolchain.discover()
        return self.tools

    def _project(self, project: Path, root: Path, create_runtime_dirs: bool = True) -> Path:
        path = self.storage.project_path(project, root)
        if create_runtime_dirs:
            (path / "renders").mkdir(parents=True, exist_ok=True)
            (path / "outputs").mkdir(parents=True, exist_ok=True)
        return path

    def status(self, project: Path, root: Path = Path("workspaces/projects")) -> dict:
        path = self._project(project, root, False)
        manifests = []
        for file in sorted((path / "renders").glob("render-*.json")):
            try: manifests.append(json.loads(file.read_text(encoding="utf-8")))
            except json.JSONDecodeError: manifests.append({"path": str(file), "status": "invalid_manifest"})
        return {"renders": manifests}

    def inspect_asset(self, project: Path, asset_id: str, root: Path = Path("workspaces/projects")) -> dict:
        path = self._project(project, root)
        manifest = self.assets.read_manifest(project, root)
        asset = next((item for item in manifest.assets if item.asset_id == asset_id), None)
        if asset is None: raise ProjectError(f"Unknown asset: {asset_id}")
        if asset.asset_type != "flow_video": raise ProjectError(f"Asset is not a video asset: {asset_id}")
        media = path / asset.relative_path
        if not media.is_file(): raise ProjectError(f"Registered video is missing: {media}")
        if sha256_file(media) != asset.sha256: raise ProjectError(f"Registered video checksum is stale: {asset_id}")
        if asset.validation_status not in {"valid", "valid_with_warnings"}:
            raise ProjectError(f"Video asset is not technically validated: {asset_id} ({asset.validation_status})")
        return inspect_video(media, self.toolchain())

    def timeline(self, project: Path, root: Path = Path("workspaces/projects"), audio_id: str | None = None) -> dict:
        path = self._project(project, root)
        plan = self.scenes.validate(project, root)
        plan_path = path / "scenes" / f"scene-plan-{plan.version}.json"
        if not plan_path.is_file(): plan_path = path / "scenes" / "scene-plan.json"
        plan_hash = hashlib.sha256(plan_path.read_bytes()).hexdigest()
        audio = self._resolve_audio(project, root, audio_id)
        actual_duration = None
        audio_sha = None
        basis = "estimated_script"
        notes = []
        if audio is not None:
            audio_sha = audio.sha256
            if self._audio_current(path, audio) != audio.sha256:
                raise ProjectError("Narration audio checksum is stale")
            if audio.technical_metadata.inspection_status not in {"valid", "valid_with_warnings"} or audio.technical_metadata.duration_seconds is None:
                raise ProjectError("Narration audio requires verified FFprobe metadata before rendering")
            actual_duration = audio.technical_metadata.duration_seconds
            basis = "actual_audio"
        else:
            notes.append("No narration artifact selected; timeline uses the approved scene-plan estimate.")
        shots = []
        for shot in plan.shots:
            source = None
            if shot.asset_source == "flow_generated":
                asset_manifest = self.assets.read_manifest(project, root)
                candidates = [a for a in asset_manifest.assets if a.shot_id == shot.shot_id
                              and a.asset_type == "flow_video"
                              and self.assets.effective_review_status(asset_manifest, a) == "approved"]
                if len(candidates) != 1: raise ProjectError(f"Shot {shot.shot_id} requires exactly one approved video asset; found {len(candidates)}")
                asset = candidates[0]
                self.inspect_asset(project, asset.asset_id, root)
                source = {"asset_id": asset.asset_id, "relative_path": asset.relative_path, "sha256": asset.sha256}
            elif shot.asset_source == "motion_graphic":
                source = {"asset_source": "motion_graphic_placeholder"}
            else:
                raise ProjectError(f"Unsupported render asset source for {shot.shot_id}: {shot.asset_source}")
            shots.append({"shot_id": shot.shot_id, "order": shot.order, "start_seconds": shot.estimated_start_time, "end_seconds": shot.estimated_end_time, "duration_seconds": shot.estimated_duration, "source": source})
        if actual_duration is not None:
            scale = actual_duration / plan.estimated_total_duration
            for shot in shots:
                shot["start_seconds"] *= scale; shot["end_seconds"] *= scale; shot["duration_seconds"] *= scale
            notes.append("Shot timing is scaled from the verified actual narration duration; semantic sentence/word alignment is unavailable.")
        return RenderTimeline(plan.project_id, plan.version, plan_hash, basis, plan.estimated_total_duration, actual_duration, audio.audio_id if audio else None, audio_sha, shots, notes).to_dict()

    def prepare(self, project: Path, root: Path = Path("workspaces/projects"), audio_id: str | None = None) -> dict:
        timeline = self.timeline(project, root, audio_id)
        path = self._project(project, root)
        prepared = []
        for shot in timeline["shots"]:
            if shot["source"].get("asset_source") == "motion_graphic_placeholder":
                prepared.append(shot); continue
            asset_id = shot["source"]["asset_id"]
            asset = next(item for item in self.assets.read_manifest(project, root).assets if item.asset_id == asset_id)
            source = path / asset.relative_path
            output = path / "tmp" / f"prepared-{shot['shot_id']}-{uuid4().hex[:8]}.mp4"
            output.parent.mkdir(parents=True, exist_ok=True)
            vf = f"scale={self.profile.width}:{self.profile.height}:force_original_aspect_ratio=increase,crop={self.profile.width}:{self.profile.height},setsar=1,fps={self.profile.fps}"
            self.toolchain().run_ffmpeg(["-y", "-i", str(source), "-vf", vf, "-fps_mode", "cfr", "-an", "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", self.profile.pixel_format, str(output)])
            prepared_record = self.assets.register(project, output, shot["shot_id"], asset_type="flow_video", asset_source="external", notes=f"Phase 5A normalized derivative of {asset_id}", ffprobe_path=str(self.toolchain().ffprobe), root=root)
            output.unlink(missing_ok=True)
            prepared.append({"shot_id": shot["shot_id"], "duration_seconds": shot["duration_seconds"], "source": {"asset_id": prepared_record.asset_id, "relative_path": prepared_record.relative_path, "sha256": prepared_record.sha256}})
        result = {"timing": timeline, "prepared": prepared, "profile": self.profile.__dict__}
        self._atomic_json(path / "renders" / f"preparation-{uuid4()}.json", result)
        return result

    def execute(self, project: Path, root: Path = Path("workspaces/projects"), audio_id: str | None = None, subtitles: bool = False) -> dict:
        path = self._project(project, root)
        timeline = self.timeline(project, root, audio_id)
        subtitle_provenance = None
        if subtitles:
            from ai_video_studio.phase5b.service import SubtitleService
            subtitle_provenance = SubtitleService(self.storage).approved_for_audio(project, timeline.get("audio_id") or "", root)
        render_id = str(uuid4())
        output = path / "outputs" / f"render-{render_id}.mp4"
        manifest = RenderManifest(render_id, timeline["project_id"], timeline["scene_plan_version"], timeline["scene_plan_sha256"], timeline.get("audio_id") or "", timeline.get("audio_sha256") or "", timeline["timing_basis"], self.profile.__dict__, {"preset":"medium","crf":18,"pixel_format":self.profile.pixel_format}, timeline["shots"], str(output.relative_to(path)).replace("\\", "/"), "running", datetime.now(timezone.utc).isoformat(), subtitle_provenance=subtitle_provenance)
        manifest_path = path / "renders" / f"render-{render_id}.json"; self._atomic_json(manifest_path, manifest.to_dict())
        concat = path / "tmp" / f"concat-{render_id}.txt"; concat.parent.mkdir(parents=True, exist_ok=True)
        try:
            if timeline["audio_id"] is None: raise ProjectError("Rendering requires a verified narration audio artifact")
            if any(item["source"].get("asset_source") == "motion_graphic_placeholder" for item in timeline["shots"]): raise ProjectError("Rendering cannot execute while motion-graphic placeholders remain")
            prepared = self.prepare(project, root, audio_id)
            manifest.sources = prepared["prepared"]; self._atomic_json(manifest_path, manifest.to_dict())
            lines = []
            for item in prepared["prepared"]:
                safe_path = (path / item["source"]["relative_path"]).as_posix().replace("'", "'\\''")
                lines.append(f"file '{safe_path}'")
                lines.append(f"duration {item['duration_seconds']}")
            concat.write_text("\n".join(lines) + "\n", encoding="utf-8")
            audio = self.audio.show(project, timeline["audio_id"], root)
            args = ["-y", "-f", "concat", "-safe", "0", "-i", str(concat), "-i", str(path / audio.relative_path), "-map", "0:v:0", "-map", "1:a:0", "-t", str(timeline["actual_duration_seconds"])]
            if subtitle_provenance:
                ass_path = (path / subtitle_provenance["ass_relative_path"]).resolve()
                escaped = ass_path.as_posix().replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'")
                args.extend(["-vf", f"subtitles='{escaped}'"])
            args.extend(["-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", self.profile.pixel_format, "-r", str(self.profile.fps), "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(output)])
            process = self.toolchain().start_ffmpeg(args)
            manifest.process_id = process.pid; self._atomic_json(manifest_path, manifest.to_dict())
            try:
                _, stderr = process.communicate(timeout=300)
            except subprocess.TimeoutExpired as exc:
                process.kill(); process.communicate()
                raise ProjectError("ffmpeg render timed out after 300s") from exc
            if process.returncode != 0: raise ProjectError(f"ffmpeg failed with exit code {process.returncode}: {(stderr or '').strip()[-2000:]}")
            current_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            if current_manifest.get("status") == "cancelled":
                if output.exists(): output.unlink()
                raise ProjectError("Render was cancelled")
            validation = self.validate_output(output)
            if not validation["valid"]: raise ProjectError("Rendered output failed profile validation")
            manifest.status = "complete"; manifest.completed_at = datetime.now(timezone.utc).isoformat(); manifest.validation = validation; manifest.process_id = None
            manifest.output_sha256 = sha256_file(output)
            manifest.output_metadata = validation.get("metadata")
            manifest.tool_versions = {"ffmpeg": self.toolchain().ffmpeg_version, "ffprobe": self.toolchain().ffprobe_version}
        except ProjectError as exc:
            current_manifest = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.is_file() else {}
            if current_manifest.get("status") == "cancelled":
                if output.exists(): output.unlink()
                raise
            manifest.status = "failed"; manifest.error = str(exc); manifest.process_id = None; self._atomic_json(manifest_path, manifest.to_dict()); raise
        finally:
            if concat.exists(): concat.unlink()
        self._atomic_json(manifest_path, manifest.to_dict())
        return manifest.to_dict()

    def cancel(self, project: Path, render_id: str, root: Path = Path("workspaces/projects")) -> dict:
        path = self._project(project, root); manifest_path = path / "renders" / f"render-{render_id}.json"
        if not manifest_path.is_file(): raise ProjectError(f"Unknown render: {render_id}")
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if manifest.get("status") != "running": raise ProjectError(f"Render is not running: {render_id}")
        pid = manifest.get("process_id")
        if not pid:
            raise ProjectError(f"Render has no active process ID: {render_id}")
        result = subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True, text=True, check=False)
        if result.returncode != 0:
            raise ProjectError(f"Could not cancel render process {pid}: {(result.stderr or result.stdout).strip()}")
        manifest["status"] = "cancelled"; manifest["completed_at"] = datetime.now(timezone.utc).isoformat(); manifest["process_id"] = None
        output = path / manifest.get("output_path", "")
        if output.is_file(): output.unlink()
        self._atomic_json(manifest_path, manifest); return manifest

    def validate_output(self, output: Path) -> dict:
        metadata = inspect_video(output, self.toolchain())
        checks = {"resolution": metadata.get("width") == self.profile.width and metadata.get("height") == self.profile.height, "aspect_ratio": _aspect_matches(metadata.get("width"), metadata.get("height"), self.profile.width, self.profile.height), "frame_rate": _fps_matches(metadata.get("frame_rate"), self.profile.fps), "video_codec": metadata.get("video_codec") == self.profile.video_codec, "audio_present": metadata.get("audio_stream_present") is True, "audio_codec": metadata.get("audio_codec") == self.profile.audio_codec, "file_size": metadata.get("file_size", 0) > 0}
        return {"valid": all(checks.values()), "checks": checks, "metadata": metadata}

    def _resolve_audio(self, project: Path, root: Path, audio_id: str | None):
        artifacts = self.audio.list(project, root)
        if audio_id is not None: return next((item for item in artifacts if item.audio_id == audio_id), None) or (_ for _ in ()).throw(ProjectError(f"Unknown audio artifact: {audio_id}"))
        return artifacts[-1] if artifacts else None

    @staticmethod
    def _audio_current(path: Path, artifact) -> str | None:
        media = path / artifact.relative_path
        return sha256_file(media) if media.is_file() else None

    @staticmethod
    def _atomic_json(path: Path, data: dict) -> None:
        temp = path.with_suffix(path.suffix + ".tmp"); temp.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8"); temp.replace(path)


def _fps_matches(value: str | None, expected: int) -> bool:
    if not value or "/" not in value:
        return False
    try:
        numerator, denominator = value.split("/", 1)
        return abs(float(numerator) / float(denominator) - expected) < 0.01
    except (TypeError, ValueError, ZeroDivisionError):
        return False


def _aspect_matches(width: object, height: object, expected_width: int, expected_height: int) -> bool:
    try:
        return abs(float(width) / float(height) - expected_width / expected_height) < 0.0001
    except (TypeError, ValueError, ZeroDivisionError):
        return False
