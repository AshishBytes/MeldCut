"""VOD file/URL ingest and 7-day raw footage retention cleanup."""

from __future__ import annotations

import shutil
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

from ai_video_studio.projects.service import ProjectError


def ingest_vod_file(source_path: Path, raw_dir: Path) -> Path:
    """Copy a local VOD or stream recording into the clipper raw directory."""
    src = source_path.resolve()
    if not src.is_file():
        raise ProjectError(f"VOD file does not exist: {src}")
    raw_dir.mkdir(parents=True, exist_ok=True)
    target = raw_dir / f"vod-{uuid4().hex[:8]}{src.suffix.lower()}"
    shutil.copy2(src, target)
    return target


def ingest_vod_url(url: str, raw_dir: Path, *, timeout: int = 900) -> Path:
    """Download a VOD/stream URL via yt-dlp into raw_dir."""
    yt_dlp = shutil.which("yt-dlp")
    if not yt_dlp:
        raise ProjectError("yt-dlp is not installed on PATH. Install it to ingest stream/VOD URLs.")
    raw_dir.mkdir(parents=True, exist_ok=True)
    stem = f"url-{uuid4().hex[:8]}"
    output_template = str(raw_dir / f"{stem}.%(ext)s")
    proc = subprocess.run(
        [yt_dlp, "-f", "bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best", "-o", output_template, url],
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )
    if proc.returncode != 0:
        raise ProjectError(f"yt-dlp failed: {(proc.stderr or proc.stdout).strip()[-500:]}")
    matches = sorted(raw_dir.glob(f"{stem}.*"))
    if not matches:
        raise ProjectError("yt-dlp completed but no output file was found.")
    return matches[0]


def purge_expired_raw(raw_dir: Path, *, retention_days: int = 7) -> list[Path]:
    """Delete raw clip files older than retention_days to prevent disk exhaustion."""
    if not raw_dir.is_dir():
        return []
    cutoff = datetime.now(timezone.utc) - timedelta(days=retention_days)
    removed: list[Path] = []
    for item in raw_dir.iterdir():
        if not item.is_file():
            continue
        mtime = datetime.fromtimestamp(item.stat().st_mtime, tz=timezone.utc)
        if mtime < cutoff:
            item.unlink()
            removed.append(item)
    return removed
