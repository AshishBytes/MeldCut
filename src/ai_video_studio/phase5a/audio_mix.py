"""Validation for versioned, non-destructive music and sound-effect tracks."""

from __future__ import annotations

import hashlib
import math
from pathlib import Path
from typing import Any

from ai_video_studio.assets.service import AssetService
from ai_video_studio.projects.service import ProjectError


def resolve_audio_mix(
    project_path: Path,
    timeline: dict[str, Any],
    mix: dict[str, Any],
    *,
    root: Path,
    assets: AssetService | None = None,
) -> list[dict[str, Any]]:
    """Check track identity, review, checksums and ranges, then return Remotion props."""
    if mix.get("audio_id") != timeline.get("audio_id"):
        raise ProjectError("Audio mix version is bound to a different narration artifact")
    duration = timeline.get("actual_duration_seconds")
    if not isinstance(duration, (int, float)) or duration <= 0:
        raise ProjectError("The current narration timeline has no verified duration")
    raw_tracks = mix.get("tracks")
    if not isinstance(raw_tracks, list) or len(raw_tracks) > 30:
        raise ProjectError("Audio mix tracks must be an array of at most 30 tracks")
    asset_service = assets or AssetService()
    manifest = asset_service.read_manifest(project_path, root)
    by_id = {item.asset_id: item for item in manifest.assets}
    result: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for track in raw_tracks:
        if not isinstance(track, dict):
            raise ProjectError("Audio mix track must be an object")
        track_id, asset_id, asset_type = track.get("track_id"), track.get("asset_id"), track.get("asset_type")
        if not isinstance(track_id, str) or not track_id or track_id in seen_ids:
            raise ProjectError("Audio mix track IDs must be non-empty and unique")
        seen_ids.add(track_id)
        if asset_type not in {"music", "sound_effect"}:
            raise ProjectError("Audio mix only accepts registered music and sound-effect assets")
        asset = by_id.get(asset_id) if isinstance(asset_id, str) else None
        if asset is None or asset.asset_type != asset_type:
            raise ProjectError(f"Audio mix references an unknown {asset_type} asset")
        if asset_service.effective_review_status(manifest, asset) != "approved":
            raise ProjectError(f"Audio asset {asset.original_filename} must be reviewed and approved before use")
        if asset.validation_status not in {"valid", "valid_with_warnings"}:
            raise ProjectError(f"Audio asset {asset.original_filename} has not passed technical inspection")
        media = (project_path / asset.relative_path).resolve()
        try:
            media.relative_to(project_path.resolve())
        except ValueError as exc:
            raise ProjectError("Audio mix asset path escapes its project") from exc
        if not media.is_file() or _sha256(media) != asset.sha256:
            raise ProjectError(f"Audio asset {asset.original_filename} is missing or has a stale checksum")
        streams = asset.metadata.get("streams", [])
        if not isinstance(streams, list) or not any(isinstance(item, dict) and item.get("codec_type") == "audio" for item in streams):
            raise ProjectError(f"Audio asset {asset.original_filename} has no inspected audio stream")
        source_duration = asset.metadata.get("duration")
        if not isinstance(source_duration, (int, float)) or source_duration <= 0:
            raise ProjectError(f"Audio asset {asset.original_filename} has no verified duration")
        start = _number(track.get("start_seconds"), "start_seconds", minimum=0)
        source_start = _number(track.get("source_start_seconds"), "source_start_seconds", minimum=0)
        if start >= duration:
            raise ProjectError(f"Audio track {track_id} starts after the narration ends")
        if source_start >= source_duration:
            raise ProjectError(f"Audio track {track_id} starts after its source file ends")
        source_end_raw = track.get("source_end_seconds")
        source_end = _number(source_end_raw, "source_end_seconds", minimum=0) if source_end_raw is not None else source_duration
        if source_end <= source_start or source_end > source_duration + 0.001:
            raise ProjectError(f"Audio track {track_id} has an invalid source trim range")
        volume = _number(track.get("volume"), "volume", minimum=0)
        if volume > 2:
            raise ProjectError(f"Audio track {track_id} volume exceeds the supported 2.0 gain")
        fade_in = _number(track.get("fade_in_seconds", 0), "fade_in_seconds", minimum=0)
        fade_out = _number(track.get("fade_out_seconds", 0), "fade_out_seconds", minimum=0)
        if not isinstance(track.get("loop"), bool) or not isinstance(track.get("muted"), bool):
            raise ProjectError(f"Audio track {track_id} loop and muted settings must be booleans")
        project_frames_left = max(1, round((duration - start) * 24))
        source_frames = max(1, round((source_end - source_start) * 24))
        track_frames = project_frames_left if track["loop"] else min(project_frames_left, source_frames)
        if round(fade_in * 24) > track_frames or round(fade_out * 24) > track_frames:
            raise ProjectError(f"Audio track {track_id} fade cannot be longer than its rendered duration")
        result.append({
            "trackId": track_id,
            "assetId": asset.asset_id,
            "assetType": asset_type,
            "src": asset.relative_path.replace("\\", "/"),
            "startFrame": round(start * 24),
            "durationInFrames": track_frames,
            "sourceStartFrame": round(source_start * 24),
            "sourceDurationInFrames": source_frames,
            "volume": 0 if track["muted"] else volume,
            "fadeInFrames": round(fade_in * 24),
            "fadeOutFrames": round(fade_out * 24),
            "loop": track["loop"],
        })
    return result


def _number(value: Any, field: str, *, minimum: float) -> float:
    if not isinstance(value, (int, float)) or isinstance(value, bool) or not math.isfinite(value) or value < minimum:
        raise ProjectError(f"Audio mix {field} must be a number at least {minimum}")
    return float(value)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()
