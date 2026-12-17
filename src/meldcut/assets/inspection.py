from __future__ import annotations
import json, mimetypes, shutil, subprocess
from pathlib import Path
from typing import Any

VIDEO_EXTENSIONS = {".mp4", ".mov", ".webm", ".mkv", ".m4v"}
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp"}
AUDIO_EXTENSIONS = {".wav", ".mp3", ".m4a", ".aac", ".flac", ".ogg"}

def sha256_file(path: Path) -> str:
    import hashlib
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""): digest.update(block)
    return digest.hexdigest()

def inspect_media(path: Path, expected_aspect: str = "9:16", ffprobe_path: str | None = None) -> tuple[str, dict[str, Any], list[str]]:
    if not path.is_file(): return "missing", {}, ["file does not exist"]
    if path.stat().st_size == 0: return "invalid", {"file_size": 0}, ["file is zero bytes"]
    metadata: dict[str, Any] = {"file_size": path.stat().st_size, "extension": path.suffix.lower(), "mime_type": mimetypes.guess_type(path.name)[0]}
    probe = ffprobe_path or shutil.which("ffprobe")
    if probe is None: return "uninspectable", metadata, ["ffprobe is unavailable; technical metadata is unverified"]
    try:
        result = subprocess.run([probe, "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(path)], capture_output=True, text=True, timeout=30, check=False)
        data = json.loads(result.stdout) if result.returncode == 0 else None
    except (OSError, subprocess.SubprocessError, json.JSONDecodeError): data = None
    if not isinstance(data, dict): return "invalid", metadata, ["ffprobe could not read the media"]
    streams = data.get("streams", [])
    fmt = data.get("format", {})
    metadata.update({"container": fmt.get("format_name"), "duration": _number(fmt.get("duration")), "bitrate": _number(fmt.get("bit_rate")), "streams": streams})
    video = next((s for s in streams if s.get("codec_type") == "video"), None)
    if path.suffix.lower() in VIDEO_EXTENSIONS:
        if not video: return "invalid", metadata, ["no video stream found"]
        metadata.update({"video_codec": video.get("codec_name"), "width": video.get("width"), "height": video.get("height"), "frame_rate": video.get("r_frame_rate"), "audio_present": any(s.get("codec_type") == "audio" for s in streams)})
        warnings: list[str] = []
        if not isinstance(metadata.get("duration"), (int, float)) or metadata["duration"] <= 0: return "invalid", metadata, ["duration is not positive"]
        if not isinstance(video.get("width"), int) or not isinstance(video.get("height"), int): return "invalid", metadata, ["video resolution is unreadable"]
        if video["width"] / video["height"] != 9 / 16: warnings.append(f"unexpected aspect ratio {video['width']}:{video['height']}")
        return ("valid_with_warnings" if warnings else "valid"), metadata, warnings
    return "valid", metadata, []

def _number(value: Any) -> float | int | None:
    try: return float(value) if value is not None else None
    except (TypeError, ValueError): return None
