"""Loudness normalization (-14 LUFS) using FFmpeg loudnorm."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from ai_video_studio.phase5a.executables import MediaToolchain
from ai_video_studio.projects.service import ProjectError

DEFAULT_TARGET_LUFS = -14.0
DEFAULT_TRUE_PEAK_DBTP = -1.5
DEFAULT_LRA = 11.0
VIDEO_EXTENSIONS = {".mp4", ".mov", ".mkv", ".webm", ".avi"}


@dataclass(frozen=True)
class LoudnessResult:
    """Result of normalizing an audio or video file."""

    source_path: Path
    output_path: Path
    target_lufs: float
    true_peak_dbtp: float
    lra: float
    preserved_video: bool


def normalize_loudness(
    source_path: Path,
    output_path: Path,
    *,
    target_lufs: float = DEFAULT_TARGET_LUFS,
    true_peak_dbtp: float = DEFAULT_TRUE_PEAK_DBTP,
    lra: float = DEFAULT_LRA,
    toolchain: MediaToolchain | None = None,
) -> LoudnessResult:
    """Normalize audio loudness to target LUFS (default -14 LUFS) via FFmpeg."""
    source = source_path.resolve()
    if not source.is_file():
        raise ProjectError(f"Source media file does not exist: {source}")
    if target_lufs > 0 or target_lufs < -70:
        raise ProjectError("target_lufs must be between -70 and 0 LUFS.")

    tools = toolchain or MediaToolchain.discover()
    output = output_path.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)

    is_video = source.suffix.lower() in VIDEO_EXTENSIONS
    loudnorm_filter = f"loudnorm=I={target_lufs}:TP={true_peak_dbtp}:LRA={lra}"

    args: list[str] = ["-y", "-i", str(source)]
    if is_video:
        args.extend(["-c:v", "copy", "-af", loudnorm_filter, "-c:a", "aac", "-b:a", "192k", str(output)])
    else:
        args.extend(["-af", loudnorm_filter, str(output)])

    tools.run_ffmpeg(args)
    if not output.is_file() or output.stat().st_size == 0:
        raise ProjectError(f"Loudness normalization produced an empty file: {output}")

    return LoudnessResult(
        source_path=source,
        output_path=output,
        target_lufs=target_lufs,
        true_peak_dbtp=true_peak_dbtp,
        lra=lra,
        preserved_video=is_video,
    )
