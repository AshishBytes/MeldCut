import json
import hashlib
import tempfile
import unittest
from pathlib import Path
from uuid import uuid4

from ai_video_studio.phase1.duration import estimate_duration
from ai_video_studio.phase1.models import (
    ArtifactValidationError, FactCheckReport, ResearchPackage, ScriptVersion, SourceReference,
)
from ai_video_studio.phase1.services import FactCheckService, Phase1Error, ResearchService, ScriptService
from ai_video_studio.projects.service import ProjectError, ProjectService


class Phase1Tests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name) / "projects"
        self.project = ProjectService().initialize("phase1-demo", self.root)
        self.manifest = json.loads((self.project / "project.json").read_text(encoding="utf-8"))
        self.project_id = self.manifest["project_id"]

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def test_research_and_source_models_validate(self) -> None:
        package = ResearchPackage.new(self.project_id, "A carefully researched topic")
        source = SourceReference(str(uuid4()), "Official source", "Publisher", "https://example.com/source",
                                 None, "2026-11-08", "official_publication", ["Finding"], ["claim-1"], "Primary source")
        data = package.__dict__ | {"factual_claims": [], "source_ids": [source.source_id],
                                   "conflicting_information": [], "uncertainties": [],
                                   "research_questions": ["What is known?"], "findings": ["Finding"],
                                   "research_status": "research_complete"}
        ResearchPackage.from_dict(data)
        SourceReference.from_dict(source.__dict__)
        with self.assertRaises(ArtifactValidationError):
            SourceReference.from_dict({"source_id": "bad"})

    def test_research_service_validates_saved_package(self) -> None:
        package = ResearchPackage.new(self.project_id, "Topic")
        package.research_status = "research_complete"
        package.research_questions = ["Question"]
        package.findings = ["Finding"]
        package.uncertainties = []
        package.conflicting_information = []
        (self.project / "research" / "research.json").write_text(json.dumps(package.__dict__), encoding="utf-8")
        (self.project / "research" / "sources.json").write_text(json.dumps({"sources": []}), encoding="utf-8")
        self.assertEqual(ResearchService().status(self.project, self.root), "research_complete")

    def test_script_creation_is_versioned_and_non_overwriting(self) -> None:
        service = ScriptService()
        first = service.create(self.project, self.project_id, "First draft", "Topic", "This is a short narration.", root=self.root)
        second = service.create(self.project, self.project_id, "Second draft", "Topic", "Another narration.", root=self.root)
        self.assertEqual((first.version, second.version), ("001", "002"))
        first_path = self.project / "scripts" / "draft-001.json"
        first_content = first_path.read_text(encoding="utf-8")
        with self.assertRaises(ProjectError):
            service.storage.write_json_new(self.project, "scripts/draft-001.json", first.to_dict(), self.root)
        self.assertEqual(first_path.read_text(encoding="utf-8"), first_content)

    def test_duration_estimation_is_adaptive_and_rejects_invalid_rates(self) -> None:
        estimate = estimate_duration("One sentence. Another sentence!", speaking_rate=120)
        self.assertEqual(estimate.word_count, 4)
        self.assertGreater(estimate.upper_seconds, estimate.lower_seconds)
        with self.assertRaises(ValueError):
            estimate_duration("text", speaking_rate=0)
        with self.assertRaises(ValueError):
            estimate_duration("text", minimum_seconds=10, maximum_seconds=5)

    def test_fact_check_status_validation(self) -> None:
        with self.assertRaises(ArtifactValidationError):
            FactCheckReport.from_dict({
                "report_id": str(uuid4()), "project_id": self.project_id, "script_id": str(uuid4()),
                "version": "001", "script_sha256": "0" * 64, "checked_at": "2026-11-08", "claims": [{
                    "claim_id": "c1", "statement": "Claim", "status": "made_up", "evidence_source_ids": []
                }], "overall_status": "fact_check_complete"
            })

    def test_approval_requires_explicit_valid_workflow_and_preserves_draft(self) -> None:
        script_service = ScriptService()
        script = script_service.create(self.project, self.project_id, "Draft", "Topic", "Narration.", root=self.root)
        script_path = self.project / "scripts" / "draft-001.json"
        with self.assertRaises(Phase1Error):
            script_service.approve(self.project, "001", self.root)
        script_data = json.loads(script_path.read_text(encoding="utf-8"))
        script_data["workflow_status"] = "awaiting_approval"
        script_data["fact_check_status"] = "fact_check_complete"
        script_path.write_text(json.dumps(script_data), encoding="utf-8")
        report = {
            "report_id": str(uuid4()), "project_id": self.project_id, "script_id": script.script_id,
            "version": "001", "script_sha256": hashlib.sha256(script_path.read_bytes()).hexdigest(),
            "checked_at": "2026-11-08", "claims": [],
            "overall_status": "fact_check_complete",
        }
        (self.project / "scripts" / "fact-check-001.json").write_text(json.dumps(report), encoding="utf-8")
        # The approval command is explicit and produces a separate immutable artifact.
        script_service.approve(self.project, "001", self.root)
        self.assertTrue((self.project / "scripts" / "approved.json").is_file())
        self.assertEqual(json.loads(script_path.read_text(encoding="utf-8"))["workflow_status"], "awaiting_approval")
        with self.assertRaises(Phase1Error):
            script_service.approve(self.project, "001", self.root)

    def test_unsupported_claim_blocks_approval(self) -> None:
        script_service = ScriptService()
        script = script_service.create(self.project, self.project_id, "Draft", "Topic", "Narration.", root=self.root)
        path = self.project / "scripts" / "draft-001.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        data.update({"workflow_status": "awaiting_approval", "fact_check_status": "fact_check_complete"})
        path.write_text(json.dumps(data), encoding="utf-8")
        report = {"report_id": str(uuid4()), "project_id": self.project_id, "script_id": script.script_id,
                  "version": "001", "script_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                  "checked_at": "2026-11-08", "claims": [{
                      "claim_id": "c1", "statement": "Unsupported", "status": "unsupported",
                      "evidence_source_ids": []}], "overall_status": "fact_check_complete"}
        (self.project / "scripts" / "fact-check-001.json").write_text(json.dumps(report), encoding="utf-8")
        with self.assertRaisesRegex(Phase1Error, "Unsupported"):
            script_service.approve(self.project, "001", self.root)

    def test_fact_check_for_version_001_cannot_approve_version_002(self) -> None:
        script_service = ScriptService()
        first = script_service.create(self.project, self.project_id, "First", "Topic", "First narration.", root=self.root)
        second = script_service.create(self.project, self.project_id, "Second", "Topic", "Second narration.", root=self.root)
        second_path = self.project / "scripts" / "draft-002.json"
        second_data = json.loads(second_path.read_text(encoding="utf-8"))
        second_data.update({"workflow_status": "awaiting_approval", "fact_check_status": "fact_check_complete"})
        second_path.write_text(json.dumps(second_data), encoding="utf-8")
        report = {"report_id": str(uuid4()), "project_id": self.project_id, "script_id": first.script_id,
                  "version": "001", "script_sha256": hashlib.sha256((self.project / "scripts" / "draft-001.json").read_bytes()).hexdigest(),
                  "checked_at": "2026-11-08", "claims": [], "overall_status": "fact_check_complete"}
        (self.project / "scripts" / "fact-check-002.json").write_text(json.dumps(report), encoding="utf-8")
        with self.assertRaisesRegex(Phase1Error, "does not match"):
            script_service.approve(self.project, "002", self.root)

    def test_fact_check_cannot_approve_modified_script_content(self) -> None:
        script_service = ScriptService()
        script = script_service.create(self.project, self.project_id, "Draft", "Topic", "Original narration.", root=self.root)
        path = self.project / "scripts" / "draft-001.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        data.update({"workflow_status": "awaiting_approval", "fact_check_status": "fact_check_complete"})
        path.write_text(json.dumps(data), encoding="utf-8")
        original_hash = hashlib.sha256(path.read_bytes()).hexdigest()
        report = {"report_id": str(uuid4()), "project_id": self.project_id, "script_id": script.script_id,
                  "version": "001", "script_sha256": original_hash, "checked_at": "2026-11-08",
                  "claims": [], "overall_status": "fact_check_complete"}
        (self.project / "scripts" / "fact-check-001.json").write_text(json.dumps(report), encoding="utf-8")
        data["narration_text"] = "Modified after fact-check."
        path.write_text(json.dumps(data), encoding="utf-8")
        with self.assertRaisesRegex(Phase1Error, "content"):
            script_service.approve(self.project, "001", self.root)

    def test_fact_check_service_reads_versioned_report(self) -> None:
        script = ScriptService().create(self.project, self.project_id, "Draft", "Topic", "Narration.", root=self.root)
        draft_path = self.project / "scripts" / "draft-001.json"
        report = {"report_id": str(uuid4()), "project_id": self.project_id, "script_id": script.script_id,
                  "version": "001", "script_sha256": hashlib.sha256(draft_path.read_bytes()).hexdigest(),
                  "checked_at": "2026-11-08", "claims": [],
                  "overall_status": "requires_human_review"}
        (self.project / "scripts" / "fact-check-001.json").write_text(json.dumps(report), encoding="utf-8")
        self.assertEqual(FactCheckService().status(self.project, "draft-001", self.root), "requires_human_review")
