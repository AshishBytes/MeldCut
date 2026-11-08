import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from ai_video_studio.phase5a.executables import MediaToolchain
from ai_video_studio.phase5a.inspection import inspect_video
from ai_video_studio.projects.service import ProjectError


class Phase5ATests(unittest.TestCase):
    def test_missing_toolchain_is_readable(self):
        with patch("ai_video_studio.phase5a.executables.shutil.which", return_value=None):
            with self.assertRaisesRegex(ProjectError, "ffmpeg executable was not found"):
                MediaToolchain.discover(Path("does-not-exist.json"))

    def test_invalid_explicit_tool_path_does_not_fall_back(self):
        with tempfile.TemporaryDirectory() as directory:
            config = Path(directory) / "tools.json"
            config.write_text(json.dumps({"ffmpeg_path": str(Path(directory) / "missing ffmpeg.exe"), "ffprobe_path": str(Path(directory) / "missing ffprobe.exe")}))
            with self.assertRaisesRegex(ProjectError, "Configured ffmpeg executable does not exist"):
                MediaToolchain.discover(config)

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
