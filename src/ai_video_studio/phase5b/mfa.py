from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from uuid import uuid4

from ai_video_studio.assets.inspection import sha256_file
from ai_video_studio.phase1.services import ScriptService
from ai_video_studio.phase1.storage import ArtifactStorage
from ai_video_studio.phase4.service import AudioService
from ai_video_studio.projects.service import ProjectError

from .alignment import convert_mfa_textgrid


@dataclass(frozen=True)
class MFAInstallation:
    executable: str | None
    version: str | None
    available: bool
    message: str
    help_text: str = ""


class MFAService:
    """Optional MFA boundary; no MFA package or model is imported by Studio."""

    def __init__(self, storage: ArtifactStorage | None = None) -> None:
        self.storage = storage or ArtifactStorage()
        self.audio = AudioService(self.storage)
        self.scripts = ScriptService(self.storage)

    def detect(self) -> MFAInstallation:
        executable = shutil.which("mfa") or shutil.which("mfa.exe")
        if not executable:
            return MFAInstallation(None, None, False, "MFA is unavailable: the mfa executable is not on PATH")
        try:
            version_run = subprocess.run([executable, "version"], capture_output=True, text=True, timeout=15)
            help_run = subprocess.run([executable, "--help"], capture_output=True, text=True, timeout=15)
        except (OSError, subprocess.SubprocessError) as exc:
            return MFAInstallation(executable, None, False, f"MFA could not be queried: {exc}")
        output = f"{version_run.stdout}\n{version_run.stderr}"
        match = re.search(r"\b(\d+\.\d+(?:\.\d+)?)\b", output)
        version = match.group(1) if match else None
        if version_run.returncode != 0:
            return MFAInstallation(executable, version, False, "MFA executable was found but `mfa version` failed", help_run.stdout + help_run.stderr)
        return MFAInstallation(executable, version, True, "MFA is available", help_run.stdout + help_run.stderr)

    def _context(self, project: Path, root: Path, audio_id: str, script_version: str) -> tuple[Path, Any, Any]:
        path = self.storage.project_path(project, root)
        audio = self.audio.show(project, audio_id, root)
        script = self.scripts.read(project, script_version, root)
        approved = self.scripts.read(project, "approved", root)
        if script.version != approved.version:
            raise ProjectError(f"MFA requires the current approved script; requested {script.version}, approved {approved.version}")
        script = approved
        if audio.technical_metadata.duration_seconds is None or audio.technical_metadata.inspection_status not in {"valid", "valid_with_warnings"}:
            raise ProjectError("MFA requires technically validated audio with a verified duration")
        if not audio.script_sha256 or audio.script_version != script.version:
            raise ProjectError("MFA audio is not bound to the requested approved script version")
        return path, audio, script

    def prepare(self, project: Path, audio_id: str, script_version: str, root: Path = Path("workspaces/projects")) -> dict[str, Any]:
        path, audio, script = self._context(project, root, audio_id, script_version)
        run_id = str(uuid4())
        work = path / "tmp" / "mfa" / run_id
        corpus = work / "corpus"
        corpus.mkdir(parents=True, exist_ok=False)
        audio_source = path / audio.relative_path
        if not audio_source.is_file() or sha256_file(audio_source) != audio.sha256:
            raise ProjectError("Audio checksum is stale or the source file is missing")
        target_audio = corpus / "narration.wav"
        shutil.copyfile(audio_source, target_audio)
        transcript = corpus / "narration.lab"
        transcript.write_text(script.narration_text + "\n", encoding="utf-8", newline="\n")
        manifest = {
            "run_id": run_id, "audio_id": audio.audio_id, "audio_sha256": audio.sha256,
            "script_version": script.version, "script_sha256": hashlib.sha256((path / "scripts" / "approved.json").read_bytes()).hexdigest(),
            "corpus_relative_path": str(corpus.relative_to(path)).replace("\\", "/"),
            "audio_relative_path": str(target_audio.relative_to(path)).replace("\\", "/"),
            "transcript_relative_path": str(transcript.relative_to(path)).replace("\\", "/"),
        }
        (work / "prepare.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        return manifest

    def run(self, project: Path, audio_id: str, script_version: str, *, dictionary: Path, acoustic_model: Path,
            workers: int | None = None, root: Path = Path("workspaces/projects")) -> dict[str, Any]:
        installation = self.detect()
        if not installation.available or not installation.executable:
            raise ProjectError(installation.message)
        if not dictionary.is_file() or not acoustic_model.is_file():
            raise ProjectError("MFA run requires existing local dictionary and acoustic-model files; models are never downloaded automatically")
        prepared = self.prepare(project, audio_id, script_version, root)
        path = self.storage.project_path(project, root)
        work = path / prepared["corpus_relative_path"].split("/corpus")[0]
        output = work / "aligned"
        output.mkdir(parents=True, exist_ok=False)
        command_name = "align_legacy" if "align_legacy" in installation.help_text else "align"
        command = [installation.executable, command_name, str(path / prepared["corpus_relative_path"]), str(dictionary), str(acoustic_model), str(output), "--output_format", "long_textgrid"]
        if "--no_use_mp" in installation.help_text:
            command.append("--no_use_mp")
        if workers is not None:
            if workers < 1:
                raise ProjectError("MFA workers must be at least 1")
            if "--num_jobs" not in installation.help_text:
                raise ProjectError("This MFA version does not advertise --num_jobs; omit --workers")
            command.extend(["--num_jobs", str(workers)])
        result = subprocess.run(command, capture_output=True, text=True)
        if result.returncode != 0:
            raise ProjectError(f"MFA alignment failed (exit {result.returncode}): {(result.stderr or result.stdout).strip()}")
        return {**prepared, "output_relative_path": str(output.relative_to(path)).replace("\\", "/"), "command": command[1:], "provider_version": installation.version}

    def convert(self, project: Path, audio_id: str, textgrid: Path, script_version: str,
                root: Path = Path("workspaces/projects")) -> dict[str, Any]:
        path, audio, script = self._context(project, root, audio_id, script_version)
        if textgrid.is_symlink() or not textgrid.is_file():
            raise ProjectError(f"TextGrid does not exist or is a symlink: {textgrid}")
        approved_hash = hashlib.sha256((path / "scripts" / "approved.json").read_bytes()).hexdigest()
        return convert_mfa_textgrid(textgrid, script_text=script.narration_text, audio_id=audio.audio_id,
                                    audio_sha256=audio.sha256, script_version=script.version,
                                    script_sha256=approved_hash, audio_duration=audio.technical_metadata.duration_seconds,
                                    provider_version=self.detect().version, source_filename=textgrid.name)

    def convert_to_file(self, project: Path, audio_id: str, textgrid: Path, script_version: str,
                        destination: Path | None = None, root: Path = Path("workspaces/projects")) -> dict[str, Any]:
        path = self.storage.project_path(project, root)
        data = self.convert(project, audio_id, textgrid, script_version, root)
        relative = destination or Path(f"tmp/mfa/conversion-{uuid4()}.json")
        if relative.is_absolute():
            try:
                relative = relative.resolve().relative_to(path.resolve())
            except ValueError as exc:
                raise ProjectError("MFA conversion destination must remain inside the project workspace") from exc
        target = self.storage.write_json_new(project, str(relative).replace("\\", "/"), data, root)
        return {"alignment_input_relative_path": str(target.relative_to(path)).replace("\\", "/"), **data}
