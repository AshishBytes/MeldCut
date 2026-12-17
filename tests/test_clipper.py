"""Tests for Phase 2 AI Clipper (triggers, pause-snap, analyzer, split-screen renderer, API)."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from ai_video_studio.channels.registry import FacecamCrop
from ai_video_studio.clipper.analyzer import analyze_clip, star_swear_words
from ai_video_studio.clipper.cutting import snap_to_pauses
from ai_video_studio.clipper.models import WordTiming
from ai_video_studio.clipper.renderer import build_render_filter, write_clip_ass
from ai_video_studio.clipper.service import ClipperService
from ai_video_studio.clipper.triggers import ChatSpikeDetector, MomentMerger, ShoutDetector
from ai_video_studio.web.app import create_app


class TriggerAndCuttingTests(unittest.TestCase):
    def test_shout_detector_adaptive_baseline_and_sustained_trigger(self) -> None:
        det = ShoutDetector(baseline_window_seconds=180, delta_db=13.0, floor_db=-13.0, min_sustained_seconds=1.0)
        for t in range(1, 10):
            self.assertIsNone(det.feed(float(t), -24.0))
        # Threshold is max(-24 + 13, -13) = -11.0 dB.
        self.assertAlmostEqual(det.current_threshold_db(), -11.0)
        # Single spike resets when next sample drops.
        self.assertIsNone(det.feed(10.0, -5.0))
        self.assertIsNone(det.feed(10.5, -24.0))
        # Sustained shout across >= 0.9s fires.
        self.assertIsNone(det.feed(11.0, -4.0))
        ev = det.feed(12.0, -3.0)
        self.assertIsNotNone(ev)
        assert ev is not None
        self.assertEqual(ev.trigger_type, "shout")

    def test_chat_spike_and_hype_words_with_warmup_and_delay(self) -> None:
        det = ChatSpikeDetector(warmup_seconds=300, delay_offset_seconds=12.0)
        # During warmup -> ignored.
        self.assertIsNone(det.evaluate_bucket(60.0, ["hi"] * 10, stream_elapsed_seconds=60.0))
        # Seed normal baseline (2 msgs/10s) after warmup.
        for t in (310.0, 320.0, 330.0):
            self.assertIsNone(det.evaluate_bucket(t, ["ok", "nice"], stream_elapsed_seconds=t))
        # Spike: 6 msgs >= 2.5 * 2 = 5.
        ev = det.evaluate_bucket(340.0, ["woah"] * 6, stream_elapsed_seconds=340.0)
        self.assertIsNotNone(ev)
        assert ev is not None
        self.assertEqual(ev.trigger_type, "chat_spike")
        self.assertEqual(ev.moment_seconds, 328.0)

        # Hype words: 4 out of 4 messages say clip/LOL.
        ev2 = det.evaluate_bucket(360.0, ["clip it!", "LOL", "OMG", "clip"], stream_elapsed_seconds=360.0)
        self.assertIsNotNone(ev2)
        assert ev2 is not None
        self.assertEqual(ev2.trigger_type, "chat_hype")

    def test_moment_merger_and_pause_snapping(self) -> None:
        merger = MomentMerger(pre_seconds=38.0, post_seconds=14.0, cooldown_seconds=40.0)
        e1 = ShoutDetector().feed(100.0, -5.0)
        m1 = merger.add_trigger(
            e1 or __import__("ai_video_studio.clipper.models", fromlist=["TriggerEvent"]).TriggerEvent("shout", 100.0, 100.0)
        )
        from ai_video_studio.clipper.models import TriggerEvent

        m2 = merger.add_trigger(TriggerEvent("chat_spike", 125.0, 125.0))
        self.assertEqual(m1.moment_id, m2.moment_id)
        self.assertEqual(m2.score_boost, 1.0)
        self.assertEqual(len(m2.triggers), 2)

        words = [
            WordTiming("Hello", 1.0, 1.4),
            WordTiming("world", 1.45, 1.9),
            # 0.6s pause here (1.9 -> 2.5)
            WordTiming("watch", 2.5, 2.9),
            WordTiming("this", 2.95, 3.3),
            # 0.5s pause here (3.3 -> 3.8)
            WordTiming("clip", 3.8, 4.2),
        ]
        s, e = snap_to_pauses(words, 2.4, 3.4, min_pause_seconds=0.25)
        self.assertEqual(s, 2.2)
        self.assertEqual(e, 3.55)


class AnalyzerRendererAndApiTests(unittest.TestCase):
    def test_swear_masking_and_analyzer_drops_game_lines(self) -> None:
        self.assertEqual(star_swear_words("What the fuck man"), "What the f*** man")
        fake_response = {
            "title": "GTA 6 Crazy Chase!",
            "hashtags": ["#gta6", "#shorts"],
            "mood": "hype",
            "score": 8.5,
            "captions": [
                {"text": "Stop the car!", "start_seconds": 0.1, "end_seconds": 0.8, "speaker": "game"},
                {"text": "Are bhai fuck!", "start_seconds": 1.0, "end_seconds": 1.9, "speaker": "me"},
            ],
        }
        with (
            patch.dict("os.environ", {"GEMINI_API_KEY": "fake-key"}),
            patch("ai_video_studio.clipper.analyzer._call_gemini_audio", return_value=fake_response),
        ):
            res = analyze_clip(
                audio_path=None,
                transcript_words=[WordTiming("Are", 1.0, 1.2)],
                caption_language="Roman Hinglish",
                channel_name="Venom Gaming",
                game_or_topic="GTA 6",
            )
            self.assertEqual(res.score, 8.5)
            self.assertEqual(len(res.captions), 1)
            self.assertEqual(res.captions[0].text, "Are bhai f***!")

    def test_split_screen_filter_and_ass_generation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ass_path = write_clip_ass(
                (WordTiming("Watch", 0.5, 0.9), WordTiming("this", 0.95, 1.3)),
                Path(tmp) / "clip.ass",
                handle="@venom",
                game_tag="GTA 6",
            )
            self.assertIn("Dialogue: 2,0:00:00.50,0:00:01.30,Caption", ass_path.read_text(encoding="utf-8"))
            v_filter, a_filter = build_render_filter(
                facecam=FacecamCrop(x=100, y=500, width=320, height=240),
                ass_path=ass_path,
            )
            self.assertIn("vstack=inputs=2", v_filter)
            self.assertIn("crop=320:240:100:500", v_filter)
            self.assertEqual(a_filter, "loudnorm=I=-14.0:TP=-1.5:LRA=11.0")

    def test_clipper_service_and_web_api_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            vod = tmp_path / "stream.mp4"
            vod.write_bytes(b"fake-mp4-bytes")

            app = create_app(projects_root=tmp_path / "projects")
            client = TestClient(app)

            with patch("ai_video_studio.web.app.ClipperService", return_value=ClipperService(root=tmp_path / "clipper")):
                # Note: clipper_service is instantiated inside create_app, so test directly against ClipperService too.
                pass

            svc = ClipperService(root=tmp_path / "clipper")
            rec = svc.create_clip_from_vod(channel_id="default", source=str(vod), start_seconds=5.0, end_seconds=25.0)
            self.assertEqual(rec.status, "ready")
            self.assertEqual(rec.duration_seconds, 20.0)
            updated = svc.update_review(rec.clip_id, status="approved", look_id="clean_bold")
            self.assertEqual(updated.status, "approved")
            self.assertEqual(updated.look_id, "clean_bold")

            # Verify live FastAPI endpoints respond cleanly.
            status_resp = client.get("/api/clipper/status")
            self.assertEqual(status_resp.status_code, 200)
            self.assertIn("looks", status_resp.json())


if __name__ == "__main__":
    unittest.main()
