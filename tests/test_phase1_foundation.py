"""Tests for Phase 1 configurable AI providers, channel registry, loudness normalization, and doctor."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

from ai_video_studio.channels.registry import (
    ChannelProfile,
    ChannelRegistry,
    FacecamCrop,
    UploadPolicy,
    load_channels,
    save_channels,
)
from ai_video_studio.core.config import ConfigError
from ai_video_studio.core.doctor import DoctorCheck, format_doctor_report, run_doctor
from ai_video_studio.phase5a.loudness import normalize_loudness
from ai_video_studio.providers.config import load_ai_providers
from ai_video_studio.web.app import create_app


class ProviderAndChannelConfigTests(unittest.TestCase):
    def test_load_default_ai_providers_and_routing(self) -> None:
        registry = load_ai_providers(Path("config/ai-providers.json"))
        route = registry.route_for("understand_audio")
        self.assertEqual(route.provider, "gemini")
        self.assertTrue(registry.providers["gemini"].supports_audio_input)
        self.assertEqual(registry.retry_backoff_minutes, (3, 6, 12, 20, 30))

        # Disabled provider cannot be selected via override.
        with self.assertRaises(ConfigError):
            registry.route_for("understand_audio", override_provider="ollama")

        # Secret check reads env without exposing key material.
        self.assertFalse(registry.providers["gemini"].is_configured(env={}))
        self.assertTrue(registry.providers["gemini"].is_configured(env={"GEMINI_API_KEY": "test-secret"}))

    def test_channel_registry_roundtrip_and_validation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "channels.json"
            profile = ChannelProfile(
                channel_id="gaming_hindi",
                name="Gaming Hindi",
                handle="@gaminghindi",
                language="Hinglish",
                caption_language="Roman Hinglish",
                facecam_crop=FacecamCrop(x=10, y=20, width=320, height=240),
                target_platforms=("youtube_shorts", "instagram_reels", "x"),
                upload_policy=UploadPolicy(privacy="private", min_score=6.5, max_daily_uploads=50, bandwidth_cap_mbps=6.0),
            )
            save_channels(ChannelRegistry(schema_version=1, channels={"gaming_hindi": profile}), path)
            loaded = load_channels(path)
            self.assertEqual(loaded.get("gaming_hindi").handle, "@gaminghindi")
            self.assertEqual(loaded.get("gaming_hindi").target_platforms, ("youtube_shorts", "instagram_reels", "x"))

        with self.assertRaises(ConfigError):
            ChannelProfile(channel_id="Bad ID!", name="Bad", handle="@bad")
        with self.assertRaises(ConfigError):
            ChannelProfile(channel_id="ok_id", name="Bad", handle="@bad", target_platforms=("unknown_platform",))
        with self.assertRaises(ConfigError):
            UploadPolicy(privacy="public")


class LoudnessAndDoctorTests(unittest.TestCase):
    def test_normalize_loudness_builds_expected_ffmpeg_command(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "clip.mp4"
            dst = Path(tmp) / "out" / "clip-norm.mp4"
            src.write_bytes(b"fake-video")

            def fake_run_ffmpeg(args: list[str]) -> SimpleNamespace:
                dst.parent.mkdir(parents=True, exist_ok=True)
                dst.write_bytes(b"normalized-video")
                return SimpleNamespace(returncode=0, stdout="", stderr="")

            mock_tools = MagicMock()
            mock_tools.run_ffmpeg.side_effect = fake_run_ffmpeg

            result = normalize_loudness(src, dst, toolchain=mock_tools)
            self.assertTrue(result.preserved_video)
            self.assertEqual(result.target_lufs, -14.0)
            called_args = mock_tools.run_ffmpeg.call_args[0][0]
            self.assertIn("loudnorm=I=-14.0:TP=-1.5:LRA=11.0", called_args)
            self.assertIn("-c:v", called_args)
            self.assertIn("copy", called_args)

    def test_doctor_and_web_endpoints(self) -> None:
        with (
            patch("ai_video_studio.core.doctor._check_media_tools", return_value=DoctorCheck("ffmpeg", "ok", "ffmpeg mock")),
            patch("ai_video_studio.core.doctor._check_pycaps", return_value=DoctorCheck("pycaps", "ok", "pycaps mock")),
            patch("ai_video_studio.core.doctor._check_remotion", return_value=DoctorCheck("remotion", "ok", "remotion mock")),
            patch("ai_video_studio.core.doctor._check_gpu", return_value=DoctorCheck("gpu", "warn", "cpu mode")),
        ):
            report = run_doctor()
            self.assertEqual(report.overall, "warn")
            rendered = format_doctor_report(report)
            self.assertIn("Studio Doctor: WARN", rendered)
            self.assertIn("[OK]   ffmpeg: ffmpeg mock", rendered)

            with tempfile.TemporaryDirectory() as tmp:
                app = create_app(projects_root=Path(tmp) / "projects")
                client = TestClient(app)
                doc_resp = client.get("/api/doctor")
                self.assertEqual(doc_resp.status_code, 200)
                self.assertEqual(doc_resp.json()["overall"], "warn")

                prov_resp = client.get("/api/ai-providers")
                self.assertEqual(prov_resp.status_code, 200)
                self.assertIn("gemini", prov_resp.json()["providers"])

                chan_resp = client.get("/api/channels")
                self.assertEqual(chan_resp.status_code, 200)
                channels = chan_resp.json()["channels"]
                self.assertTrue(any(c["channel_id"] == "default" for c in channels))
                with patch.dict("os.environ", {"GEMINI_API_KEY": "super-secret-value"}):
                    prov_secret_resp = client.get("/api/ai-providers")
                    self.assertEqual(prov_secret_resp.status_code, 200)
                    self.assertTrue(prov_secret_resp.json()["providers"]["gemini"]["configured"])
                    self.assertNotIn("super-secret-value", prov_secret_resp.text)


if __name__ == "__main__":
    unittest.main()
