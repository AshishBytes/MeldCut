from __future__ import annotations

import unittest

from ai_video_studio.phase5b.alignment import validate_alignment_input
from ai_video_studio.phase5b.ass import ass_time, escape_ass, generate_ass, validate_ass
from ai_video_studio.phase5b.models import AlignedSentence, AlignedWord, SubtitleConfig
from ai_video_studio.phase5a.models import RenderManifest
from ai_video_studio.projects.service import ProjectError


class TestPhase5BManualAlignment(unittest.TestCase):
    def setUp(self) -> None:
        self.words = [
            {"word_id": "w1", "text": "Hello", "start_seconds": 0.0, "end_seconds": 0.5, "timestamp_provenance": "manual_verified"},
            {"word_id": "w2", "text": "world", "start_seconds": 0.6, "end_seconds": 1.2, "timestamp_provenance": "manual_verified"},
        ]
        self.base = {"audio_id": "audio", "audio_sha256": "a" * 64, "script_version": "001", "script_sha256": "b" * 64, "status": "manually_aligned", "words": self.words, "sentences": [{"sentence_id": "s1", "text": "Hello world.", "start_seconds": 0.0, "end_seconds": 1.2, "word_ids": ["w1", "w2"], "timestamp_provenance": "manual_verified"}]}

    def test_valid_alignment_and_intentional_pause(self) -> None:
        words, sentences = validate_alignment_input(self.base, audio_duration=2.0, audio_id="audio", audio_sha256="a" * 64, script_version="001", script_sha256="b" * 64, script_text="Hello world.")
        self.assertEqual([item.word_id for item in words], ["w1", "w2"])
        self.assertEqual(sentences[0].word_ids, ["w1", "w2"])

    def test_overlap_rejected(self) -> None:
        self.base["words"][1]["start_seconds"] = 0.4
        with self.assertRaises(ProjectError):
            validate_alignment_input(self.base, audio_duration=2.0, audio_id="audio", audio_sha256="a" * 64, script_version="001", script_sha256="b" * 64, script_text="Hello world.")

    def test_stale_checksum_rejected(self) -> None:
        with self.assertRaises(ProjectError):
            validate_alignment_input(self.base, audio_duration=2.0, audio_id="audio", audio_sha256="c" * 64, script_version="001", script_sha256="b" * 64, script_text="Hello world.")


class TestPhase5BAss(unittest.TestCase):
    def test_unicode_escaping_and_time(self) -> None:
        self.assertEqual(ass_time(1.235), "0:00:01.24")
        self.assertIn("\\{", escape_ass("हैलो {world}"))

    def test_ass_has_vertical_profile_and_highlight_events(self) -> None:
        words = [AlignedWord("w1", "Hello", 0, 0.5, "manual_verified"), AlignedWord("w2", "world", 0.6, 1.2, "manual_verified")]
        sentences = [AlignedSentence("s1", "Hello world.", 0, 1.2, ["w1", "w2"])]
        ass = generate_ass(sentences, words, SubtitleConfig())
        validate_ass(ass)
        self.assertIn("PlayResX: 1080", ass)
        self.assertIn("PlayResY: 1920", ass)
        self.assertIn("\\c&H0000D7FF}", ass)

    def test_render_manifest_can_record_subtitle_provenance(self) -> None:
        manifest = RenderManifest("r", "p", "001", "a" * 64, "audio", "b" * 64, "actual_audio", {}, {}, [], "outputs/x.mp4", "running", "now", subtitle_provenance={"subtitle_id": "sub"})
        self.assertEqual(manifest.to_dict()["subtitle_provenance"]["subtitle_id"], "sub")


if __name__ == "__main__":
    unittest.main()
