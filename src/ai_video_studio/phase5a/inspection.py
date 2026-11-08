from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ai_video_studio.projects.service import ProjectError

from .executables import MediaToolchain


def inspect_video(path: Path, tools: MediaToolchain) -> dict[str, Any]:
    if not path.is_file():
        raise ProjectError(f"Video asset does not exist: {path}")
    if path.stat().st_size == 0:
        raise ProjectError(f"Video asset is zero bytes: {path}")
    result = tools.run_ffprobe(["-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(path)])
    try:
        payload = json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise ProjectError(f"FFprobe returned invalid JSON for {path}") from exc
    streams = payload.get("streams", [])
    video_streams = [item for item in streams if item.get("codec_type") == "video"]
    if not video_streams:
        raise ProjectError(f"No video stream found in {path}")
    video = video_streams[0]
    fmt = payload.get("format", {})
    duration = _number(fmt.get("duration"))
    if duration is None or duration <= 0:
        raise ProjectError(f"Video duration is unavailable or invalid: {path}")
    return {
        "file_size": path.stat().st_size,
        "container": fmt.get("format_name"),
        "duration_seconds": duration,
        "bitrate": _integer(fmt.get("bit_rate")),
        "video_stream_count": len(video_streams),
        "video_codec": video.get("codec_name"),
        "width": video.get("width"),
        "height": video.get("height"),
        "frame_rate": video.get("avg_frame_rate") or video.get("r_frame_rate"),
        "pixel_format": video.get("pix_fmt"),
        "audio_stream_present": any(item.get("codec_type") == "audio" for item in streams),
        "audio_codec": next((item.get("codec_name") for item in streams if item.get("codec_type") == "audio"), None),
        "audio_duration_seconds": _number(next((item.get("duration") for item in streams if item.get("codec_type") == "audio"), None)),
        "streams": streams,
    }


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
