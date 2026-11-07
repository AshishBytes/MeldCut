"""Deterministic Phase 1 artifact services."""

from __future__ import annotations

import json
import hashlib
import re
from dataclasses import replace
from pathlib import Path

from ai_video_studio.phase1.duration import estimate_duration
from ai_video_studio.phase1.models import (
    ArtifactValidationError, FactCheckReport, ResearchPackage, ScriptVersion, SourceReference,
)
from ai_video_studio.phase1.storage import ArtifactStorage
from ai_video_studio.projects.service import ProjectError

VERSION_PATTERN = re.compile(r"^(?:draft-)?([0-9]{3})$")


class Phase1Error(ProjectError):
    """An expected Phase 1 workflow or artifact error."""


def _model_error(exc: ArtifactValidationError, path: Path) -> Phase1Error:
    return Phase1Error(f"Invalid artifact {path}: {exc}")


class ResearchService:
    def __init__(self, storage: ArtifactStorage | None = None) -> None:
        self.storage = storage or ArtifactStorage()

    def read(self, project: Path, root: Path = Path("workspaces/projects")) -> tuple[ResearchPackage, list[SourceReference]]:
        project_path = self.storage.project_path(project, root)
        package_data = self.storage.read_json(project_path, "research/research.json", root)
        source_data = self.storage.read_json(project_path, "research/sources.json", root)
        try:
            package = ResearchPackage.from_dict(package_data)
            raw_sources = source_data.get("sources")
            if not isinstance(raw_sources, list) or not all(isinstance(item, dict) for item in raw_sources):
                raise ArtifactValidationError("sources must be an array of objects")
            sources = [SourceReference.from_dict(item) for item in raw_sources]
        except ArtifactValidationError as exc:
            raise _model_error(exc, project_path / "research") from exc
        source_ids = {source.source_id for source in sources}
        if not set(package.source_ids).issubset(source_ids):
            raise Phase1Error("Research package references a source that is not present in sources.json")
        return package, sources

    def status(self, project: Path, root: Path = Path("workspaces/projects")) -> str:
        return self.read(project, root)[0].research_status

    def validate(self, project: Path, root: Path = Path("workspaces/projects")) -> None:
        self.read(project, root)


