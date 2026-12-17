"""Focused regression tests for the MeldCut rebranding and legacy compatibility."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from meldcut.core.config import get_env_with_legacy
from meldcut.phase5a.executables import MediaToolchain
from meldcut.web.app import create_app


class MeldCutRebrandTests(unittest.TestCase):
    def test_imports_and_legacy_shim(self) -> None:
        import meldcut
        self.assertEqual(meldcut.__version__, "0.1.0")
        with self.assertWarns(DeprecationWarning):
            import importlib
            if "ai_video_studio" in sys.modules:
                importlib.reload(sys.modules["ai_video_studio"])
            else:
                importlib.import_module("ai_video_studio")

    def test_fastapi_title_and_health_application_name(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            app = create_app(projects_root=Path(tmp) / "projects")
            self.assertEqual(app.title, "MeldCut")
            self.assertEqual(app.version, "0.2.0")
            client = TestClient(app)
            resp = client.get("/api/health")
            self.assertEqual(resp.status_code, 200)
            self.assertEqual(resp.json()["application"], "MeldCut")
            self.assertEqual(resp.json()["status"], "ready")

    def test_env_precedence_and_legacy_fallback(self) -> None:
        with patch.dict(os.environ, {"MELDCUT_FFMPEG": "/new/ffmpeg", "AI_VIDEO_STUDIO_FFMPEG": "/old/ffmpeg"}, clear=False):
            self.assertEqual(get_env_with_legacy("MELDCUT_FFMPEG", "AI_VIDEO_STUDIO_FFMPEG"), "/new/ffmpeg")
        with patch.dict(os.environ, {"AI_VIDEO_STUDIO_FFMPEG": "/old/ffmpeg"}, clear=True):
            self.assertEqual(get_env_with_legacy("MELDCUT_FFMPEG", "AI_VIDEO_STUDIO_FFMPEG"), "/old/ffmpeg")

        with tempfile.TemporaryDirectory() as tmp:
            cfg = Path(tmp) / "media-tools.json"
            custom_bin = Path(tmp) / "custom-ffmpeg.exe"
            custom_bin.write_text("fake", encoding="utf-8")
            cfg.write_text(json.dumps({"ffmpeg_env": "CUSTOM_FFMPEG_BIN", "ffprobe_env": "CUSTOM_FFPROBE_BIN"}), encoding="utf-8")
            with (
                patch("shutil.which", return_value=None),
                patch.dict(os.environ, {"CUSTOM_FFMPEG_BIN": str(custom_bin), "MELDCUT_FFMPEG": "/ignored"}, clear=True),
                patch.object(MediaToolchain, "_version", return_value="9.0"),
            ):
                with self.assertRaises(Exception):
                    # Missing custom ffprobe proves custom ffmpeg_env resolved first without failing on ffmpeg.
                    MediaToolchain.discover(cfg)

    def test_cli_entrypoints_meldcut_and_studio(self) -> None:
        scripts_dir = Path(sys.executable).parent
        meldcut_exe = scripts_dir / ("meldcut.exe" if os.name == "nt" else "meldcut")
        studio_exe = scripts_dir / ("studio.exe" if os.name == "nt" else "studio")
        self.assertTrue(meldcut_exe.is_file(), f"Missing entry point: {meldcut_exe}")
        self.assertTrue(studio_exe.is_file(), f"Missing legacy entry point: {studio_exe}")

        m_ver = subprocess.run([str(meldcut_exe), "version"], capture_output=True, text=True, check=False)
        self.assertEqual(m_ver.returncode, 0)
        self.assertEqual(m_ver.stdout.strip(), "0.1.0")
        self.assertEqual(m_ver.stderr.strip(), "")

        s_ver = subprocess.run([str(studio_exe), "version"], capture_output=True, text=True, check=False)
        self.assertEqual(s_ver.returncode, 0)
        self.assertEqual(s_ver.stdout.strip(), "0.1.0")
        self.assertIn("legacy alias", s_ver.stderr)

    def test_theme_fallback_remotion_id_and_launchers(self) -> None:
        app_tsx = Path("web/src/App.tsx").read_text(encoding="utf-8")
        self.assertIn('localStorage.getItem("meldcut-theme") ?? localStorage.getItem("studio-theme")', app_tsx)
        self.assertIn("Meld<span>Cut</span>", app_tsx)

        root_tsx = Path("remotion/Root.tsx").read_text(encoding="utf-8")
        self.assertIn('id="StudioVertical"', root_tsx)
        self.assertIn('title: "MeldCut"', root_tsx)

        start_bat = Path("start.bat").read_text(encoding="utf-8")
        self.assertIn("meldcut.web.app:app", start_bat)
        self.assertIn("$health.application -eq 'MeldCut'", start_bat)
        self.assertIn("$health.application -eq 'AI Video Studio'", start_bat)

        share_ps1 = Path("scripts/share_web.ps1").read_text(encoding="utf-8")
        self.assertIn("MELDCUT_TUNNEL_USER", share_ps1)
        self.assertIn("AI_VIDEO_STUDIO_TUNNEL_USER", share_ps1)
        self.assertIn('$health.application -ne "MeldCut"', share_ps1)


if __name__ == "__main__":
    unittest.main()
