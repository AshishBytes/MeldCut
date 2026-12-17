"""Multi-channel & multi-platform syndication queue with daily caps and safety gates."""

from __future__ import annotations

import json
import os
import tempfile
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from ai_video_studio.channels.registry import load_channels
from ai_video_studio.projects.service import ProjectError
from ai_video_studio.publishing.adapters import PublishPayload, get_adapter

DEFAULT_PUBLISH_ROOT = Path("workspaces/publishing")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _today_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def _atomic_write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    encoded = json.dumps(payload, indent=2) + "\n"
    fd, tmp_name = tempfile.mkstemp(prefix=".pub-", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(encoded)
        os.replace(tmp_name, path)
    except Exception:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise


@dataclass
class PublishJob:
    """One queued or completed platform distribution job."""

    job_id: str
    channel_id: str
    platform: str
    media_path: str
    title: str
    description: str = ""
    hashtags: list[str] = field(default_factory=list)
    score: float = 0.0
    privacy: str = "private"
    status: str = "queued"  # "queued" | "uploaded_private" | "failed" | "skipped_low_score"
    remote_id: str = ""
    remote_url: str = ""
    error: str = ""
    created_at: str = ""
    updated_at: str = ""


class DistributionService:
    """Manages cross-channel syndication, daily upload caps, and platform adapters."""

    def __init__(self, root: Path = DEFAULT_PUBLISH_ROOT) -> None:
        self.root = root.resolve()
        self.jobs_dir = self.root / "jobs"

    def _job_path(self, job_id: str) -> Path:
        if not job_id or "/" in job_id or "\\" in job_id or ".." in job_id:
            raise ProjectError(f"Invalid publish job_id: {job_id}")
        return self.jobs_dir / f"{job_id}.json"

    def save_job(self, job: PublishJob) -> PublishJob:
        job.updated_at = _now()
        if not job.created_at:
            job.created_at = job.updated_at
        _atomic_write_json(self._job_path(job.job_id), asdict(job))
        return job

    def get_job(self, job_id: str) -> PublishJob:
        path = self._job_path(job_id)
        if not path.is_file():
            raise ProjectError(f"Publish job '{job_id}' does not exist.")
        return PublishJob(**json.loads(path.read_text(encoding="utf-8")))

    def list_jobs(self) -> list[PublishJob]:
        if not self.jobs_dir.is_dir():
            return []
        jobs = [
            PublishJob(**json.loads(p.read_text(encoding="utf-8")))
            for p in sorted(self.jobs_dir.glob("*.json"), reverse=True)
        ]
        jobs.sort(key=lambda j: j.created_at, reverse=True)
        return jobs

    def daily_upload_count(self, channel_id: str, platform: str) -> int:
        today = _today_utc()
        return sum(
            1
            for job in self.list_jobs()
            if job.channel_id == channel_id
            and job.platform == platform
            and job.status in {"uploaded_private", "published"}
            and job.updated_at.startswith(today)
        )

    def syndicate(
        self,
        *,
        media_path: Path,
        title: str,
        channel_ids: list[str],
        platforms: list[str] | None = None,
        description: str = "",
        hashtags: list[str] | None = None,
        score: float = 10.0,
        enforce_score_gate: bool = True,
    ) -> list[PublishJob]:
        """Queue one approved media file across multiple channels and platforms."""
        src = media_path.resolve()
        if not src.is_file():
            raise ProjectError(f"Media file for publishing does not exist: {src}")
        registry = load_channels()
        created: list[PublishJob] = []

        for cid in channel_ids:
            channel = registry.get(cid)
            target_platforms = platforms or list(channel.target_platforms)
            for plat in target_platforms:
                if plat not in channel.target_platforms and platforms is None:
                    continue
                if enforce_score_gate and score < channel.upload_policy.min_score:
                    job = PublishJob(
                        job_id=f"pub-{uuid4().hex[:10]}",
                        channel_id=cid,
                        platform=plat,
                        media_path=str(src),
                        title=title,
                        description=description,
                        hashtags=hashtags or [],
                        score=score,
                        privacy=channel.upload_policy.privacy,
                        status="skipped_low_score",
                        error=f"Score {score} < channel min_score {channel.upload_policy.min_score}",
                    )
                    created.append(self.save_job(job))
                    continue

                if self.daily_upload_count(cid, plat) >= channel.upload_policy.max_daily_uploads:
                    raise ProjectError(
                        f"Daily upload cap ({channel.upload_policy.max_daily_uploads}) reached for {cid}/{plat}."
                    )

                job = PublishJob(
                    job_id=f"pub-{uuid4().hex[:10]}",
                    channel_id=cid,
                    platform=plat,
                    media_path=str(src),
                    title=title,
                    description=description,
                    hashtags=hashtags or [],
                    score=score,
                    privacy=channel.upload_policy.privacy,
                    status="queued",
                )
                created.append(self.save_job(job))
        return created

    def execute_job(self, job_id: str) -> PublishJob:
        """Execute one queued publish job via its platform adapter."""
        job = self.get_job(job_id)
        channel = load_channels().get(job.channel_id)
        adapter = get_adapter(job.platform)
        try:
            result = adapter.upload(
                PublishPayload(
                    channel_id=job.channel_id,
                    platform=job.platform,
                    media_path=Path(job.media_path),
                    title=job.title,
                    description=job.description,
                    hashtags=tuple(job.hashtags),
                    privacy=channel.upload_policy.privacy,
                    bandwidth_cap_mbps=channel.upload_policy.bandwidth_cap_mbps,
                )
            )
            job.status = result.status
            job.remote_id = result.remote_id
            job.remote_url = result.remote_url
            job.error = ""
        except ProjectError as exc:
            job.status = "failed"
            job.error = str(exc)
        return self.save_job(job)

    def platform_readiness(self) -> list[dict[str, Any]]:
        """Check credential readiness for every enabled channel and target platform."""
        registry = load_channels()
        rows: list[dict[str, Any]] = []
        for ch in registry.list_enabled():
            for plat in ch.target_platforms:
                ok, detail = get_adapter(plat).check_credentials(ch.channel_id)
                rows.append({
                    "channel_id": ch.channel_id,
                    "channel_name": ch.name,
                    "platform": plat,
                    "ready": ok,
                    "detail": detail,
                })
        return rows
