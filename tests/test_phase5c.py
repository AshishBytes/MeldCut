from __future__ import annotations

import unittest

from ai_video_studio.phase5b.fonts import resolve_font
from ai_video_studio.projects.service import ProjectError


class Phase5CTests(unittest.TestCase):
    def test_windows_font_resolution_records_selected_font(self):
        result = resolve_font("Arial", ["Segoe UI"])
        self.assertEqual(result["requested"], "Arial")
        self.assertTrue(result["path"])
        self.assertIn("fallback_used", result)

    def test_missing_font_and_fallback_fails_clearly(self):
        with self.assertRaises(ProjectError):
            resolve_font("DefinitelyNotARealFont", ["AlsoNotARealFont"])


if __name__ == "__main__":
    unittest.main()
