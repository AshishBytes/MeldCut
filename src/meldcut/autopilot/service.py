"""Persistent multi-channel autopilot pipeline, scheduler, and matrix."""

from __future__ import annotations

import json
import os
import tempfile
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from meldcut.channels.registry import DEFAULT_CHANNELS_CONFIG, load_channels
from meldcut.core.config import ConfigError
from meldcut.projects.service import ProjectError
from meldcut.publishing.service import DEFAULT_PUBLISH_ROOT, DistributionService
from meldcut.qc.controller import QCCheckInput, QCController

DEFAULT_AUTOPILOT_ROOT = Path("workspaces/autopilot")
VALID_STAGES = ("idea", "in_production", "qc_pending", "qc_rejected", "scheduled", "posted")


def _now_dt() -> datetime:
    return datetime.now(timezone.utc)


def _now() -> str:
    return _now_dt().isoformat()


def _today_utc() -> str:
    return _now_dt().strftime("%Y-%m-%d")


def _atomic_write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    encoded = json.dumps(payload, indent=2) + "\n"
    fd, tmp_name = tempfile.mkstemp(prefix=".auto-", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(encoded)
        os.replace(tmp_name, path)
    except Exception:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise


@dataclass
class AutopilotItem:
    """One content item progressing from idea through production, QC, schedule, and publish."""

    item_id: str
    channel_id: str
    title: str
    platform: str = "youtube_shorts"
    stage: str = "idea"
    idea_id: str = ""
    media_path: str = ""
    score: float = 0.0
    source_urls: list[str] = field(default_factory=list)
    qc_reasons: list[str] = field(default_factory=list)
    human_approved: bool = False
    scheduled_for: str = ""
    publish_job_id: str = ""
    posted_at: str = ""
    created_at: str = ""
    updated_at: str = ""


class AutopilotService:
    """Manages multi-page autopilot items, QC gating, spacing, daily caps, and matrix counts."""

    def __init__(
        self,
        root: Path = DEFAULT_AUTOPILOT_ROOT,
        *,
        brain_root: Path | None = None,
        publish_root: Path = DEFAULT_PUBLISH_ROOT,
        channels_config: Path = DEFAULT_CHANNELS_CONFIG,
    ) -> None:
        self.root = root.resolve()
        self.items_dir = self.root / "items"
        self.qc = QCController(brain_root=brain_root) if brain_root else QCController()
        self.distribution = DistributionService(publish_root)
        self.channels_config = channels_config

    def _item_path(self, item_id: str) -> Path:
        if not item_id or "/" in item_id or "\\" in item_id or ".." in item_id:
            raise ProjectError(f"Invalid autopilot item_id '{item_id}'.")
        return self.items_dir / f"{item_id}.json"

    def save_item(self, item: AutopilotItem) -> AutopilotItem:
        if item.stage not in VALID_STAGES:
            raise ProjectError(f"Invalid autopilot stage '{item.stage}'.")
        item.updated_at = _now()
        if not item.created_at:
            item.created_at = item.updated_at
        _atomic_write_json(self._item_path(item.item_id), asdict(item))
        return item

    def get_item(self, item_id: str) -> AutopilotItem:
        path = self._item_path(item_id)
        if not path.is_file():
            raise ProjectError(f"Autopilot item '{item_id}' does not exist.")
        return AutopilotItem(**json.loads(path.read_text(encoding="utf-8")))

    def list_items(self, channel_id: str = "") -> list[AutopilotItem]:
        if not self.items_dir.is_dir():
            return []
        items = [AutopilotItem(**json.loads(p.read_text(encoding="utf-8"))) for p in sorted(self.items_dir.glob("*.json"))]
        if channel_id:
            items = [i for i in items if i.channel_id == channel_id]
        return items

    def enqueue(
        self,
        *,
        channel_id: str,
        title: str,
        platform: str = "youtube_shorts",
        stage: str = "idea",
        idea_id: str = "",
        media_path: str = "",
        score: float = 0.0,
        source_urls: list[str] | None = None,
    ) -> AutopilotItem:
        if not title.strip():
            raise ProjectError("Autopilot item title cannot be empty.")
        item = AutopilotItem(
            item_id=f"ap-{uuid4().hex[:10]}",
            channel_id=channel_id.strip(),
            title=title.strip(),
            platform=platform,
            stage=stage,
            idea_id=idea_id,
            media_path=media_path,
            score=score,
            source_urls=list(source_urls or []),
        )
        return self.save_item(item)

    def run_qc_and_schedule(
        self,
        item_id: str,
        *,
        human_approved: bool = False,
        requires_fact_check: bool = False,
        fact_check_verified: bool = False,
        technical_valid: bool | None = None,
    ) -> AutopilotItem:
        """Run QC Controller; if passed and policy allows, schedule with spacing & daily-cap enforcement."""
        item = self.get_item(item_id)
        if human_approved:
            item.human_approved = True

        qc_result = self.qc.evaluate(
            QCCheckInput(
                channel_id=item.channel_id,
                title=item.title,
                score=item.score,
                media_path=item.media_path,
                source_urls=tuple(item.source_urls),
                requires_fact_check=requires_fact_check,
                fact_check_verified=fact_check_verified,
                technical_valid=technical_valid,
            )
        )
        if not qc_result.passed:
            item.stage = "qc_rejected"
            item.qc_reasons = list(qc_result.reasons)
            return self.save_item(item)

        item.qc_reasons = []
        policy_review_required = True
        max_daily = 70
        spacing_minutes = 120
        try:
            ch = load_channels(self.channels_config).get(item.channel_id)
            policy_review_required = ch.upload_policy.require_human_review or ch.upload_policy.autopilot_mode != "scheduled_autopilot"
            max_daily = ch.upload_policy.max_daily_uploads
            spacing_minutes = ch.upload_policy.min_spacing_minutes
        except ConfigError:
            pass

        if policy_review_required and not item.human_approved:
            item.stage = "qc_pending"
            return self.save_item(item)

        today = _today_utc()
        channel_items = self.list_items(item.channel_id)
        today_scheduled_or_posted = [
            i for i in channel_items if i.stage in {"scheduled", "posted"} and i.updated_at.startswith(today)
        ]
        if len(today_scheduled_or_posted) >= max_daily:
            raise ProjectError(f"Channel '{item.channel_id}' reached daily autopilot limit ({max_daily}).")

        next_slot = _now_dt()
        if spacing_minutes > 0:
            latest_dt: datetime | None = None
            for other in channel_items:
                if other.item_id == item.item_id:
                    continue
                ts = other.scheduled_for or other.posted_at
                if ts:
                    parsed = datetime.fromisoformat(ts)
                    if latest_dt is None or parsed > latest_dt:
                        latest_dt = parsed
            if latest_dt is not None and latest_dt + timedelta(minutes=spacing_minutes) > next_slot:
                next_slot = latest_dt + timedelta(minutes=spacing_minutes)

        item.stage = "scheduled"
        item.scheduled_for = next_slot.isoformat()
        return self.save_item(item)

    def tick(self, *, execute_publish: bool = False) -> list[AutopilotItem]:
        """Advance due scheduled items into DistributionService (and optionally execute upload)."""
        now = _now_dt()
        processed: list[AutopilotItem] = []
        for item in self.list_items():
            if item.stage != "scheduled" or not item.scheduled_for:
                continue
            if datetime.fromisoformat(item.scheduled_for) > now:
                continue
            job = self.distribution.queue_upload(
                channel_id=item.channel_id,
                platform=item.platform,
                media_path=Path(item.media_path or "missing.mp4"),
                title=item.title,
                score=item.score,
            )
            item.publish_job_id = job.job_id
            if execute_publish and job.status == "queued":
                executed = self.distribution.execute_job(job.job_id)
                if executed.status == "uploaded_private":
                    item.stage = "posted"
                    item.posted_at = _now()
            self.save_item(item)
            processed.append(item)
        return processed

    def matrix(self) -> dict[str, Any]:
        """Return per-channel and global stage counts across all configured channels."""
        today = _today_utc()
        items = self.list_items()
        per_channel: dict[str, dict[str, int]] = {}
        try:
            for ch in load_channels(self.channels_config).channels.values():
                per_channel[ch.channel_id] = {
                    "idea": 0,
                    "in_production": 0,
                    "qc_pending": 0,
                    "qc_rejected": 0,
                    "scheduled": 0,
                    "posted_today": 0,
                    "posted_total": 0,
                }
        except ConfigError:
            pass

        for item in items:
            bucket = per_channel.setdefault(
                item.channel_id,
                {
                    "idea": 0,
                    "in_production": 0,
                    "qc_pending": 0,
                    "qc_rejected": 0,
                    "scheduled": 0,
                    "posted_today": 0,
                    "posted_total": 0,
                },
            )
            if item.stage == "posted":
                bucket["posted_total"] += 1
                if item.posted_at.startswith(today):
                    bucket["posted_today"] += 1
            elif item.stage in bucket:
                bucket[item.stage] += 1

        totals = {
            k: sum(ch_counts[k] for ch_counts in per_channel.values())
            for k in ("idea", "in_production", "qc_pending", "qc_rejected", "scheduled", "posted_today", "posted_total")
        }
        return {"totals": totals, "channels": per_channel}
