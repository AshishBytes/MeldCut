"""Clipper workspace service: persistent clip queue, ingest, review, and rendering."""

from __future__ import annotations

import json
import os
import random
import tempfile
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from ai_video_studio.channels.registry import load_channels
from ai_video_studio.clipper.ingest import ingest_vod_file, ingest_vod_url
from ai_video_studio.clipper.models import ClipRecord, ClipperStatus, WordTiming
from ai_video_studio.clipper.renderer import ClipRenderRequest, render_clip_ffmpeg
from ai_video_studio.projects.service import ProjectError

DEFAULT_CLIPPER_ROOT = Path("workspaces/clipper")
DEFAULT_CLIPPER_CONFIG = Path("config/clipper.json")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _atomic_write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    encoded = json.dumps(payload, indent=2) + "\n"
    fd, tmp_name = tempfile.mkstemp(prefix=".clip-", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(encoded)
        os.replace(tmp_name, path)
    except Exception:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise


class ClipperService:
    """Manages clips, looks, VOD/live ingest, and review state under workspaces/clipper."""

    def __init__(
        self,
        root: Path = DEFAULT_CLIPPER_ROOT,
        config_path: Path = DEFAULT_CLIPPER_CONFIG,
    ) -> None:
        self.root = root.resolve()
        self.raw_dir = self.root / "raw"
        self.clips_dir = self.root / "clips"
        self.config_path = config_path

    def load_config(self) -> dict[str, Any]:
        if not self.config_path.is_file():
            return {"looks": [{"look_id": "neon_hype", "text_color": "#FFFFFF", "highlight_color": "#FACC15"}]}
        return json.loads(self.config_path.read_text(encoding="utf-8"))

    def _clip_json_path(self, clip_id: str) -> Path:
        if not clip_id or "/" in clip_id or "\\" in clip_id or ".." in clip_id:
            raise ProjectError(f"Invalid clip_id: {clip_id}")
        return self.clips_dir / clip_id / "clip.json"

    def save_clip(self, record: ClipRecord) -> ClipRecord:
        record.updated_at = _now()
        if not record.created_at:
            record.created_at = record.updated_at
        _atomic_write_json(self._clip_json_path(record.clip_id), asdict(record))
        return record

    def get_clip(self, clip_id: str) -> ClipRecord:
        path = self._clip_json_path(clip_id)
        if not path.is_file():
            raise ProjectError(f"Clip '{clip_id}' does not exist.")
        data = json.loads(path.read_text(encoding="utf-8"))
        return ClipRecord(**data)

    def list_clips(self) -> list[ClipRecord]:
        if not self.clips_dir.is_dir():
            return []
        records: list[ClipRecord] = []
        for entry in sorted(self.clips_dir.iterdir(), reverse=True):
            meta = entry / "clip.json"
            if meta.is_file():
                records.append(ClipRecord(**json.loads(meta.read_text(encoding="utf-8"))))
        records.sort(key=lambda r: r.created_at, reverse=True)
        return records

    def create_clip_from_vod(
        self,
        *,
        channel_id: str,
        source: str,
        start_seconds: float = 0.0,
        end_seconds: float = 52.0,
        is_url: bool = False,
        title: str = "",
        score: float = 0.0,
    ) -> ClipRecord:
        """Ingest a VOD file or URL and create a ClipRecord ready for review/render."""
        load_channels().get(channel_id)  # Validate channel exists
        if is_url:
            raw_path = ingest_vod_url(source, self.raw_dir)
            source_kind = "vod_url"
        else:
            raw_path = ingest_vod_file(Path(source), self.raw_dir)
            source_kind = "vod_file"

        cfg = self.load_config()
        looks = cfg.get("looks") or [{"look_id": "neon_hype"}]
        chosen_look = random.choice(looks)["look_id"]
        clip_id = f"clip-{uuid4().hex[:10]}"
        record = ClipRecord(
            clip_id=clip_id,
            channel_id=channel_id,
            source_kind=source_kind,
            source_ref=source,
            raw_path=str(raw_path),
            look_id=chosen_look,
            trim_start_seconds=max(0.0, start_seconds),
            trim_end_seconds=max(start_seconds + 1.0, end_seconds),
            duration_seconds=round(max(1.0, end_seconds - start_seconds), 3),
            status="ready",
            triggers=[{"trigger_type": "manual", "moment_seconds": start_seconds, "detail": "VOD ingest"}],
            analysis={"title": title or f"Clip {clip_id}", "hashtags": [], "mood": "hype", "score": score}
            if title or score
            else None,
        )
        return self.save_clip(record)

    def update_review(
        self,
        clip_id: str,
        *,
        status: str | None = None,
        trim_start_seconds: float | None = None,
        trim_end_seconds: float | None = None,
        look_id: str | None = None,
        words: list[dict[str, Any]] | None = None,
    ) -> ClipRecord:
        record = self.get_clip(clip_id)
        if status is not None:
            if status not in {"ready", "approved", "rejected", "uploaded_private", "retry_wait"}:
                raise ProjectError(f"Unsupported clip status '{status}'.")
            record.status = status
        if trim_start_seconds is not None:
            record.trim_start_seconds = max(0.0, float(trim_start_seconds))
        if trim_end_seconds is not None:
            record.trim_end_seconds = max(record.trim_start_seconds + 0.5, float(trim_end_seconds))
        record.duration_seconds = round(max(0.5, record.trim_end_seconds - record.trim_start_seconds), 3)
        if look_id is not None:
            record.look_id = look_id
        if words is not None:
            record.words = words
        return self.save_clip(record)

    def render_clip(self, clip_id: str) -> ClipRecord:
        record = self.get_clip(clip_id)
        channel = load_channels().get(record.channel_id)
        cfg = self.load_config()
        looks = {item["look_id"]: item for item in cfg.get("looks", [])}
        look = looks.get(record.look_id, {"text_color": "#FFFFFF", "highlight_color": "#FACC15"})

        words = tuple(
            WordTiming(
                text=str(w["text"]),
                start_seconds=float(w["start_seconds"]),
                end_seconds=float(w["end_seconds"]),
                speaker=str(w.get("speaker", "me")),
            )
            for w in record.words
        )
        out_path = self.clips_dir / clip_id / f"{clip_id}-{record.look_id}.mp4"
        render_clip_ffmpeg(
            ClipRenderRequest(
                source_path=Path(record.raw_path),
                output_path=out_path,
                start_seconds=record.trim_start_seconds,
                end_seconds=record.trim_end_seconds,
                words=words,
                facecam=channel.facecam_crop,
                handle=channel.handle,
                text_color=str(look.get("text_color", "#FFFFFF")),
                highlight_color=str(look.get("highlight_color", "#FACC15")),
            )
        )
        record.rendered_path = str(out_path)
        return self.save_clip(record)

    def status(self) -> ClipperStatus:
        clips = self.list_clips()
        return ClipperStatus(
            obs_connected=False,
            replay_buffer_active=False,
            mic_connected=False,
            chat_connected=False,
            current_mic_db=-60.0,
            shout_threshold_db=-13.0,
            chat_msgs_per_10s=0,
            current_activity="Idle (ready for VOD/URL ingest or OBS connection)",
            total_clips=len(clips),
        )
