from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any

from meldcut.core.config import get_env_with_legacy


def inspect_audio(path: Path) -> tuple[str, dict[str, Any], list[str]]:
    if not path.is_file():
        return "missing", {}, ["file does not exist"]
    size = path.stat().st_size
    if size == 0:
        return "invalid", {"file_size": 0}, ["file is zero bytes"]
    metadata: dict[str, Any] = {"file_size": size}
    configured = get_env_with_legacy("MELDCUT_FFPROBE", "AI_VIDEO_STUDIO_FFPROBE") or None
    executable = configured if configured else shutil.which("ffprobe")
    if executable is None:
        return "uninspectable", metadata, ["ffprobe is unavailable; audio metadata is unverified"]
    if configured and not Path(configured).is_file():
        return "uninspectable", metadata, [f"configured ffprobe does not exist: {configured}"]
    try:
        result = subprocess.run(
            [executable, "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(path)],
            capture_output=True, text=True, timeout=30, check=False,
        )
        payload = json.loads(result.stdout) if result.returncode == 0 else None
    except (OSError, subprocess.SubprocessError, json.JSONDecodeError):
        payload = None
    if not isinstance(payload, dict):
        return "invalid", metadata, ["ffprobe could not read the audio"]
    fmt = payload.get("format", {})
    streams = payload.get("streams", [])
    audio = next((item for item in streams if item.get("codec_type") == "audio"), None)
    if audio is None:
        return "invalid", metadata, ["no audio stream found"]
    metadata.update({
        "container": fmt.get("format_name"), "codec": audio.get("codec_name"),
        "duration_seconds": _number(fmt.get("duration")), "sample_rate_hz": _integer(audio.get("sample_rate")),
        "channels": audio.get("channels"), "bitrate": _integer(fmt.get("bit_rate")), "stream_metadata": streams,
    })
    if not isinstance(metadata["duration_seconds"], (int, float)) or metadata["duration_seconds"] <= 0:
        return "invalid", metadata, ["duration is not positive"]
    return "valid", metadata, []


def _number(value: Any) -> float | None:
    try:
        return float(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def _integer(value: Any) -> int | None:
    try:
        return int(value) if value is not None else None
    except (TypeError, ValueError):
        return None
