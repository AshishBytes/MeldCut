"""Unit tests for Phases 2-5: Trend Radar, QC Controller, Autopilot, and Analytics Loop."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from meldcut.analytics.service import AnalyticsService
from meldcut.autopilot.service import AutopilotService
from meldcut.brain.models import PageBrain
from meldcut.brain.service import BrainService
from meldcut.projects.service import ProjectError
from meldcut.publishing.service import DistributionService, PublishJob
from meldcut.qc.controller import QCCheckInput, QCController
from meldcut.research.radar import TrendRadarService


def _write_channels_config(path: Path, *, autopilot_mode: str = "review_gated", require_human_review: bool = True, max_daily: int = 2) -> Path:
    path.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "channels": [
                    {
                        "channel_id": "vixen",
                        "name": "Vixen Bulu",
                        "handle": "@vixenbulu",
                        "target_platforms": ["youtube_shorts"],
                        "upload_policy": {
                            "privacy": "private",
                            "min_score": 7.0,
                            "max_daily_uploads": max_daily,
                            "bandwidth_cap_mbps": 6.0,
                            "require_human_review": require_human_review,
                            "autopilot_mode": autopilot_mode,
                            "min_spacing_minutes": 60,
                        },
                        "enabled": True,
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    return path


class AutopilotPipelineTests(unittest.TestCase):
    def test_phase2_trend_radar_deduplicates_and_scores(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "brain"
            BrainService(root).save_page(
                PageBrain(
                    channel_id="vixen",
                    niche="AI video editing tools",
                    avoid_rules=("clickbait",),
                    covered_topics=("Old covered topic",),
                )
            )
            radar = TrendRadarService(root)
            added = radar.import_csv_or_links(
                "vixen",
                csv_text=(
                    "title,url,summary\n"
                    "Old covered topic,https://example.com/1,skip\n"
                    "AI video editing workflow,https://example.com/2,great tools\n"
                    "Clickbait drama,https://example.com/3,clickbait\n"
                ),
            )
            self.assertEqual(len(added), 2)
            ideas = radar.list_ideas("vixen")
            self.assertEqual(ideas[0].title, "AI video editing workflow")
            self.assertGreater(ideas[0].fit_score, ideas[1].fit_score)

    def test_phase3_qc_controller_gates_and_logs_rejection_to_brain(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "brain"
            BrainService(root).save_page(PageBrain(channel_id="vixen", avoid_rules=("spammy",)))
            qc = QCController(root)

            rejected = qc.evaluate(
                QCCheckInput(
                    channel_id="vixen",
                    title="Breaking unverified claim",
                    score=8.0,
                    requires_fact_check=True,
                    fact_check_verified=False,
                    technical_valid=True,
                )
            )
            self.assertFalse(rejected.passed)
            self.assertFalse(rejected.fact_check_ok)
            page = BrainService(root).load_page("vixen")
            self.assertTrue(any("QC rejected" in l.summary for l in page.lessons))

            passed = qc.evaluate(
                QCCheckInput(
                    channel_id="vixen",
                    title="Verified AI shortcut",
                    score=8.5,
                    source_urls=("https://example.com/source",),
                    requires_fact_check=True,
                    technical_valid=True,
                )
            )
            self.assertTrue(passed.passed)

    def test_phase4_autopilot_review_gate_and_daily_cap(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            cfg = _write_channels_config(tmp_path / "channels.json", autopilot_mode="review_gated", require_human_review=True, max_daily=1)
            ap = AutopilotService(
                tmp_path / "autopilot",
                brain_root=tmp_path / "brain",
                publish_root=tmp_path / "pub",
                channels_config=cfg,
            )
            item = ap.enqueue(channel_id="vixen", title="First AI Short", score=8.2)
            pending = ap.run_qc_and_schedule(item.item_id, technical_valid=True)
            self.assertEqual(pending.stage, "qc_pending")

            scheduled = ap.run_qc_and_schedule(item.item_id, human_approved=True, technical_valid=True)
            self.assertEqual(scheduled.stage, "scheduled")

            item2 = ap.enqueue(channel_id="vixen", title="Second AI Short", score=8.5)
            with self.assertRaises(ProjectError):
                ap.run_qc_and_schedule(item2.item_id, human_approved=True, technical_valid=True)

            matrix = ap.matrix()
            self.assertEqual(matrix["totals"]["scheduled"], 1)
            self.assertEqual(matrix["channels"]["vixen"]["idea"], 1)

    def test_phase5_analytics_sync_and_brain_learnings(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            dist = DistributionService(tmp_path / "pub")
            dist.save_job(
                PublishJob(
                    job_id="job-1",
                    channel_id="vixen",
                    platform="youtube_shorts",
                    media_path="out.mp4",
                    title="3 AI Tools That Save Hours",
                    remote_id="vid123",
                    status="uploaded_private",
                )
            )
            dist.save_job(
                PublishJob(
                    job_id="job-2",
                    channel_id="vixen",
                    platform="youtube_shorts",
                    media_path="out2.mp4",
                    title="Boring Slow Intro",
                    remote_id="vid456",
                    status="uploaded_private",
                )
            )

            ana = AnalyticsService(tmp_path / "analytics", brain_root=tmp_path / "brain", publish_root=tmp_path / "pub")
            snaps = ana.sync_channel(
                "vixen",
                window="24h",
                stats_override={
                    "vid123": {"views": 4000, "likes": 250, "comments": 18},
                    "vid456": {"views": 45, "likes": 2, "comments": 0},
                },
            )
            self.assertEqual(len(snaps), 2)
            learnings = ana.apply_learnings("vixen", win_views_threshold=1000, low_views_threshold=100)
            self.assertEqual(learnings, {"wins_added": 1, "avoids_added": 1})

            page = BrainService(tmp_path / "brain").load_page("vixen")
            self.assertTrue(any("3 AI Tools That Save Hours" in h for h in page.winning_hooks))
            self.assertTrue(any("Boring Slow Intro" in a for a in page.avoid_rules))


if __name__ == "__main__":
    unittest.main()
