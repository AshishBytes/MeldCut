import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from ai_video_studio.cli.main import main
from ai_video_studio.core.config import ConfigError, load_json_config
from ai_video_studio.projects.models import ProjectManifest
from ai_video_studio.projects.service import REQUIRED_MANIFEST_FIELDS, ProjectError, ProjectService


class ProjectServiceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name) / "projects"
        self.service = ProjectService()

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def create_project(self) -> Path:
        return self.service.initialize("demo", self.root)

    def read_manifest(self, project_path: Path) -> dict:
        return json.loads((project_path / "project.json").read_text(encoding="utf-8"))

    def write_manifest(self, project_path: Path, manifest: object) -> None:
        (project_path / "project.json").write_text(json.dumps(manifest), encoding="utf-8")

    def test_flow_review_cli_handles_transition_event_without_review_id(self) -> None:
        class StubFlowService:
            def review(self, *args, **kwargs):
                return {"transition_id": "transition-only-id"}

        with patch("ai_video_studio.cli.main.FlowPromptService", return_value=StubFlowService()), \
             patch("builtins.print") as output:
            result = main(["flow", "review", "demo", "shot-001", "--status", "reviewing",
                           "--notes", "Review started.", "--root", str(self.root)])
        self.assertEqual(result, 0)
        output.assert_called_once_with("Recorded Flow review: transition-only-id")

    def test_initialize_and_validate_project(self) -> None:
        project_path = self.create_project()
        self.assertEqual(self.service.validate(project_path, self.root), project_path.resolve())
        manifest = self.read_manifest(project_path)
        self.assertEqual(manifest["resolution"], {"width": 1080, "height": 1920})
        self.assertIsNone(manifest["estimated_duration_seconds"])
        self.assertTrue((project_path / "input" / "research").is_dir())

    def test_status_cli_writes_a_persistent_project_snapshot(self) -> None:
        self.create_project()
        self.assertEqual(main(["status", "demo", "--root", str(self.root)]), 0)
        self.assertTrue((self.root / "demo" / "reports" / "workflow-state.json").is_file())

    def test_duplicate_initialization_preserves_existing_files(self) -> None:
        project_path = self.create_project()
        sentinel = project_path / "project.json"
        original = sentinel.read_text(encoding="utf-8")
        with self.assertRaises(ProjectError):
            self.service.initialize("demo", self.root)
        self.assertEqual(sentinel.read_text(encoding="utf-8"), original)

    def test_invalid_names_are_rejected(self) -> None:
        for invalid_name in ("bad name", "../escape", "", ".", "a/b", "a\\b"):
            with self.subTest(invalid_name=invalid_name), self.assertRaises(ProjectError):
                self.service.initialize(invalid_name, self.root)

    def test_out_of_root_and_traversal_validation_are_rejected(self) -> None:
        outside = Path(self.temp_dir.name) / "outside"
        self.service.initialize("outside", outside)
        with self.assertRaises(ProjectError):
            self.service.validate(outside / "outside", self.root)
        with self.assertRaises(ProjectError):
            self.service.validate(Path("..") / "outside" / "outside", self.root)

    def test_missing_required_manifest_field_fails(self) -> None:
        project_path = self.create_project()
        manifest = self.read_manifest(project_path)
        manifest.pop("fps")
        self.write_manifest(project_path, manifest)
        with self.assertRaisesRegex(ProjectError, "missing fields: fps"):
            self.service.validate(project_path, self.root)

    def test_wrong_manifest_types_fail_with_readable_errors(self) -> None:
        project_path = self.create_project()
        manifest = self.read_manifest(project_path)
        manifest["resolution"] = "1080x1920"
        self.write_manifest(project_path, manifest)
        with self.assertRaisesRegex(ProjectError, "resolution must be an object"):
            self.service.validate(project_path, self.root)

    def test_invalid_json_fails_with_readable_error(self) -> None:
        project_path = self.create_project()
        (project_path / "project.json").write_text("{not json", encoding="utf-8")
        with self.assertRaisesRegex(ProjectError, "Invalid JSON"):
            self.service.validate(project_path, self.root)

    def test_models_and_schema_share_required_manifest_fields(self) -> None:
        ProjectManifest.new("schema-check")
        schema = json.loads(Path("schemas/project-manifest.schema.json").read_text(encoding="utf-8"))
        self.assertEqual(set(schema["required"]), REQUIRED_MANIFEST_FIELDS)

    def test_python_model_rejects_incompatible_video_defaults(self) -> None:
        with self.assertRaises(ValueError):
            ProjectManifest.new("invalid").__class__(
                project_id="id",
                name="invalid",
                created_at="2026-01-01T00:00:00+00:00",
                fps=30,
            )

    def test_cli_version(self) -> None:
        self.assertEqual(main(["version"]), 0)


class ConfigurationTests(unittest.TestCase):
    def test_repository_configurations_load(self) -> None:
        for filename in ("reels-profile.json", "audio-providers.json", "flow-pricing.json"):
            with self.subTest(filename=filename):
                self.assertIsInstance(load_json_config(filename), dict)

    def test_missing_malformed_and_non_object_config_fail(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            config_dir = Path(directory)
            (config_dir / "bad.json").write_text("{bad", encoding="utf-8")
            (config_dir / "list.json").write_text("[]", encoding="utf-8")
            with self.assertRaises(ConfigError):
                load_json_config("missing.json", config_dir)
            with self.assertRaisesRegex(ConfigError, "Invalid JSON"):
                load_json_config("bad.json", config_dir)
            with self.assertRaisesRegex(ConfigError, "JSON object"):
                load_json_config("list.json", config_dir)


class RepositorySafetyTests(unittest.TestCase):
    def test_gitignore_covers_runtime_and_secret_outputs(self) -> None:
        gitignore = Path(".gitignore").read_text(encoding="utf-8")
        for entry in (".venv/", ".env", "credentials/", "*.mp4", "outputs/", "tmp/"):
            self.assertIn(entry, gitignore)
