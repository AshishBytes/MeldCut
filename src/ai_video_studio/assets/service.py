from __future__ import annotations
import json, mimetypes, shutil
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4
from ai_video_studio.phase1.storage import ArtifactStorage
from ai_video_studio.projects.service import ProjectError
from .inspection import VIDEO_EXTENSIONS, sha256_file, inspect_media
from .models import AssetManifest, AssetRecord

class AssetService:
    def __init__(self, storage: ArtifactStorage | None = None) -> None: self.storage = storage or ArtifactStorage()
    def ensure_directories(self, project: Path, root: Path = Path("workspaces/projects")) -> Path:
        p = self.storage.project_path(project, root)
        for name in ("assets/generated", "assets/references", "assets/stock", "assets/motion-graphics", "assets/audio", "assets/thumbnails", "budget"):
            (p / name).mkdir(parents=True, exist_ok=True)
        return p
    def _manifest(self, p: Path) -> AssetManifest:
        path = p / "assets" / "manifest.json"
        if not path.exists(): return AssetManifest()
        try: return AssetManifest.from_dict(json.loads(path.read_text(encoding="utf-8")))
        except (json.JSONDecodeError, ValueError) as exc: raise ProjectError(f"Invalid asset manifest: {exc}") from exc
    def _write(self, p: Path, manifest: AssetManifest) -> None:
        path = p / "assets" / "manifest.json"; tmp = path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(manifest.to_dict(), indent=2) + "\n", encoding="utf-8"); tmp.replace(path)
    def register(self, project: Path, source_file: Path, shot_id: str | None = None, *, asset_type: str = "flow_video", asset_source: str = "flow_generated", scene_id: str | None = None, attempt_id: str | None = None, prompt_id: str | None = None, prompt_version: str | None = None, notes: str = "", ffprobe_path: str | None = None, root: Path = Path("workspaces/projects")) -> AssetRecord:
        p = self.ensure_directories(project, root)
        source_input = Path(source_file).expanduser()
        if source_input.is_symlink(): raise ProjectError("Symlink sources are not allowed")
        source = source_input.resolve()
        if not source.is_file(): raise ProjectError(f"Asset file does not exist: {source}")
        if source.suffix.lower() not in VIDEO_EXTENSIONS and asset_type == "flow_video": raise ProjectError("Flow video registration requires a supported video extension")
        if shot_id:
            scene_files = list((p / "scenes").glob("scene-plan-*.json")) + ([p / "scenes" / "scene-plan.json"] if (p / "scenes" / "scene-plan.json").is_file() else [])
            if scene_files:
                try:
                    scene = json.loads(sorted(set(scene_files), key=lambda f: f.stat().st_mtime)[-1].read_text(encoding="utf-8"))
                    if shot_id not in {s.get("shot_id") for s in scene.get("shots", [])}: raise ProjectError(f"Unknown shot ID: {shot_id}")
                except json.JSONDecodeError as exc: raise ProjectError("Invalid scene plan JSON") from exc
        manifest = self._manifest(p); digest = sha256_file(source)
        if any(a.relative_path == str(source.relative_to(p)).replace("\\", "/") for a in manifest.assets if source.is_relative_to(p)): raise ProjectError("Asset is already registered")
        shot = shot_id or "unassigned"
        target_dir = p / "assets" / "generated" / shot if asset_type == "flow_video" else p / "assets" / ({"reference_image":"references", "stock_footage":"stock", "motion_graphic":"motion-graphics", "narration_audio":"audio", "music":"audio", "sound_effect":"audio", "thumbnail":"thumbnails"}.get(asset_type, "references"))
        target_dir.mkdir(parents=True, exist_ok=True)
        base = f"{shot}_{uuid4().hex[:8]}_v1{source.suffix.lower()}" if shot_id else f"asset_{uuid4().hex[:8]}_v1{source.suffix.lower()}"
        target = target_dir / base
        shutil.copy2(source, target)
        status, metadata, warnings = inspect_media(target, ffprobe_path=ffprobe_path)
        duplicate = any(a.sha256 == digest for a in manifest.assets)
        if duplicate and status == "valid": status = "valid_with_warnings"
        record = AssetRecord(str(uuid4()), json.loads((p / "project.json").read_text(encoding="utf-8"))["project_id"], shot_id, scene_id, asset_type, source.name, target.name, str(target.relative_to(p)).replace("\\", "/"), target.stat().st_size, digest, mimetypes.guess_type(target.name)[0], target.suffix.lower(), datetime.now(timezone.utc).isoformat(), asset_source, attempt_id, prompt_id, prompt_version, status, "unreviewed", metadata, "; ".join(warnings + (["duplicate SHA-256"] if duplicate else [])) if warnings or duplicate else notes)
        manifest.assets.append(record); manifest.manifest_version += 1; manifest.events.append({"event":"registered","asset_id":record.asset_id,"at":record.registered_at})
        self._write(p, manifest); return record
    def read_manifest(self, project: Path, root: Path = Path("workspaces/projects")) -> AssetManifest: return self._manifest(self.storage.project_path(project, root))
    @staticmethod
    def effective_review_status(manifest: AssetManifest, asset: AssetRecord) -> str:
        status = asset.review_status
        for event in manifest.events:
            if event.get("event") == "reviewed" and event.get("asset_id") == asset.asset_id:
                status = event.get("review_status", status)
        return status

    def record_review(self, project: Path, asset_id: str, status: str, notes: str = "", root: Path = Path("workspaces/projects")) -> dict:
        if status not in {"approved", "rejected"}:
            raise ProjectError("Asset review status must be approved or rejected")
        p = self.storage.project_path(project, root)
        manifest = self._manifest(p)
        asset = next((item for item in manifest.assets if item.asset_id == asset_id), None)
        if asset is None:
            raise ProjectError(f"Unknown asset: {asset_id}")
        if status == "approved":
            media = p / asset.relative_path
            if asset.validation_status not in {"valid", "valid_with_warnings"} or not media.is_file():
                raise ProjectError("An asset must exist and pass technical validation before approval")
            if sha256_file(media) != asset.sha256:
                raise ProjectError("An asset with a stale checksum cannot be approved")
        event = {"event": "reviewed", "asset_id": asset_id, "review_status": status,
                 "at": datetime.now(timezone.utc).isoformat(), "notes": notes}
        manifest.events.append(event)
        manifest.manifest_version += 1
        self._write(p, manifest)
        return event

    def scan(self, project: Path, root: Path = Path("workspaces/projects")) -> dict:
        p = self.ensure_directories(project, root); manifest = self._manifest(p); listed = {p / a.relative_path for a in manifest.assets}; files = [f for f in (p / "assets").rglob("*") if f.is_file() and f.name != "manifest.json"]
        hashes: dict[str, list[str]] = {}; unregistered = []
        for f in files:
            if f not in listed: unregistered.append(str(f.relative_to(p)).replace("\\", "/"))
            try: hashes.setdefault(sha256_file(f), []).append(str(f.relative_to(p)).replace("\\", "/"))
            except OSError: pass
        return {"registered": len(manifest.assets), "files": len(files), "unregistered": unregistered, "duplicate_hashes": [v for v in hashes.values() if len(v) > 1], "missing": [a.relative_path for a in manifest.assets if not (p / a.relative_path).is_file()]}
    def validate(self, project: Path, root: Path = Path("workspaces/projects")) -> dict:
        p = self.storage.project_path(project, root); manifest = self._manifest(p); issues = self.scan(project, root)
        records = []
        for a in manifest.assets:
            status, meta, warnings = inspect_media(p / a.relative_path)
            records.append({"asset_id": a.asset_id, "status": status, "warnings": warnings, "metadata": meta})
            if status in {"invalid", "missing", "uninspectable"}: issues.setdefault(status, []).append(a.asset_id)
        issues["records"] = records; issues["valid"] = not any(issues.get(k) for k in ("unregistered", "missing", "invalid", "uninspectable")); return issues
    def has_valid_asset(self, project_path: Path, shot_id: str, attempt_id: str | None = None) -> bool:
        manifest = self._manifest(project_path)
        return any(a.shot_id == shot_id and a.asset_type == "flow_video" and a.validation_status in {"valid", "valid_with_warnings"} and (attempt_id is None or a.generation_attempt_id == attempt_id) and (project_path / a.relative_path).is_file() for a in manifest.assets)