class ScriptService:
    def __init__(self, storage: ArtifactStorage | None = None) -> None:
        self.storage = storage or ArtifactStorage()

    @staticmethod
    def normalize_version(version: str) -> tuple[str, str]:
        if version == "approved":
            return "approved", "approved.json"
        match = VERSION_PATTERN.fullmatch(version)
        if not match:
            raise Phase1Error("Version must be a three-digit value such as 001 or draft-001")
        number = match.group(1)
        return number, f"draft-{number}.json"

    def create(self, project: Path, project_id: str, title: str, topic: str, narration_text: str,
               language: str = "en", audience: str = "general audience", tone: str = "clear",
               hook: str = "", research_references: list[str] | None = None,
               root: Path = Path("workspaces/projects")) -> ScriptVersion:
        project_path = self.storage.project_path(project, root)
        existing = self.list(project_path, root)
        next_number = max((int(item.version) for item in existing), default=0) + 1
        version = f"{next_number:03d}"
        script = ScriptVersion.new(project_id, version, title, topic, narration_text, language,
                                   audience, tone, hook, research_references)
        try:
            script_data = script.to_dict()
            self.storage.write_json_new(project_path, f"scripts/draft-{version}.json", script_data, root)
            self.storage.write_text_new(project_path, f"scripts/draft-{version}.md",
                                        self._markdown(script), root)
        except ArtifactValidationError as exc:
            raise Phase1Error(str(exc)) from exc
        return script

    def read(self, project: Path, version: str, root: Path = Path("workspaces/projects")) -> ScriptVersion:
        _, filename = self.normalize_version(version)
        project_path = self.storage.project_path(project, root)
        data = self.storage.read_json(project_path, f"scripts/{filename}", root)
        try:
            return ScriptVersion.from_dict(data)
        except ArtifactValidationError as exc:
            raise _model_error(exc, project_path / "scripts" / filename) from exc

    def list(self, project: Path, root: Path = Path("workspaces/projects")) -> list[ScriptVersion]:
        project_path = self.storage.project_path(project, root)
        scripts_dir = project_path / "scripts"
        versions: list[ScriptVersion] = []
        for path in sorted(scripts_dir.glob("draft-*.json")):
            try:
                versions.append(ScriptVersion.from_dict(json.loads(path.read_text(encoding="utf-8"))))
            except (json.JSONDecodeError, ArtifactValidationError) as exc:
                raise Phase1Error(f"Invalid script artifact {path}: {exc}") from exc
        return versions

    def validate(self, project: Path, version: str, root: Path = Path("workspaces/projects")) -> None:
        self.read(project, version, root)

    def estimate(self, project: Path, version: str, root: Path = Path("workspaces/projects")) -> dict:
        script = self.read(project, version, root)
        estimate = estimate_duration(script.narration_text, script.language)
        return estimate.to_dict()

    def approve(self, project: Path, version: str, root: Path = Path("workspaces/projects")) -> Path:
        script = self.read(project, version, root)
        if script.approval_status == "approved" or script.workflow_status == "approved":
            raise Phase1Error("Script is already approved")
        if script.workflow_status != "awaiting_approval":
            raise Phase1Error("Script must be in awaiting_approval status before approval")
        if script.fact_check_status != "fact_check_complete":
            raise Phase1Error("Script must have a completed fact-check before approval")
        report_path = self.storage.project_path(project, root) / "scripts" / f"fact-check-{script.version}.json"
        if not report_path.is_file():
            raise Phase1Error("Missing fact-check report for this script")
        try:
            report = FactCheckReport.from_dict(json.loads(report_path.read_text(encoding="utf-8")))
        except (json.JSONDecodeError, ArtifactValidationError) as exc:
            raise Phase1Error(f"Invalid fact-check report: {exc}") from exc
        if report.project_id != script.project_id or report.script_id != script.script_id or report.version != script.version:
            raise Phase1Error("Fact-check report does not match the script being approved")
        script_path = self.storage.project_path(project, root) / "scripts" / f"draft-{script.version}.json"
        actual_hash = hashlib.sha256(script_path.read_bytes()).hexdigest()
        if report.script_sha256.lower() != actual_hash:
            raise Phase1Error("Fact-check report does not match the current script content")
        blocking = {"unsupported", "contradicted"}
        if any(claim.status in blocking for claim in report.claims):
            raise Phase1Error("Unsupported or contradicted claims must be resolved before approval")
        approved = replace(script, workflow_status="approved", approval_status="approved")
        if (self.storage.project_path(project, root) / "scripts" / "approved.json").exists():
            raise Phase1Error("An approved script already exists; create a new revision instead")
        return self.storage.write_json_new(project, "scripts/approved.json", approved.to_dict(), root)

    @staticmethod
    def _markdown(script: ScriptVersion) -> str:
        return f"# {script.title}\n\n{script.narration_text}\n"


class FactCheckService:
    def __init__(self, storage: ArtifactStorage | None = None) -> None:
        self.storage = storage or ArtifactStorage()

    def read(self, project: Path, version: str, root: Path = Path("workspaces/projects")) -> FactCheckReport:
        number, _ = ScriptService.normalize_version(version)
        project_path = self.storage.project_path(project, root)
        filename = f"scripts/fact-check-{number}.json"
        data = self.storage.read_json(project_path, filename, root)
        try:
            report = FactCheckReport.from_dict(data)
        except ArtifactValidationError as exc:
            raise _model_error(exc, project_path / filename) from exc
        script_path = project_path / "scripts" / f"draft-{number}.json"
        if not script_path.is_file():
            raise Phase1Error(f"Script version for fact-check does not exist: {script_path}")
        try:
            script = ScriptVersion.from_dict(json.loads(script_path.read_text(encoding="utf-8")))
        except (json.JSONDecodeError, ArtifactValidationError) as exc:
            raise Phase1Error(f"Invalid script paired with fact-check: {exc}") from exc
        actual_hash = hashlib.sha256(script_path.read_bytes()).hexdigest()
        if report.project_id != script.project_id or report.script_id != script.script_id or report.version != script.version:
            raise Phase1Error("Fact-check report does not identify the matching script version")
        if report.script_sha256.lower() != actual_hash:
            raise Phase1Error("Fact-check report does not match the current script content")
        return report

    def status(self, project: Path, version: str, root: Path = Path("workspaces/projects")) -> str:
        return self.read(project, version, root).overall_status

    def validate(self, project: Path, version: str, root: Path = Path("workspaces/projects")) -> None:
        self.read(project, version, root)
