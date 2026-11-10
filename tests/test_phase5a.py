import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from ai_video_studio.phase5a.executables import MediaToolchain
from ai_video_studio.phase5a.inspection import inspect_video
from ai_video_studio.phase5a.service import RenderService
from ai_video_studio.projects.service import ProjectError, ProjectService


class Phase5ATests(unittest.TestCase):
    def test_missing_toolchain_is_readable(self):
        with patch("ai_video_studio.phase5a.executables.shutil.which", return_value=None):
            with self.assertRaisesRegex(ProjectError, "ffmpeg executable was not found"):
                MediaToolchain.discover(Path("does-not-exist.json"))

    def test_invalid_explicit_tool_path_does_not_fall_back(self):
        with tempfile.TemporaryDirectory() as directory:
            config = Path(directory) / "tools.json"
            config.write_text(json.dumps({"ffmpeg_path": str(Path(directory) / "missing ffmpeg.exe"), "ffprobe_path": str(Path(directory) / "missing ffprobe.exe")}))
            with patch("ai_video_studio.phase5a.executables.shutil.which", return_value=None):
                with self.assertRaisesRegex(ProjectError, "Configured ffmpeg executable does not exist"):
                    MediaToolchain.discover(config)

    def test_path_executable_precedes_explicit_config_path(self):
        with tempfile.TemporaryDirectory() as directory:
            config = Path(directory) / "tools.json"
            config.write_text(json.dumps({"ffmpeg_path": "missing-ffmpeg", "ffprobe_path": "missing-ffprobe"}))
            path_ffmpeg = Path(directory) / "path-ffmpeg"
            path_ffprobe = Path(directory) / "path-ffprobe"
            with patch("ai_video_studio.phase5a.executables.shutil.which",
                       side_effect=lambda name: str(path_ffmpeg if name == "ffmpeg" else path_ffprobe)), \
                 patch.object(MediaToolchain, "_version", return_value="fixture"):
                tools = MediaToolchain.discover(config)
            self.assertEqual(tools.ffmpeg, path_ffmpeg.resolve())
            self.assertEqual(tools.ffprobe, path_ffprobe.resolve())

    def test_invalid_ffprobe_json_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            video = Path(directory) / "clip.mp4"; video.write_bytes(b"video")
            tools = object.__new__(MediaToolchain)
            object.__setattr__(tools, "ffprobe", video)
            with patch("ai_video_studio.phase5a.executables.MediaToolchain.run_ffprobe", return_value=type("Result", (), {"stdout": "not-json"})()):
                with self.assertRaisesRegex(ProjectError, "invalid JSON"):
                    inspect_video(video, tools)

    def test_phase5a_schema_is_present(self):
        schema = json.loads(Path("schemas/render-manifest.schema.json").read_text(encoding="utf-8"))
        self.assertTrue({"render_id", "scene_plan_sha256", "audio_sha256", "output_profile"}.issubset(schema["required"]))

    def test_frame_rate_validator_accepts_fractional_ffprobe_values(self):
        from ai_video_studio.phase5a.service import _fps_matches
        self.assertTrue(_fps_matches("24/1", 24))
        self.assertFalse(_fps_matches("25/1", 24))

    def test_render_preflight_rejects_a_missing_approved_clip(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "projects"
            project = ProjectService().initialize("render-demo", root)
            (project / "scenes" / "scene-plan-001.json").write_text("{}", encoding="utf-8")
            shot = SimpleNamespace(
                shot_id="shot-001", asset_source="flow_generated", order=1,
                estimated_start_time=0.0, estimated_end_time=4.0, estimated_duration=4.0,
            )
            plan = SimpleNamespace(project_id="project-id", version="001", shots=[shot],
                                   estimated_total_duration=4.0)
            service = RenderService()
            service.scenes.validate = lambda *_args: plan
            with self.assertRaisesRegex(ProjectError, "requires exactly one approved video asset"):
                service.timeline(project, root)

    def test_render_preflight_rejects_duplicate_approved_video_assets(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "projects"
            project = ProjectService().initialize("render-demo", root)
            manifest = json.loads((project / "project.json").read_text(encoding="utf-8"))
            (project / "scenes" / "scene-plan-001.json").write_text("{}", encoding="utf-8")
            service = RenderService()
            shot = SimpleNamespace(shot_id="shot-001", asset_source="flow_generated", order=1,
                                   estimated_start_time=0.0, estimated_end_time=4.0,
                                   estimated_duration=4.0)
            plan = SimpleNamespace(project_id=manifest["project_id"], version="001",
                                   shots=[shot], estimated_total_duration=4.0)
            asset_a = SimpleNamespace(shot_id="shot-001", asset_type="flow_video",
                                      asset_id="asset-a", relative_path="assets/a.mp4",
                                      sha256="a" * 64, review_status="unreviewed")
            asset_b = SimpleNamespace(shot_id="shot-001", asset_type="flow_video",
                                      asset_id="asset-b", relative_path="assets/b.mp4",
                                      sha256="b" * 64, review_status="unreviewed")
            asset_manifest = SimpleNamespace(
                assets=[asset_a, asset_b],
                events=[{"event": "reviewed", "asset_id": "asset-a", "review_status": "approved"},
                        {"event": "reviewed", "asset_id": "asset-b", "review_status": "approved"}],
            )
            service.scenes.validate = lambda *_args: plan
            service._resolve_audio = lambda *_args, **_kwargs: None
            service.assets.read_manifest = lambda *_args, **_kwargs: asset_manifest
            with self.assertRaisesRegex(ProjectError, "requires exactly one approved video asset"):
                service.timeline(project, root)

    def test_execute_records_failure_and_does_not_leave_a_false_output(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "projects"
            project = ProjectService().initialize("render-demo", root)
            manifest = json.loads((project / "project.json").read_text(encoding="utf-8"))
            service = RenderService()
            service.timeline = lambda *_args, **_kwargs: {
                "project_id": manifest["project_id"], "scene_plan_version": "001",
                "scene_plan_sha256": "a" * 64, "timing_basis": "estimated_script",
                "estimated_duration_seconds": 4.0, "actual_duration_seconds": None,
                "audio_id": None, "audio_sha256": None, "shots": [],
            }
            with self.assertRaisesRegex(ProjectError, "requires a verified narration audio artifact"):
                service.execute(project, root)

            records = list((project / "renders").glob("render-*.json"))
            self.assertEqual(len(records), 1)
            result = json.loads(records[0].read_text(encoding="utf-8"))
            self.assertEqual(result["status"], "failed")
            self.assertFalse((project / result["output_path"]).exists())

    def test_final_output_validation_requires_video_and_audio_profile(self):
        service = RenderService(tools=object())
        metadata = {
            "width": 1080, "height": 1920, "frame_rate": "24/1", "video_codec": "h264",
            "audio_stream_present": True, "audio_codec": "aac", "file_size": 1024,
        }
        with patch("ai_video_studio.phase5a.service.inspect_video", return_value=metadata):
            result = service.validate_output(Path("render.mp4"))
        self.assertTrue(result["valid"])

        metadata["audio_stream_present"] = False
        with patch("ai_video_studio.phase5a.service.inspect_video", return_value=metadata):
            result = service.validate_output(Path("render.mp4"))
        self.assertFalse(result["valid"])
        self.assertFalse(result["checks"]["audio_present"])
