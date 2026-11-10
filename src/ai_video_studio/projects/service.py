"""Project creation and deterministic validation."""

from __future__ import annotations

import json
import logging
import re
from datetime import datetime
from pathlib import Path
from uuid import UUID

from ai_video_studio.projects.models import ProjectManifest

LOGGER = logging.getLogger(__name__)
MANIFEST_FILENAME = "project.json"
REQUIRED_DIRECTORIES = (
    "assets", "scenes", "audio", "subtitles", "outputs", "tmp", "logs",
    "research", "scripts", "reports",
)
OPTIONAL_DIRECTORIES = (
    "input", "input/research", "flow", "assets/generated", "assets/references", "assets/stock",
    "assets/motion-graphics", "assets/audio", "assets/thumbnails", "budget", "captions",
    "remotion", "remotion/inputs",
)
SLUG_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]*$")
REQUIRED_MANIFEST_FIELDS = {
    "project_id", "name", "created_at", "status", "aspect_ratio", "resolution", "fps", "rendering"
}
VALID_STATUSES = {"draft", "planning", "rendering", "complete", "archived"}


class ProjectError(RuntimeError):
    """An expected project operation or validation error."""


class ProjectService:
    def initialize(self, project_name: str, root: Path = Path("workspaces/projects")) -> Path:
        if not SLUG_PATTERN.fullmatch(project_name):
            raise ProjectError("Project name must contain only letters, numbers, '-' or '_'.")
        root_path = Path(root).resolve()
        project_path = root_path / project_name
        if project_path.exists():
            raise ProjectError(f"Project already exists: {project_path}")

        project_path.mkdir(parents=True, exist_ok=False)
        for directory in REQUIRED_DIRECTORIES:
            (project_path / directory).mkdir()
        for directory in OPTIONAL_DIRECTORIES:
            (project_path / directory).mkdir(parents=True)
        manifest = ProjectManifest.new(project_name)
        self._write_json(project_path / MANIFEST_FILENAME, manifest.to_dict())
        LOGGER.info("Initialized project at %s", project_path)
        return project_path

    def validate(self, project: Path, root: Path = Path("workspaces/projects")) -> Path:
        root_path = Path(root).resolve()
        supplied_path = Path(project)
        project_path = supplied_path if supplied_path.is_absolute() else root_path / supplied_path
        project_path = project_path.resolve()
        try:
            project_path.relative_to(root_path)
        except ValueError as exc:
            raise ProjectError(f"Project must be inside the workspace root: {root_path}") from exc
        if not project_path.is_dir():
            raise ProjectError(f"Project directory does not exist: {project_path}")
        manifest_path = project_path / MANIFEST_FILENAME
        if not manifest_path.is_file():
            raise ProjectError(f"Missing project manifest: {manifest_path}")
        try:
            data = json.loads(manifest_path.read_text(encoding="utf-8"))
        except UnicodeDecodeError as exc:
            raise ProjectError(f"Manifest is not UTF-8 text: {manifest_path}") from exc
        except json.JSONDecodeError as exc:
            raise ProjectError(f"Invalid JSON in {manifest_path}: {exc.msg}") from exc
        self._validate_manifest(data, manifest_path)
        missing = [name for name in REQUIRED_DIRECTORIES if not (project_path / name).is_dir()]
        if missing:
            raise ProjectError(f"Missing project directories: {', '.join(missing)}")
        return project_path

    @staticmethod
    def _validate_manifest(data: object, path: Path) -> None:
        if not isinstance(data, dict):
            raise ProjectError(f"Manifest {path} must contain a JSON object.")
        missing = sorted(REQUIRED_MANIFEST_FIELDS - data.keys())
        if missing:
            raise ProjectError(f"Manifest {path} is missing fields: {', '.join(missing)}")
        if not isinstance(data["project_id"], str):
            raise ProjectError("Manifest project_id must be a string.")
        try:
            UUID(data["project_id"])
        except (ValueError, AttributeError) as exc:
            raise ProjectError("Manifest project_id must be a UUID.") from exc
        if not isinstance(data["name"], str) or not data["name"]:
            raise ProjectError("Manifest name must be a non-empty string.")
        if not isinstance(data["created_at"], str):
            raise ProjectError("Manifest created_at must be an ISO date-time string.")
        try:
            datetime.fromisoformat(data["created_at"].replace("Z", "+00:00"))
        except ValueError as exc:
            raise ProjectError("Manifest created_at must be an ISO date-time string.") from exc
        if data["status"] not in VALID_STATUSES:
            raise ProjectError(f"Manifest status must be one of: {', '.join(sorted(VALID_STATUSES))}.")
        if data["aspect_ratio"] != "9:16":
            raise ProjectError("Manifest aspect_ratio must be '9:16'.")
        if data["fps"] != 24 or isinstance(data["fps"], bool):
            raise ProjectError("Manifest fps must be 24 in Phase 0.")
        resolution = data["resolution"]
        if not isinstance(resolution, dict):
            raise ProjectError("Manifest resolution must be an object.")
        if resolution.get("width") != 1080 or resolution.get("height") != 1920:
            raise ProjectError("Manifest resolution must be 1080x1920.")
        rendering = data["rendering"]
        if not isinstance(rendering, dict):
            raise ProjectError("Manifest rendering must be an object.")
        if rendering.get("codec") != "h264" or rendering.get("audio_codec") != "aac":
            raise ProjectError("Manifest rendering must use H.264 video and AAC audio.")
        if rendering.get("container") != "mp4":
            raise ProjectError("Manifest rendering container must be mp4.")
        for field_name in ("platform_targets", "scenes", "assets"):
            value = data.get(field_name, [])
            if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
                raise ProjectError(f"Manifest {field_name} must be an array of strings.")
        for field_name in ("estimated_duration_seconds", "actual_duration_seconds"):
            value = data.get(field_name)
            if value is not None and (isinstance(value, bool) or not isinstance(value, (int, float)) or value <= 0):
                raise ProjectError(f"Manifest {field_name} must be a positive number or null.")

    @staticmethod
    def _write_json(path: Path, data: dict) -> None:
        path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
