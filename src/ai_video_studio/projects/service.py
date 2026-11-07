"""Project creation and deterministic validation."""

from __future__ import annotations

import json
import logging
import re
from pathlib import Path

from ai_video_studio.projects.models import ProjectManifest

LOGGER = logging.getLogger(__name__)
MANIFEST_FILENAME = "project.json"
REQUIRED_DIRECTORIES = ("assets", "scenes", "audio", "subtitles", "outputs", "tmp", "logs")
SLUG_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]*$")


class ProjectError(RuntimeError):
    """An expected project operation or validation error."""


class ProjectService:
    def initialize(self, project_name: str, root: Path = Path("workspaces/projects")) -> Path:
        if not SLUG_PATTERN.fullmatch(project_name):
            raise ProjectError("Project name must contain only letters, numbers, '-' or '_'.")
        project_path = root / project_name
        if project_path.exists():
            raise ProjectError(f"Project already exists: {project_path}")

        project_path.mkdir(parents=True)
        for directory in REQUIRED_DIRECTORIES:
            (project_path / directory).mkdir()
        manifest = ProjectManifest.new(project_name)
        self._write_json(project_path / MANIFEST_FILENAME, manifest.to_dict())
        LOGGER.info("Initialized project at %s", project_path)
        return project_path

    def validate(self, project: Path, root: Path = Path("workspaces/projects")) -> Path:
        project_path = project if project.is_absolute() or project.parent != Path(".") else root / project
        if not project_path.is_dir():
            raise ProjectError(f"Project directory does not exist: {project_path}")
        manifest_path = project_path / MANIFEST_FILENAME
        if not manifest_path.is_file():
            raise ProjectError(f"Missing project manifest: {manifest_path}")
        try:
            data = json.loads(manifest_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise ProjectError(f"Invalid JSON in {manifest_path}: {exc.msg}") from exc
        self._validate_manifest(data, manifest_path)
        missing = [name for name in REQUIRED_DIRECTORIES if not (project_path / name).is_dir()]
        if missing:
            raise ProjectError(f"Missing project directories: {', '.join(missing)}")
        return project_path

    @staticmethod
    def _validate_manifest(data: dict, path: Path) -> None:
        required = {"project_id", "name", "created_at", "status", "resolution", "rendering"}
        missing = sorted(required - data.keys())
        if missing:
            raise ProjectError(f"Manifest {path} is missing fields: {', '.join(missing)}")
        if data.get("aspect_ratio") != "9:16":
            raise ProjectError("Manifest aspect_ratio must be '9:16'.")
        if data.get("fps") != 24:
            raise ProjectError("Manifest fps must be 24 in Phase 0.")
        resolution = data.get("resolution", {})
        if resolution.get("width") != 1080 or resolution.get("height") != 1920:
            raise ProjectError("Manifest resolution must be 1080x1920.")
        rendering = data.get("rendering", {})
        if rendering.get("codec") != "h264" or rendering.get("audio_codec") != "aac":
            raise ProjectError("Manifest rendering must use H.264 video and AAC audio.")

    @staticmethod
    def _write_json(path: Path, data: dict) -> None:
        path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
