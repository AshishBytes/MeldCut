"""Phase 1 artifact storage with path and overwrite safeguards."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

from ai_video_studio.projects.service import ProjectError, ProjectService


class ArtifactStorage:
    def __init__(self, project_service: ProjectService | None = None) -> None:
        self.project_service = project_service or ProjectService()

    def project_path(self, project: Path, root: Path = Path("workspaces/projects")) -> Path:
        return self.project_service.validate(project, root)

    def read_json(self, project: Path, relative_path: str, root: Path = Path("workspaces/projects")) -> dict:
        project_path = self.project_path(project, root)
        path = self._safe_path(project_path, relative_path)
        if not path.is_file():
            raise ProjectError(f"Artifact does not exist: {path}")
        try:
            value = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise ProjectError(f"Invalid JSON in {path}: {exc.msg}") from exc
        if not isinstance(value, dict):
            raise ProjectError(f"Artifact must contain a JSON object: {path}")
        return value

    def write_json_new(self, project: Path, relative_path: str, data: dict,
                       root: Path = Path("workspaces/projects")) -> Path:
        project_path = self.project_path(project, root)
        path = self._safe_path(project_path, relative_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(data, indent=2) + "\n"
        try:
            with path.open("x", encoding="utf-8", newline="\n") as handle:
                handle.write(payload)
        except FileExistsError as exc:
            raise ProjectError(f"Refusing to overwrite existing artifact: {path}") from exc
        return path

    def write_text_new(self, project: Path, relative_path: str, content: str,
                       root: Path = Path("workspaces/projects")) -> Path:
        project_path = self.project_path(project, root)
        path = self._safe_path(project_path, relative_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            with path.open("x", encoding="utf-8", newline="\n") as handle:
                handle.write(content)
        except FileExistsError as exc:
            raise ProjectError(f"Refusing to overwrite existing artifact: {path}") from exc
        return path

    @staticmethod
    def _safe_path(project_path: Path, relative_path: str) -> Path:
        candidate = (project_path / relative_path).resolve()
        try:
            candidate.relative_to(project_path.resolve())
        except ValueError as exc:
            raise ProjectError("Artifact path must remain inside the project workspace") from exc
        return candidate
