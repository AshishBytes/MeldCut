import json
import tempfile
import unittest
import os
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from ai_video_studio.phase1.models import ScriptVersion
from ai_video_studio.phase4.providers import VoiceStudioProvider
from ai_video_studio.phase4.service import AudioService
from ai_video_studio.budget.service import BudgetService
from ai_video_studio.projects.service import ProjectError, ProjectService


class FakeProbeResult:
    returncode = 0
    stdout = json.dumps({"format": {"format_name": "wav", "duration": "4.0", "bit_rate": "128000"}, "streams": [{"codec_type": "audio", "codec_name": "pcm_s16le", "sample_rate": "48000", "channels": 2}]})


class Phase4Tests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name) / "projects"
        self.project = ProjectService().initialize("audio-demo", self.root)
        manifest = json.loads((self.project / "project.json").read_text())
        script = ScriptVersion.new(manifest["project_id"], "001", "Approved narration", "Audio topic", "One sentence.")
        script = ScriptVersion(**{**script.__dict__, "workflow_status": "approved", "approval_status": "approved"})
        (self.project / "scripts" / "approved.json").write_text(json.dumps(script.to_dict()))
        self.source = Path(self.temp.name) / "narration.wav"
        self.source.write_bytes(b"RIFF-test-audio")

    def tearDown(self):
        self.temp.cleanup()

    def test_manual_import_preserves_source_and_registers_duplicate(self):
        service = AudioService()
        first = service.import_manual(self.project, self.source, root=self.root)
        second = service.import_manual(self.project, self.source, root=self.root)
        self.assertNotEqual(first.audio_id, second.audio_id)
        self.assertTrue(self.source.exists())
        self.assertEqual(first.sha256, second.sha256)
        self.assertTrue(any("duplicate" in item for item in second.technical_metadata.warnings))
        assets = json.loads((self.project / "assets" / "manifest.json").read_text())
        self.assertEqual(assets["assets"][0]["asset_type"], "narration_audio")

    def test_missing_and_zero_byte_files_are_rejected(self):
        service = AudioService()
        with self.assertRaises(ProjectError): service.import_manual(self.project, Path("missing.wav"), root=self.root)
        empty = Path(self.temp.name) / "empty.wav"; empty.touch()
        with self.assertRaises(ProjectError): service.import_manual(self.project, empty, root=self.root)

    @patch("ai_video_studio.phase4.inspection.subprocess.run", return_value=FakeProbeResult())
    @patch("ai_video_studio.phase4.inspection.shutil.which", return_value="ffprobe")
    def test_ffprobe_metadata_and_actual_timeline(self, _which, _run):
        service = AudioService(); artifact = service.import_manual(self.project, self.source, root=self.root)
        self.assertEqual(artifact.technical_metadata.inspection_status, "valid")
        self.assertEqual(artifact.technical_metadata.duration_seconds, 4.0)
        self.assertEqual(artifact.technical_metadata.sample_rate_hz, 48000)
        scene = {"estimated_total_duration": 2, "shots": [{"shot_id": "shot-001", "estimated_start_time": 0, "estimated_end_time": 2, "estimated_duration": 2}]}
        (self.project / "scenes" / "scene-plan-001.json").write_text(json.dumps(scene))
        timeline = service.timeline(self.project, artifact.audio_id, self.root)
        self.assertEqual(timeline["timing_basis"], "actual_audio")
        self.assertEqual(timeline["shots"][0]["duration_seconds"], 4.0)

    def test_missing_ffprobe_is_uninspectable_and_analysis_pending(self):
        service = AudioService(); artifact = service.import_manual(self.project, self.source, root=self.root)
        self.assertEqual(artifact.technical_metadata.inspection_status, "uninspectable")
        self.assertEqual(service.analyze(self.project, artifact.audio_id, self.root).analysis.status, "pending")
        self.assertFalse(service.validate(self.project, self.root)["valid"])
        timeline = service.timeline(self.project, artifact.audio_id, self.root)
        self.assertEqual(timeline["status"], "pending")
        self.assertEqual(timeline["shots"], [])

    def test_explicit_ffprobe_environment_path_is_used(self):
        service = AudioService()
        with patch.dict(os.environ, {"AI_VIDEO_STUDIO_FFPROBE": str(self.source)}):
            with patch("ai_video_studio.phase4.inspection.subprocess.run", return_value=FakeProbeResult()), patch("ai_video_studio.phase4.inspection.shutil.which", return_value=None):
                artifact = service.import_manual(self.project, self.source, root=self.root)
        self.assertEqual(artifact.technical_metadata.inspection_status, "valid")

    def test_alignment_requires_matching_approved_script_and_remains_pending(self):
        service = AudioService(); artifact = service.import_manual(self.project, self.source, root=self.root)
        with self.assertRaises(ProjectError): service.align(self.project, artifact.audio_id, "002", self.root)
        aligned = service.align(self.project, artifact.audio_id, "001", self.root)
        self.assertEqual(aligned.analysis.status, "pending")

    @patch("ai_video_studio.phase4.inspection.shutil.which", return_value="ffprobe")
    @patch("ai_video_studio.phase4.inspection.subprocess.run", return_value=FakeProbeResult())
    def test_changed_audio_invalidates_timeline_and_alignment(self, _run, _which):
        service = AudioService(); artifact = service.import_manual(self.project, self.source, root=self.root)
        stored = self.project / artifact.relative_path; stored.write_bytes(b"changed-audio")
        timeline = service.timeline(self.project, artifact.audio_id, self.root)
        self.assertEqual(timeline["status"], "stale_audio")
        with self.assertRaises(ProjectError): service.align(self.project, artifact.audio_id, "001", self.root)

    def test_voicestudio_is_explicitly_unconfigured(self):
        result = VoiceStudioProvider().status()
        self.assertEqual(result.status, "unconfigured")
        self.assertIn("endpoint contract", result.error or "")

    def test_actual_audio_budget_requires_verified_timeline(self):
        with self.assertRaises(ProjectError):
            BudgetService().estimate(self.project, self.root, timing_basis="actual_audio")
