from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from ai_video_studio.assets.inspection import sha256_file
from ai_video_studio.phase1.services import ScriptService
from ai_video_studio.phase1.storage import ArtifactStorage
from ai_video_studio.phase4.service import AudioService
from ai_video_studio.projects.service import ProjectError

from .alignment import digest_json, validate_alignment_input
from .ass import generate_ass, validate_ass
from .fonts import resolve_font
from .models import AlignmentArtifact, AlignedSentence, AlignedWord, SubtitleArtifact, SubtitleConfig


class SubtitleService:
    """Stores checksum-bound manual alignments and authoritative ASS artifacts."""

    def __init__(self, storage: ArtifactStorage | None = None) -> None:
        self.storage = storage or ArtifactStorage()
        self.audio = AudioService(self.storage)
        self.scripts = ScriptService(self.storage)

    def _project(self, project: Path, root: Path) -> Path:
        path = self.storage.project_path(project, root)
        (path / "subtitles" / "alignments").mkdir(parents=True, exist_ok=True)
        (path / "subtitles" / "generated").mkdir(parents=True, exist_ok=True)
        return path

    def _alignment_files(self, path: Path) -> list[Path]:
        return sorted((path / "subtitles" / "alignments").glob("alignment-*.json"))

    def _subtitle_files(self, path: Path) -> list[Path]:
        return sorted((path / "subtitles" / "generated").glob("subtitle-*.json"))

    def _read_alignment(self, file: Path) -> AlignmentArtifact:
        data = json.loads(file.read_text(encoding="utf-8"))
        return AlignmentArtifact(
            alignment_id=data["alignment_id"], project_id=data["project_id"], audio_id=data["audio_id"],
            audio_sha256=data["audio_sha256"], script_version=data["script_version"], script_sha256=data["script_sha256"],
            status=data["status"], provider=data["provider"], provider_version=data.get("provider_version"),
            words=[AlignedWord(**item) for item in data["words"]],
            sentences=[AlignedSentence(**item) for item in data.get("sentences", [])],
            created_at=data["created_at"], source_filename=data.get("source_filename"),
            raw_input_sha256=data.get("raw_input_sha256"), notes=data.get("notes", []))

    def _read_subtitle(self, file: Path) -> SubtitleArtifact:
        return SubtitleArtifact(**json.loads(file.read_text(encoding="utf-8")))

    def status(self, project: Path, root: Path = Path("workspaces/projects")) -> dict:
        path = self._project(project, root)
        return {"alignments": [self._read_alignment(p).to_dict() for p in self._alignment_files(path)],
                "subtitles": [self._read_subtitle(p).to_dict() for p in self._subtitle_files(path)],
                "automatic_alignment": {"status": "unavailable", "reason": "No verified local speech or forced-alignment engine is installed"}}

    def transcript_status(self, project: Path, audio_id: str, root: Path = Path("workspaces/projects")) -> dict:
        self.audio.show(project, audio_id, root)
        return {"status": "unavailable", "provider": None, "audio_id": audio_id,
                "message": "Automatic transcription is unavailable; provide a manually verified alignment."}

    def align_status(self, project: Path, audio_id: str, script_version: str, root: Path = Path("workspaces/projects")) -> dict:
        self.audio.show(project, audio_id, root)
        self.scripts.read(project, script_version, root)
        return {"status": "unavailable", "provider": None, "audio_id": audio_id, "script_version": script_version,
                "message": "Automatic forced alignment is unavailable; use subtitles import-alignment."}

    def import_alignment(self, project: Path, audio_id: str, source: Path, root: Path = Path("workspaces/projects")) -> AlignmentArtifact:
        path = self._project(project, root)
        if source.is_symlink() or not source.is_file():
            raise ProjectError(f"Alignment file does not exist or is a symlink: {source}")
        try:
            data = json.loads(source.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ProjectError(f"Invalid alignment JSON: {source}") from exc
        audio = self.audio.show(project, audio_id, root)
        script = self.scripts.read(project, "approved", root)
        approved_bytes = (path / "scripts" / "approved.json").read_bytes()
        if audio.technical_metadata.inspection_status not in {"valid", "valid_with_warnings"} or audio.technical_metadata.duration_seconds is None:
            raise ProjectError("Manual alignment requires technically validated audio with verified duration")
        words, sentences = validate_alignment_input(
            data, audio_duration=audio.technical_metadata.duration_seconds, audio_id=audio_id,
            audio_sha256=audio.sha256, script_version=script.version, script_sha256=hashlib.sha256(approved_bytes).hexdigest(),
            script_text=script.narration_text)
        provider = str(data.get("provider") or "manual")
        if provider not in {"manual", "mfa"}:
            raise ProjectError(f"Unsupported alignment provider: {provider}")
        provider_version = data.get("provider_version")
        alignment = AlignmentArtifact(
            alignment_id=str(uuid4()), project_id=audio.project_id, audio_id=audio_id, audio_sha256=audio.sha256,
            script_version=script.version, script_sha256=hashlib.sha256(approved_bytes).hexdigest(),
            status="manually_aligned", provider=provider, provider_version=provider_version, words=words, sentences=sentences,
            created_at=datetime.now(timezone.utc).isoformat(), source_filename=source.name,
            raw_input_sha256=sha256_file(source), notes=list(data.get("notes") or []) or ["Explicitly supplied timestamps; human review remains required."])
        target = path / "subtitles" / "alignments" / f"alignment-{alignment.alignment_id}.json"
        self.storage.write_text_new(project, str(target.relative_to(path)).replace("\\", "/"), json.dumps(alignment.to_dict(), indent=2) + "\n", root)
        return alignment

    def _current_alignment(self, path: Path, alignment_id: str | None = None) -> AlignmentArtifact:
        files = self._alignment_files(path)
        if alignment_id:
            files = [p for p in files if p.stem == f"alignment-{alignment_id}"]
        if not files:
            raise ProjectError("No manual alignment artifact is available")
        return self._read_alignment(files[-1])

    def generate(self, project: Path, root: Path = Path("workspaces/projects"), alignment_id: str | None = None,
                 config_path: Path = Path("config/subtitles.json")) -> SubtitleArtifact:
        path = self._project(project, root)
        alignment = self._current_alignment(path, alignment_id)
        audio = self.audio.show(project, alignment.audio_id, root)
        script = self.scripts.read(project, "approved", root)
        approved_hash = hashlib.sha256((path / "scripts" / "approved.json").read_bytes()).hexdigest()
        if alignment.status not in {"manually_aligned", "verified"}:
            raise ProjectError("Subtitle generation requires a verified or manually_aligned artifact")
        if alignment.audio_sha256 != audio.sha256 or alignment.script_sha256 != approved_hash or script.version != alignment.script_version:
            raise ProjectError("Alignment is stale: audio or approved script checksum changed")
        if sha256_file(path / audio.relative_path) != audio.sha256:
            raise ProjectError("Audio checksum is stale")
        try:
            config_data = json.loads(config_path.read_text(encoding="utf-8")) if config_path.is_file() else {}
        except json.JSONDecodeError as exc:
            raise ProjectError(f"Invalid subtitle configuration: {config_path}") from exc
        config = SubtitleConfig(**{key: value for key, value in config_data.items() if key in SubtitleConfig.__dataclass_fields__})
        selected_font = resolve_font(config.font_name, config_data.get("fallback_fonts", ["Arial", "Nirmala UI", "Segoe UI"]))
        config.font_name = selected_font["selected"]
        ass = generate_ass(alignment.sentences, alignment.words, config)
        validate_ass(ass)
        subtitle_id = str(uuid4())
        ass_relative = f"subtitles/generated/subtitle-{subtitle_id}.ass"
        ass_path = path / ass_relative
        self.storage.write_text_new(project, ass_relative, ass, root)
        artifact = SubtitleArtifact(
            subtitle_id=subtitle_id, project_id=audio.project_id, audio_id=audio.audio_id, audio_sha256=audio.sha256,
            alignment_id=alignment.alignment_id, alignment_sha256=digest_json(alignment.to_dict()),
            script_version=script.version, script_sha256=approved_hash, config_sha256=digest_json(config.to_dict()),
            generation_version="5B-1", ass_relative_path=ass_relative, ass_sha256=sha256_file(ass_path),
            status="validated", validation={"valid": True, "word_highlight": config.word_highlight},
            created_at=datetime.now(timezone.utc).isoformat())
        artifact.selected_font = selected_font
        self.storage.write_text_new(project, f"subtitles/generated/subtitle-{subtitle_id}.json", json.dumps(artifact.to_dict(), indent=2) + "\n", root)
        return artifact

    def export_ass(self, project: Path, destination: Path | None = None, root: Path = Path("workspaces/projects"),
                   subtitle_id: str | None = None) -> dict:
        path = self._project(project, root)
        files = self._subtitle_files(path)
        if subtitle_id:
            files = [item for item in files if item.stem == f"subtitle-{subtitle_id}"]
        if not files:
            raise ProjectError("No subtitle artifact found")
        artifact = self._read_subtitle(files[-1])
        if artifact.status != "approved":
            raise ProjectError("Only an approved subtitle artifact can be exported")
        source = path / artifact.ass_relative_path
        if not source.is_file() or sha256_file(source) != artifact.ass_sha256:
            raise ProjectError("Authoritative ASS artifact is missing or has a stale checksum")
        relative = destination or Path(f"exports/subtitles/{artifact.subtitle_id}.ass")
        if relative.is_absolute():
            try:
                relative = relative.resolve().relative_to(path.resolve())
            except ValueError as exc:
                raise ProjectError("ASS export destination must remain inside the project workspace") from exc
        target = self.storage._safe_path(path, str(relative).replace("\\", "/"))
        if target.exists():
            raise ProjectError(f"Refusing to overwrite existing ASS export: {target}")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(source.read_bytes())
        provenance = {"subtitle_id": artifact.subtitle_id, "source_relative_path": artifact.ass_relative_path,
                      "source_sha256": artifact.ass_sha256, "export_relative_path": str(target.relative_to(path)).replace("\\", "/"),
                      "export_sha256": sha256_file(target), "created_at": datetime.now(timezone.utc).isoformat()}
        self.storage.write_json_new(project, f"{str(target.relative_to(path)).replace('\\', '/')}.provenance.json", provenance, root)
        return provenance

    def approve(self, project: Path, root: Path = Path("workspaces/projects"), subtitle_id: str | None = None) -> SubtitleArtifact:
        path = self._project(project, root)
        files = self._subtitle_files(path)
        if subtitle_id:
            files = [p for p in files if p.stem == f"subtitle-{subtitle_id}"]
        if not files:
            raise ProjectError("No generated subtitle artifact is available")
        artifact = self._read_subtitle(files[-1])
        if artifact.status != "validated":
            raise ProjectError("Only a validated subtitle artifact can be approved")
        audio = self.audio.show(project, artifact.audio_id, root)
        script_hash = hashlib.sha256((path / "scripts" / "approved.json").read_bytes()).hexdigest()
        alignment = self._current_alignment(path, artifact.alignment_id)
        if audio.sha256 != artifact.audio_sha256 or script_hash != artifact.script_sha256 or digest_json(alignment.to_dict()) != artifact.alignment_sha256:
            raise ProjectError("Subtitle dependencies are stale")
        ass_path = path / artifact.ass_relative_path
        if not ass_path.is_file() or sha256_file(ass_path) != artifact.ass_sha256:
            raise ProjectError("Subtitle ASS checksum is stale or missing")
        artifact.status = "approved"; artifact.approved_at = datetime.now(timezone.utc).isoformat()
        files[-1].write_text(json.dumps(artifact.to_dict(), indent=2) + "\n", encoding="utf-8")
        return artifact

    def validate(self, project: Path, root: Path = Path("workspaces/projects")) -> dict:
        path = self._project(project, root); results = []
        for file in self._subtitle_files(path):
            artifact = self._read_subtitle(file); ass_path = path / artifact.ass_relative_path
            valid = ass_path.is_file() and sha256_file(ass_path) == artifact.ass_sha256
            results.append({"subtitle_id": artifact.subtitle_id, "status": artifact.status, "valid": valid})
        return {"valid": all(item["valid"] for item in results), "subtitles": results}

    def approved_for_audio(self, project: Path, audio_id: str, root: Path = Path("workspaces/projects")) -> dict:
        path = self._project(project, root)
        for file in reversed(self._subtitle_files(path)):
            artifact = self._read_subtitle(file)
            if artifact.audio_id != audio_id or artifact.status != "approved":
                continue
            audio = self.audio.show(project, audio_id, root)
            ass = path / artifact.ass_relative_path
            if artifact.audio_sha256 != audio.sha256 or not ass.is_file() or sha256_file(ass) != artifact.ass_sha256:
                raise ProjectError("Approved subtitle artifact is stale")
            return artifact.to_dict()
        raise ProjectError("Subtitles were requested but no approved current ASS artifact exists")
