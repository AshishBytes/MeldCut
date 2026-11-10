from __future__ import annotations

import unittest
from pathlib import Path

from ai_video_studio.phase5b.alignment import convert_mfa_textgrid, parse_textgrid, validate_alignment_input
from ai_video_studio.phase5b.mfa import MFAService
from ai_video_studio.projects.service import ProjectError


TEXTGRID = '''File type = "ooTextFile"
Object class = "TextGrid"

xmin = 0
xmax = 4
tiers? <exists>
size = 1
item []:
    item [1]:
        class = "IntervalTier"
        name = "words"
        xmin = 0
        xmax = 4
        intervals: size = 5
        intervals [1]:
            xmin = 0
            xmax = 0.5
            text = "pseudorange"
        intervals [2]:
            xmin = 0.6
            xmax = 1.2
            text = "three"
        intervals [3]:
            xmin = 1.2
            xmax = 1.8
            text = "dimensional"
        intervals [4]:
            xmin = 2
            xmax = 2.5
            text = "is"
        intervals [5]:
            xmin = 2.5
            xmax = 3
            text = "n't"
'''


class TestMFAConversion(unittest.TestCase):
    def test_preserves_hyphen_contraction_and_sentence_coverage(self) -> None:
        data = convert_mfa_textgrid(TEXTGRID, script_text="Pseudorange three-dimensional isn't.", audio_id="a", audio_sha256="a" * 64, script_version="002", script_sha256="b" * 64, audio_duration=4.0, provider_version="3.4.0")
        self.assertEqual([item["text"] for item in data["words"]], ["Pseudorange", "three-dimensional", "isn't"])
        self.assertEqual(data["words"][1]["start_seconds"], 0.6)
        self.assertEqual(data["words"][1]["end_seconds"], 1.8)
        self.assertEqual(data["words"][2]["end_seconds"], 3.0)
        validate_alignment_input(data, audio_duration=4.0, audio_id="a", audio_sha256="a" * 64, script_version="002", script_sha256="b" * 64, script_text="Pseudorange three-dimensional isn't.")

    def test_missing_and_additional_words_fail(self) -> None:
        with self.assertRaisesRegex(ProjectError, "missing or additional"):
            convert_mfa_textgrid(TEXTGRID.replace('text = "three"', 'text = "wrong"'), script_text="Pseudorange three-dimensional isn't.", audio_id="a", audio_sha256="a" * 64, script_version="002", script_sha256="b" * 64, audio_duration=4.0)
        with self.assertRaisesRegex(ProjectError, "Unexpected MFA word"):
            convert_mfa_textgrid(TEXTGRID.replace('intervals: size = 5', 'intervals: size = 6').replace('''        intervals [5]:
            xmin = 2.5
            xmax = 3
            text = "n't"''', '''        intervals [5]:
            xmin = 2.5
            xmax = 3
            text = "n't"
        intervals [6]:
            xmin = 3
            xmax = 3.5
            text = "extra"'''), script_text="Pseudorange three-dimensional isn't.", audio_id="a", audio_sha256="a" * 64, script_version="002", script_sha256="b" * 64, audio_duration=4.0)

    def test_invalid_overlap_and_range_are_rejected(self) -> None:
        with self.assertRaisesRegex(ProjectError, "out of audio range"):
            convert_mfa_textgrid(TEXTGRID.replace('xmax = 3\n            text = "n\'t"', 'xmax = 5\n            text = "n\'t"'), script_text="Pseudorange three-dimensional isn't.", audio_id="a", audio_sha256="a" * 64, script_version="002", script_sha256="b" * 64, audio_duration=4.0)
        data = convert_mfa_textgrid(TEXTGRID, script_text="Pseudorange three-dimensional isn't.", audio_id="a", audio_sha256="a" * 64, script_version="002", script_sha256="b" * 64, audio_duration=4.0)
        data["words"][1]["start_seconds"] = 0.4
        with self.assertRaisesRegex(ProjectError, "overlap"):
            validate_alignment_input(data, audio_duration=4.0, audio_id="a", audio_sha256="a" * 64, script_version="002", script_sha256="b" * 64, script_text="Pseudorange three-dimensional isn't.")

    def test_script_checksum_and_sentence_coverage_are_required(self) -> None:
        data = convert_mfa_textgrid(TEXTGRID, script_text="Pseudorange three-dimensional isn't.", audio_id="a", audio_sha256="a" * 64, script_version="002", script_sha256="b" * 64, audio_duration=4.0)
        with self.assertRaisesRegex(ProjectError, "different approved script"):
            validate_alignment_input(data, audio_duration=4.0, audio_id="a", audio_sha256="a" * 64, script_version="002", script_sha256="c" * 64, script_text="Pseudorange three-dimensional isn't.")
        data["sentences"][0]["word_ids"] = data["sentences"][0]["word_ids"][:-1]
        data["sentences"][0]["text"] = "Pseudorange three-dimensional"
        with self.assertRaisesRegex(ProjectError, "cover every aligned word"):
            validate_alignment_input(data, audio_duration=4.0, audio_id="a", audio_sha256="a" * 64, script_version="002", script_sha256="b" * 64, script_text="Pseudorange three-dimensional isn't.")

    def test_short_textgrid_and_unsupported_format(self) -> None:
        short = 'File type = "ooTextFile"\nObject class = "TextGrid"\n0\n1\n<exists>\n1\n"IntervalTier"\n"words"\n0\n1\n1\n0\n1\n"hello"\n'
        self.assertEqual(parse_textgrid(short)[0].text, "hello")
        with self.assertRaisesRegex(ProjectError, "Unsupported TextGrid"):
            parse_textgrid("not a TextGrid")

    def test_mfa_absent_is_reported_without_installation(self) -> None:
        service = MFAService()
        original = service.detect
        service.detect = lambda: type(original())(None, None, False, "MFA is unavailable")  # type: ignore[method-assign]
        self.assertFalse(service.detect().available)


if __name__ == "__main__":
    unittest.main()
