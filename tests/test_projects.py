import json
import tempfile
import unittest
from pathlib import Path

from ai_video_studio.cli.main import main
from ai_video_studio.projects.service import ProjectService


class ProjectServiceTests(unittest.TestCase):
    def test_initialize_and_validate_project(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            project_path = ProjectService().initialize("demo", root)
            self.assertEqual(ProjectService().validate(project_path, root), project_path)
            manifest = json.loads((project_path / "project.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["resolution"], {"width": 1080, "height": 1920})
            self.assertIsNone(manifest["estimated_duration_seconds"])

    def test_cli_version(self) -> None:
        self.assertEqual(main(["version"]), 0)

    def test_invalid_project_name(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(Exception):
                ProjectService().initialize("bad name", Path(directory))
