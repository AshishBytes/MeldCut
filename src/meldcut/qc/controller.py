"""Unified pre-publish quality controller with automatic Page Brain feedback."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from meldcut.brain.service import BrainService, DEFAULT_BRAIN_ROOT
from meldcut.channels.registry import load_channels
from meldcut.core.config import ConfigError
from meldcut.phase5a.executables import MediaToolchain
from meldcut.phase5a.inspection import inspect_video
from meldcut.projects.service import ProjectError


@dataclass(frozen=True)
class QCCheckInput:
    """Candidate content/render payload submitted to the pre-publish Quality Controller."""

    channel_id: str
    title: str
    score: float
    summary: str = ""
    media_path: str = ""
    source_urls: tuple[str, ...] = ()
    requires_fact_check: bool = False
    fact_check_verified: bool = False
    technical_valid: bool | None = None
    record_rejection_lesson: bool = True


@dataclass(frozen=True)
class QCCheckResult:
    """Outcome of the 3-gate Quality Controller evaluation."""

    channel_id: str
    passed: bool
    score: float
    min_score: float
    technical_ok: bool
    fact_check_ok: bool
    brain_ok: bool
    reasons: tuple[str, ...] = field(default_factory=tuple)

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["reasons"] = list(self.reasons)
        return payload


class QCController:
    """Single pre-publish gate checking technical profile, fact verification, and Brain rules."""

    def __init__(self, brain_root: Path = DEFAULT_BRAIN_ROOT) -> None:
        self.brain = BrainService(brain_root)

    def evaluate(self, item: QCCheckInput) -> QCCheckResult:
        """Evaluate a candidate against ControllerBrain, PageBrain, and channel UploadPolicy."""
        controller = self.brain.load_controller()
        page = self.brain.load_page(item.channel_id)

        min_score = controller.min_qc_score
        try:
            registry = load_channels()
            if item.channel_id in registry.channels:
                min_score = max(min_score, registry.channels[item.channel_id].upload_policy.min_score)
        except ConfigError:
            pass

        reasons: list[str] = []

        # 1. Technical check
        technical_ok = True
        if item.technical_valid is False:
            technical_ok = False
            reasons.append("Technical QA failed: invalid video/audio profile.")
        elif item.technical_valid is None and item.media_path:
            media = Path(item.media_path)
            if not media.is_file():
                technical_ok = False
                reasons.append(f"Technical QA failed: media file missing ({item.media_path}).")
            else:
                try:
                    info = inspect_video(media, MediaToolchain.discover())
                except ProjectError as exc:
                    technical_ok = False
                    reasons.append(f"Technical QA failed: {exc}")
                else:
                    if info.get("width") != 1080 or info.get("height") != 1920:
                        technical_ok = False
                        reasons.append(
                            f"Technical QA failed: expected 1080x1920, got {info.get('width')}x{info.get('height')}."
                        )

        # 2. Fact / claim verification check
        fact_check_ok = True
        if item.requires_fact_check and not (item.fact_check_verified or item.source_urls):
            fact_check_ok = False
            reasons.append("Claim verification failed: factual/news post requires verified sources.")

        # 3. Brain & view-potential check
        brain_ok = True
        if item.score < min_score:
            brain_ok = False
            reasons.append(f"Score {item.score:.1f} is below required minimum {min_score:.1f}.")

        haystack = f"{item.title} {item.summary}".lower()
        for avoid in page.avoid_rules:
            token = avoid.strip().lower()
            if token and len(token) >= 4 and token in haystack:
                brain_ok = False
                reasons.append(f"Violates Page Brain avoid rule: '{avoid}'.")

        passed = technical_ok and fact_check_ok and brain_ok
        if not passed and item.record_rejection_lesson and reasons:
            self.brain.add_page_lesson(
                page.channel_id,
                kind="qc_reject",
                summary=f"QC rejected '{item.title[:60]}': {reasons[0]}",
                source="qc",
            )

        return QCCheckResult(
            channel_id=page.channel_id,
            passed=passed,
            score=item.score,
            min_score=min_score,
            technical_ok=technical_ok,
            fact_check_ok=fact_check_ok,
            brain_ok=brain_ok,
            reasons=tuple(reasons),
        )
