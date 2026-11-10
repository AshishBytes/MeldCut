import hashlib
import io
import json
import os
import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from ai_video_studio.phase1.models import ScriptVersion
from ai_video_studio.phase4.providers import ProviderResult, VoiceStudioProvider, split_narration
from ai_video_studio.phase4.service import AudioService
from ai_video_studio.budget.service import BudgetService
from ai_video_studio.projects.service import ProjectError, ProjectService


class FakeProbeResult:
    returncode = 0
    stdout = json.dumps({"format": {"format_name": "wav", "duration": "4.0", "bit_rate": "128000"}, "streams": [{"codec_type": "audio", "codec_name": "pcm_s16le", "sample_rate": "48000", "channels": 2}]})


class FakeAudioResponse(io.BytesIO):
    headers = {"Content-Type": "audio/wav"}


def _wav_bytes() -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as output:
        output.setnchannels(2)
        output.setsampwidth(2)
        output.setframerate(48000)
        output.writeframes(b"\0" * 4800 * 2 * 2)
    return buffer.getvalue()


def _wav_response() -> FakeAudioResponse:
    return FakeAudioResponse(_wav_bytes())


def _write_wav(path: Path) -> None:
    path.write_bytes(_wav_bytes())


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

    @patch("ai_video_studio.phase4.inspection.shutil.which", return_value=None)
    def test_missing_ffprobe_is_uninspectable_and_analysis_pending(self, _which):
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

    def test_voicestudio_provider_is_configured_for_local_api_by_default(self):
        with patch.dict(os.environ, {}, clear=True):
            result = VoiceStudioProvider().status()
        self.assertEqual(result.status, "configured")
        self.assertFalse(result.metadata["api_key_configured"])

    def test_narration_splitting_preserves_words_and_api_limit(self):
        source = " ".join(f"word{i}." for i in range(1300))
        chunks = split_narration(source)
        self.assertGreater(len(chunks), 1)
        self.assertTrue(all(len(chunk) <= 4096 for chunk in chunks))
        self.assertEqual(" ".join(chunks).split(), source.split())

    def test_remote_voicestudio_requires_https_and_api_key(self):
        with patch.dict(os.environ, {}, clear=True):
            provider = VoiceStudioProvider("http://voice.example/v1")
            with self.assertRaisesRegex(ProjectError, "HTTPS"):
                provider.test_connection()

    def test_provider_retries_transient_failure_and_sends_documented_request(self):
        import urllib.error

        output = Path(self.temp.name) / "speech.wav"
        successful = _wav_response()
        with patch("ai_video_studio.phase4.providers.urlopen", side_effect=[
            urllib.error.HTTPError("http://localhost", 503, "unavailable", {}, None), successful,
        ]) as request, patch("ai_video_studio.phase4.providers.time.sleep"):
            result = VoiceStudioProvider().synthesize("Hello there.", output, voice="narrator", speed=1.1, retries=1)
        self.assertEqual(result.status, "generated")
        self.assertEqual(result.metadata["retry_count"], 1)
        body = json.loads(request.call_args_list[0].args[0].data.decode("utf-8"))
        self.assertEqual(body["input"], "Hello there.")
        self.assertEqual(body["voice"], "narrator")
        self.assertEqual(body["response_format"], "wav")
        self.assertTrue(output.is_file())

    def test_provider_splits_long_script_and_combines_wav_chunks(self):
        output = Path(self.temp.name) / "long-speech.wav"
        text = "A complete narration sentence. " * 160
        with patch("ai_video_studio.phase4.providers.urlopen", side_effect=lambda *args, **kwargs: _wav_response()) as request:
            result = VoiceStudioProvider().synthesize(text, output)
        self.assertGreater(result.metadata["chunk_count"], 1)
        self.assertEqual(request.call_count, result.metadata["chunk_count"])
        for call in request.call_args_list:
            payload = json.loads(call.args[0].data.decode("utf-8"))
            self.assertLessEqual(len(payload["input"]), 4096)
        with wave.open(str(output), "rb") as audio:
            self.assertGreater(audio.getnframes(), 9600)

    @patch("ai_video_studio.phase4.inspection.shutil.which", return_value="ffprobe")
    @patch("ai_video_studio.phase4.inspection.subprocess.run", return_value=FakeProbeResult())
    @patch("ai_video_studio.assets.inspection.shutil.which", return_value="ffprobe")
    @patch("ai_video_studio.assets.inspection.subprocess.run", return_value=FakeProbeResult())
    @patch("ai_video_studio.phase4.providers.VoiceStudioProvider.synthesize")
    def test_generation_is_checksum_bound_and_skips_matching_valid_result(self, synthesize, _asset_run, _asset_which, _audio_run, _audio_which):
        def write_audio(_text, destination, **kwargs):
            _write_wav(destination)
            return ProviderResult("voicestudio_local_api", "generated", metadata={"chunk_count": 1})
        synthesize.side_effect = write_audio
        service = AudioService()
        first = service.generate_voicestudio(self.project, root=self.root)
        second = service.generate_voicestudio(self.project, root=self.root)
        self.assertEqual(first.audio_id, second.audio_id)
        approved_bytes = (self.project / "scripts" / "approved.json").read_bytes()
        self.assertEqual(first.script_sha256, hashlib.sha256(approved_bytes).hexdigest())
        self.assertEqual(synthesize.call_count, 1)
        forced = service.generate_voicestudio(self.project, root=self.root, force=True)
        self.assertNotEqual(first.audio_id, forced.audio_id)
        self.assertEqual(synthesize.call_count, 2)
        self.assertEqual(service.generation_status(self.project, self.root)["jobs"][-1]["status"], "complete")

    @patch("ai_video_studio.phase4.providers.VoiceStudioProvider.synthesize", side_effect=ProjectError("VoiceStudio speech request failed with HTTP 503"))
    def test_generation_failure_is_persisted_without_claiming_output(self, _synthesize):
        service = AudioService()
        with self.assertRaises(ProjectError):
            service.generate_voicestudio(self.project, root=self.root)
        jobs = service.generation_status(self.project, self.root)["jobs"]
        self.assertEqual(jobs[-1]["status"], "failed")
        self.assertIn("HTTP 503", jobs[-1]["error"])
        self.assertEqual(service.list(self.project, self.root), [])

    @patch("ai_video_studio.phase4.inspection.shutil.which", return_value=None)
    @patch("ai_video_studio.assets.inspection.shutil.which", return_value=None)
    @patch("ai_video_studio.phase4.providers.VoiceStudioProvider.synthesize")
    def test_uninspectable_generation_is_preserved_and_not_regenerated(self, synthesize, _asset_which, _audio_which):
        def write_audio(_text, destination, **kwargs):
            _write_wav(destination)
            return ProviderResult("voicestudio_local_api", "generated", metadata={"chunk_count": 1})
        synthesize.side_effect = write_audio
        service = AudioService()
        first = service.generate_voicestudio(self.project, root=self.root)
        second = service.generate_voicestudio(self.project, root=self.root)
        self.assertEqual(first.audio_id, second.audio_id)
        self.assertEqual(first.technical_metadata.inspection_status, "uninspectable")
        self.assertEqual(synthesize.call_count, 1)
        self.assertEqual(service.generation_status(self.project, self.root)["jobs"][-1]["status"], "needs_attention")

    def test_actual_audio_budget_requires_verified_timeline(self):
        with self.assertRaises(ProjectError):
            BudgetService().estimate(self.project, self.root, timing_basis="actual_audio")
