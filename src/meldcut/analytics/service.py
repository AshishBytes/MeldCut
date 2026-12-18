"""YouTube/platform performance sync and Page Brain feedback loop."""

from __future__ import annotations

import json
import os
import tempfile
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from meldcut.brain.service import BrainService, DEFAULT_BRAIN_ROOT
from meldcut.channels.registry import CHANNEL_ID_PATTERN
from meldcut.projects.service import ProjectError
from meldcut.publishing.service import DEFAULT_PUBLISH_ROOT, DistributionService

DEFAULT_ANALYTICS_ROOT = Path("workspaces/analytics")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _atomic_write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    encoded = json.dumps(payload, indent=2) + "\n"
    fd, tmp_name = tempfile.mkstemp(prefix=".ana-", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(encoded)
        os.replace(tmp_name, path)
    except Exception:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise


@dataclass(frozen=True)
class VideoMetricsSnapshot:
    """Point-in-time performance snapshot for one published video."""

    channel_id: str
    remote_id: str
    title: str
    window: str  # "2h" | "9h" | "24h" | "7d"
    views: int
    likes: int = 0
    comments: int = 0
    captured_at: str = ""


def fetch_youtube_video_stats(
    channel_id: str,
    video_ids: list[str],
    *,
    credentials_root: Path = Path("workspaces/credentials"),
) -> dict[str, dict[str, int]]:
    """Fetch view/like/comment counts for YouTube videos via YouTube Data API v3."""
    if not video_ids:
        return {}
    token_path = credentials_root / channel_id / "youtube_token.json"
    if not token_path.is_file():
        raise ProjectError(f"Missing YouTube token for '{channel_id}': {token_path}")
    from google.oauth2.credentials import Credentials  # type: ignore[import-not-found]
    from googleapiclient.discovery import build  # type: ignore[import-not-found]

    creds = Credentials.from_authorized_user_file(str(token_path))
    yt = build("youtube", "v3", credentials=creds)
    resp = yt.videos().list(part="statistics", id=",".join(video_ids[:50])).execute()
    stats: dict[str, dict[str, int]] = {}
    for item in resp.get("items", []):
        vid = str(item.get("id", ""))
        raw = item.get("statistics", {})
        if vid:
            stats[vid] = {
                "views": int(raw.get("viewCount", 0)),
                "likes": int(raw.get("likeCount", 0)),
                "comments": int(raw.get("commentCount", 0)),
            }
    return stats


class AnalyticsService:
    """Syncs video performance metrics and feeds winners/losers back into PageBrain."""

    def __init__(
        self,
        root: Path = DEFAULT_ANALYTICS_ROOT,
        *,
        brain_root: Path = DEFAULT_BRAIN_ROOT,
        publish_root: Path = DEFAULT_PUBLISH_ROOT,
        credentials_root: Path = Path("workspaces/credentials"),
    ) -> None:
        self.root = root.resolve()
        self.brain = BrainService(brain_root)
        self.distribution = DistributionService(publish_root)
        self.credentials_root = credentials_root

    def _channel_path(self, channel_id: str) -> Path:
        cid = channel_id.strip()
        if not CHANNEL_ID_PATTERN.match(cid):
            raise ProjectError(f"Invalid channel_id '{channel_id}'.")
        return self.root / f"{cid}.json"

    def list_snapshots(self, channel_id: str) -> list[VideoMetricsSnapshot]:
        path = self._channel_path(channel_id)
        if not path.is_file():
            return []
        raw = json.loads(path.read_text(encoding="utf-8"))
        return [VideoMetricsSnapshot(**item) for item in raw.get("snapshots", [])]

    def record_snapshot(self, snapshot: VideoMetricsSnapshot) -> VideoMetricsSnapshot:
        existing = self.list_snapshots(snapshot.channel_id)
        stamped = VideoMetricsSnapshot(
            channel_id=snapshot.channel_id,
            remote_id=snapshot.remote_id,
            title=snapshot.title,
            window=snapshot.window,
            views=int(snapshot.views),
            likes=int(snapshot.likes),
            comments=int(snapshot.comments),
            captured_at=snapshot.captured_at or _now(),
        )
        payload = {
            "channel_id": stamped.channel_id,
            "updated_at": _now(),
            "snapshots": [asdict(s) for s in [*existing, stamped]],
        }
        _atomic_write_json(self._channel_path(stamped.channel_id), payload)
        return stamped

    def sync_channel(
        self,
        channel_id: str,
        *,
        window: str = "24h",
        stats_override: dict[str, dict[str, int]] | None = None,
    ) -> list[VideoMetricsSnapshot]:
        """Pull stats for uploaded YouTube jobs of a channel and record snapshots."""
        jobs = [
            j
            for j in self.distribution.list_jobs()
            if j.channel_id == channel_id and j.remote_id and j.platform in {"youtube_shorts", "youtube_long"}
        ]
        if not jobs:
            return []
        video_ids = [j.remote_id for j in jobs]
        stats = (
            stats_override
            if stats_override is not None
            else fetch_youtube_video_stats(channel_id, video_ids, credentials_root=self.credentials_root)
        )
        recorded: list[VideoMetricsSnapshot] = []
        for job in jobs:
            if job.remote_id not in stats:
                continue
            metric = stats[job.remote_id]
            recorded.append(
                self.record_snapshot(
                    VideoMetricsSnapshot(
                        channel_id=channel_id,
                        remote_id=job.remote_id,
                        title=job.title,
                        window=window,
                        views=int(metric.get("views", 0)),
                        likes=int(metric.get("likes", 0)),
                        comments=int(metric.get("comments", 0)),
                    )
                )
            )
        return recorded

    def apply_learnings(
        self,
        channel_id: str,
        *,
        win_views_threshold: int = 1000,
        low_views_threshold: int = 100,
    ) -> dict[str, int]:
        """Feed high-performing and underperforming video outcomes back into PageBrain."""
        snapshots = self.list_snapshots(channel_id)
        page = self.brain.load_page(channel_id)
        existing_summaries = {l.summary for l in page.lessons}
        wins_added = 0
        avoids_added = 0
        for snap in snapshots:
            if snap.views >= win_views_threshold:
                summary = f"Winning video ({snap.views} views @ {snap.window}): {snap.title}"
                if summary not in existing_summaries:
                    self.brain.add_page_lesson(channel_id, kind="win", summary=summary, source="analytics")
                    existing_summaries.add(summary)
                    wins_added += 1
            elif snap.views <= low_views_threshold and snap.window in {"24h", "7d"}:
                summary = f"Low reach ({snap.views} views @ {snap.window}): {snap.title}"
                if summary not in existing_summaries:
                    self.brain.add_page_lesson(channel_id, kind="avoid", summary=summary, source="analytics")
                    existing_summaries.add(summary)
                    avoids_added += 1
        return {"wins_added": wins_added, "avoids_added": avoids_added}
