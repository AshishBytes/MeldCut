from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from ai_video_studio.projects.service import ProjectService
from ai_video_studio.projects.status import ProjectStatusService


class ProjectStatusTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name) / "projects"
        self.project = ProjectService().initialize("science-example", self.root)

    def tearDown(self) -> None:
        self.temp.cleanup()

    def test_status_reports_next_action_and_persists_snapshot(self) -> None:
        result = ProjectStatusService().status(self.project, self.root)
        statuses = {stage["stage_id"]: stage["status"] for stage in result["stages"]}

        self.assertEqual(result["current_stage"], "narration")
        self.assertEqual(statuses["research"], "optional")
        self.assertEqual(statuses["narration"], "pending")
        self.assertEqual(statuses["voiceover"], "pending")
        saved = json.loads((self.project / "reports" / "workflow-state.json").read_text(encoding="utf-8"))
        self.assertEqual(saved["current_stage"], "narration")
        self.assertTrue(saved["snapshot_at"])

    def test_failed_latest_render_does_not_reuse_old_qa_pass(self) -> None:
        (self.project / "renders").mkdir(exist_ok=True)
        (self.project / "qa").mkdir(exist_ok=True)
        (self.project / "renders" / "render-current.json").write_text(json.dumps({
            "render_id": "current", "created_at": "2026-11-10T00:00:00+00:00",
            "status": "failed", "output_path": "outputs/missing.mp4", "error": "fixture failure",
        }), encoding="utf-8")
        (self.project / "qa" / "qa-old.json").write_text(json.dumps({
            "render_id": "previous", "created_at": "2026-11-09T00:00:00+00:00", "valid": True,
        }), encoding="utf-8")

        result = ProjectStatusService().status(self.project, self.root)
        stages = {stage["stage_id"]: stage for stage in result["stages"]}
        self.assertEqual(stages["render"]["status"], "needs_attention")
        self.assertEqual(stages["validation"]["status"], "pending")
        self.assertEqual(stages["validation"]["outputs"], [])


if __name__ == "__main__":
    unittest.main()
