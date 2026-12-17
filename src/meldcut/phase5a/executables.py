from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

from meldcut.core.config import get_env_with_legacy
from meldcut.projects.service import ProjectError


@dataclass(frozen=True)
class MediaToolchain:
    ffmpeg: Path
    ffprobe: Path
    ffmpeg_version: str
    ffprobe_version: str

    @classmethod
    def discover(cls, config_path: Path = Path("config/media-tools.json")) -> "MediaToolchain":
        config: dict = {}
        if config_path.is_file():
            try:
                value = json.loads(config_path.read_text(encoding="utf-8"))
                config = value if isinstance(value, dict) else {}
            except json.JSONDecodeError as exc:
                raise ProjectError(f"Invalid media tools configuration: {config_path}") from exc
        ffmpeg_env = config.get("ffmpeg_env", "MELDCUT_FFMPEG")
        ffprobe_env = config.get("ffprobe_env", "MELDCUT_FFPROBE")
        ffmpeg_explicit = os.environ.get(ffmpeg_env) or get_env_with_legacy("MELDCUT_FFMPEG", "AI_VIDEO_STUDIO_FFMPEG") or config.get("ffmpeg_path")
        ffprobe_explicit = os.environ.get(ffprobe_env) or get_env_with_legacy("MELDCUT_FFPROBE", "AI_VIDEO_STUDIO_FFPROBE") or config.get("ffprobe_path")
        ffmpeg = cls._resolve(ffmpeg_explicit, "ffmpeg")
        ffprobe = cls._resolve(ffprobe_explicit, "ffprobe")
        return cls(ffmpeg, ffprobe, cls._version(ffmpeg), cls._version(ffprobe))

    @staticmethod
    def _resolve(explicit: str | None, name: str) -> Path:
        on_path = shutil.which(name)
        if on_path:
            return Path(on_path).resolve()
        if explicit:
            candidate = Path(explicit).expanduser()
            if not candidate.is_file():
                raise ProjectError(f"Configured {name} executable does not exist: {candidate}")
            return candidate.resolve()
        raise ProjectError(f"{name} executable was not found. Add it to PATH or configure its explicit path.")

    @staticmethod
    def _version(executable: Path) -> str:
        try:
            result = subprocess.run([str(executable), "-version"], capture_output=True, text=True, timeout=15, check=False)
        except (OSError, subprocess.SubprocessError) as exc:
            raise ProjectError(f"Could not execute {executable}: {exc}") from exc
        if result.returncode != 0:
            raise ProjectError(f"{executable} version check failed: {result.stderr.strip()}")
        first = (result.stdout or result.stderr).splitlines()[0] if (result.stdout or result.stderr) else ""
        match = re.search(r"version\s+([^\s]+)", first, re.IGNORECASE)
        return match.group(1) if match else first

    def run_ffmpeg(self, args: Sequence[str], timeout: int = 300) -> subprocess.CompletedProcess[str]:
        return self._run(self.ffmpeg, args, timeout)

    def run_ffprobe(self, args: Sequence[str], timeout: int = 60) -> subprocess.CompletedProcess[str]:
        return self._run(self.ffprobe, args, timeout)

    def start_ffmpeg(self, args: Sequence[str]) -> subprocess.Popen[str]:
        try:
            return subprocess.Popen([str(self.ffmpeg), *[str(item) for item in args]], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        except OSError as exc:
            raise ProjectError(f"Could not start {self.ffmpeg}: {exc}") from exc

    @staticmethod
    def _run(executable: Path, args: Sequence[str], timeout: int) -> subprocess.CompletedProcess[str]:
        try:
            result = subprocess.run([str(executable), *[str(item) for item in args]], capture_output=True, text=True, timeout=timeout, check=False)
        except subprocess.TimeoutExpired as exc:
            raise ProjectError(f"Media command timed out after {timeout}s: {executable.name}") from exc
        except OSError as exc:
            raise ProjectError(f"Could not execute {executable}: {exc}") from exc
        if result.returncode != 0:
            detail = (result.stderr or result.stdout).strip()[-2000:]
            raise ProjectError(f"{executable.name} failed with exit code {result.returncode}: {detail}")
        return result
