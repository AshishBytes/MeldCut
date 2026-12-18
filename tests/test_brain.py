"""Tests for Phase 1 hierarchical memory (ControllerBrain + PageBrain)."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from meldcut.brain.models import PageBrain
from meldcut.brain.service import BrainService
from meldcut.clipper.analyzer import build_clip_prompt
from meldcut.clipper.models import WordTiming
from meldcut.projects.service import ProjectError
from meldcut.web.app import create_app


class BrainServiceTests(unittest.TestCase):
    def test_controller_and_page_brain_persist_json_and_markdown(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            svc = BrainService(Path(tmp) / "brain")
            ctrl = svc.add_controller_lesson(kind="rule", summary="Always hook in the first 1.5 seconds.")
            self.assertEqual(len(ctrl.lessons), 1)
            self.assertTrue(svc.controller_json_path.is_file())
            self.assertTrue(svc.controller_md_path.is_file())

            page = svc.save_page(
                PageBrain(
                    channel_id="vixen",
                    niche="AI & tech tools",
                    target_audience="Creators",
                    tone="Fast, punchy",
                    do_rules=("Show results first",),
                    competitors=("@rival",),
                )
            )
            self.assertEqual(page.niche, "AI & tech tools")
            page = svc.add_page_lesson("vixen", kind="qc_reject", summary="Weak opening frame", source="qc")
            self.assertIn("Weak opening frame", page.avoid_rules)
            page = svc.add_page_lesson("vixen", kind="win", summary="Numbered hook +180% views", source="analytics")
            self.assertIn("Numbered hook +180% views", page.winning_hooks)

            ctx = svc.compose_prompt_context("vixen", task="clipper")
            self.assertIn("CONTROLLER BRAIN", ctx)
            self.assertIn("Always hook in the first 1.5 seconds.", ctx)
            self.assertIn("PAGE BRAIN (vixen)", ctx)
            self.assertIn("Weak opening frame", ctx)
            self.assertIn("Numbered hook +180% views", ctx)

    def test_invalid_channel_id_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            svc = BrainService(Path(tmp) / "brain")
            with self.assertRaises(ProjectError):
                svc.load_page("../escape")

    def test_build_clip_prompt_includes_brain_context(self) -> None:
        prompt = build_clip_prompt(
            caption_language="English",
            channel_name="Vixen Bulu",
            game_or_topic="AI",
            transcript_words=[WordTiming(text="Watch", start_seconds=0.0, end_seconds=0.4)],
            brain_context="=== PAGE BRAIN (default) ===\nAvoid: Clickbait",
        )
        self.assertIn("PAGE BRAIN (default)", prompt)
        self.assertIn("Avoid: Clickbait", prompt)

    def test_web_api_brain_endpoints(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            app = create_app(projects_root=Path(tmp) / "projects")
            client = TestClient(app)

            ctrl_resp = client.get("/api/brain/controller")
            self.assertEqual(ctrl_resp.status_code, 200)
            self.assertIn("global_guidelines", ctrl_resp.json())

            bad_resp = client.get("/api/brain/pages/INVALID!")
            self.assertEqual(bad_resp.status_code, 422)


if __name__ == "__main__":
    unittest.main()
