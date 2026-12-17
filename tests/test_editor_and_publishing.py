"""Tests for Phase 3 Reference-Driven AI Editor and Phase 4 Multi-Platform Distribution."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

from ai_video_studio.editor.service import EditorService, parse_reference_notes
from ai_video_studio.projects.service import ProjectError
from ai_video_studio.publishing.adapters import PublishResult, YouTubeShortsAdapter
from ai_video_studio.publishing.service import DistributionService
from ai_video_studio.web.app import create_app


class EditorTests(unittest.TestCase):
    def test_parse_reference_notes_and_critic_gate(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            notes_file = root / "NOTES.txt"
            notes_file.write_text("# header\nRef 2, 00:45-01:20: motion graphics\n", encoding="utf-8")
            parsed = parse_reference_notes(notes_file)
            self.assertEqual(len(parsed), 1)
            self.assertEqual(parsed[0].reference_name, "Ref 2")
            self.assertEqual(parsed[0].start_time, "00:45")
            self.assertEqual(parsed[0].instruction, "motion graphics")

            svc = EditorService(root=root / "editor")
            plan = svc.create_session(title="GTA 6 Ep 1", channel_id="default")
            self.assertEqual(plan.status, "draft_plan")
            self.assertTrue(Path(plan.style_rules_path).is_file())

            plan = svc.approve_plan(plan.session_id)
            self.assertEqual(plan.status, "plan_approved")

            # Below 9.7 cannot pass final approval.
            plan = svc.record_critic_review(plan.session_id, score=9.4, blockers=["face covered"])
            self.assertFalse(plan.critic["passed"])  # type: ignore[index]
            with self.assertRaises(ProjectError):
                svc.approve_final(plan.session_id)

            # >= 9.7 with 0 blockers passes.
            plan = svc.record_critic_review(plan.session_id, score=9.8, blockers=[], notes="Clean")
            self.assertTrue(plan.critic["passed"])  # type: ignore[index]
            plan = svc.approve_final(plan.session_id)
            self.assertEqual(plan.status, "human_approved")


class PublishingTests(unittest.TestCase):
    def test_syndicate_score_gate_and_mocked_execution(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            media = root / "clip.mp4"
            media.write_bytes(b"mp4-data")

            svc = DistributionService(root=root / "pub")
            # Low score is gated out.
            skipped = svc.syndicate(
                media_path=media,
                title="Low Clip",
                channel_ids=["default"],
                platforms=["youtube_shorts"],
                score=4.0,
            )
            self.assertEqual(skipped[0].status, "skipped_low_score")

            # High score queues across YT Shorts, IG Reels, X.
            jobs = svc.syndicate(
                media_path=media,
                title="Viral Clip",
                channel_ids=["default"],
                platforms=["youtube_shorts", "instagram_reels", "x"],
                score=8.5,
            )
            self.assertEqual(len(jobs), 3)
            self.assertTrue(all(j.status == "queued" and j.privacy == "private" for j in jobs))

            mock_adapter = MagicMock()
            mock_adapter.upload.return_value = PublishResult(
                platform="youtube_shorts",
                channel_id="default",
                remote_id="yt_123",
                remote_url="https://studio.youtube.com/video/yt_123/edit",
                privacy="private",
                status="uploaded_private",
            )
            with patch("ai_video_studio.publishing.service.get_adapter", return_value=mock_adapter):
                done = svc.execute_job(jobs[0].job_id)
                self.assertEqual(done.status, "uploaded_private")
                self.assertEqual(done.remote_id, "yt_123")

    def test_youtube_invalid_grant_detection_and_web_endpoints(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cred_root = Path(tmp) / "credentials"
            cred_dir = cred_root / "channel_a"
            cred_dir.mkdir(parents=True, exist_ok=True)
            (cred_dir / "youtube_client.json").write_text("{}", encoding="utf-8")
            (cred_dir / "youtube_token.json").write_text(json.dumps({"error": "invalid_grant"}), encoding="utf-8")
            ok, detail = YouTubeShortsAdapter(credentials_root=cred_root).check_credentials("channel_a")
            self.assertFalse(ok)
            self.assertIn("invalid_grant", detail)

            app = create_app(projects_root=Path(tmp) / "projects")
            client = TestClient(app)
            self.assertEqual(client.get("/api/editor/sessions").status_code, 200)
            self.assertEqual(client.get("/api/publish/readiness").status_code, 200)
            self.assertEqual(client.get("/api/publish/jobs").status_code, 200)


if __name__ == "__main__":
    unittest.main()
