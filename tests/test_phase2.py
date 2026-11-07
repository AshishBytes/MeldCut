import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from uuid import uuid4

from ai_video_studio.phase1.models import ScriptVersion
from ai_video_studio.phase2.models import ArtifactValidationError, FlowPromptPackage, ScenePlan
from ai_video_studio.phase2.services import FlowPromptService, Phase2Error, Phase2Storage, ScenePlanService
from ai_video_studio.projects.service import ProjectService


class Phase2Tests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name) / "projects"
        self.project = ProjectService().initialize("phase2-demo", self.root)
        manifest = json.loads((self.project / "project.json").read_text(encoding="utf-8"))
        self.project_id = manifest["project_id"]
        script = ScriptVersion.new(self.project_id, "001", "Approved", "Topic", "First sentence. Second sentence.")
        script = ScriptVersion(**{**script.__dict__, "workflow_status": "approved", "approval_status": "approved"})
        (self.project / "scripts" / "approved.json").write_text(json.dumps(script.to_dict(), indent=2) + "\n", encoding="utf-8")
        self.script = script
        self.script_hash = hashlib.sha256((self.project / "scripts" / "approved.json").read_bytes()).hexdigest()
        continuity = {"entries": [{"continuity_id": "location-phone", "entity_type": "location", "description": "A modern city street", "attributes": {"palette": "cool blue"}}]}
        (self.project / "scenes" / "continuity.json").write_text(json.dumps(continuity), encoding="utf-8")
        self.write_plan()

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def shot(self, shot_id: str, scene_id: str, order: int, start: float, end: float, text: str, importance: int = 7) -> dict:
        tier = "A" if importance >= 9 else "B" if importance >= 6 else "C"
        return {
            "shot_id": shot_id, "scene_id": scene_id, "order": order, "shot_type": "wide_shot",
            "asset_source": "flow_generated", "narration_text": text, "narration_reference": [f"sentence-{order}"],
            "estimated_start_time": start, "estimated_end_time": end, "estimated_duration": end - start,
            "timing_confidence": "medium", "boundary_reason": "Narrative beat boundary",
            "importance_score": importance, "quality_tier": tier,
            "visual_description": "A clear visual illustration of the narration",
            "camera_framing": "vertical medium-wide composition", "camera_movement": "slow push-in",
            "lighting": "soft daylight", "environment": "A modern city street",
            "continuity_ids": ["location-phone"], "transition": "straight cut", "generation_status": "planned",
        }

    def write_plan(self, shots: list[dict] | None = None) -> None:
        shots = shots or [self.shot("shot-001", "scene-001", 1, 0, 2, "First sentence."),
                          self.shot("shot-002", "scene-001", 2, 2, 4, "Second sentence.")]
        plan = {
            "project_id": self.project_id, "script_id": self.script.script_id, "script_version": "001",
            "script_content_sha256": self.script_hash, "scene_plan_id": "a3d58d45-7c89-4a93-9e1b-5db8d3f11e0b",
            "version": "001", "created_at": "2026-11-08", "timing_basis": "estimated_script",
            "estimated_total_duration": shots[-1]["estimated_end_time"],
            "narrative_sections": [{"scene_id": "scene-001", "order": 1, "title": "Core explanation",
                                    "narration_text": "First sentence. Second sentence.",
                                    "shot_ids": [shot["shot_id"] for shot in shots],
                                    "boundary_reason": "One coherent narrative unit."}],
            "shots": shots, "continuity_references": ["location-phone"], "approval_status": "pending",
        }
        (self.project / "scenes" / "scene-plan-001.json").write_text(json.dumps(plan, indent=2) + "\n", encoding="utf-8")

    def prompt_package(self) -> dict:
        prompts = []
        for shot_id, scene_id in (("shot-001", "scene-001"), ("shot-002", "scene-001")):
            prompts.append({
                "prompt_id": str(uuid4()), "project_id": self.project_id, "scene_id": scene_id,
                "shot_id": shot_id, "prompt_version": "001", "prompt_text": "Vertical 9:16 shot showing one clear action in a modern city street, soft daylight, consistent cool-blue palette, natural motion, no text overlays.",
                "negative_prompt": "No logos, no captions, no extra characters, no distorted anatomy.",
                "aspect_ratio": "9:16", "requested_resolution": None, "model_or_generation_mode": None,
                "estimated_duration": 2.0, "reference_assets": [],
                "continuity_instructions": ["Keep the modern city street and cool-blue palette consistent."],
                "importance_score": 7, "quality_tier": "B", "generation_status": "ready_for_flow",
            })
        return {"prompt_package_id": "d5e3e7bd-8d55-4e98-ae2f-84c70682c6b3", "project_id": self.project_id,
                "scene_plan_id": "a3d58d45-7c89-4a93-9e1b-5db8d3f11e0b", "scene_plan_version": "001",
                "version": "001", "created_at": "2026-11-08", "prompts": prompts}

    def test_scene_plan_validates_script_hash_timeline_and_continuity(self) -> None:
        plan = ScenePlanService().validate(self.project, self.root)
        self.assertEqual(len(plan.shots), 2)
        self.assertEqual(plan.timing_basis, "estimated_script")

    def test_phase2_schema_required_fields_exist_in_runtime_artifacts(self) -> None:
        plan = json.loads((self.project / "scenes" / "scene-plan-001.json").read_text(encoding="utf-8"))
        schema = json.loads(Path("schemas/scene-plan.schema.json").read_text(encoding="utf-8"))
        self.assertTrue(set(schema["required"]).issubset(plan.keys()))
        prompt = self.prompt_package()
        prompt_schema = json.loads(Path("schemas/flow-prompts.schema.json").read_text(encoding="utf-8"))
        self.assertTrue(set(prompt_schema["required"]).issubset(prompt.keys()))

    def test_stale_scene_plan_is_rejected(self) -> None:
        approved_path = self.project / "scripts" / "approved.json"
        approved_path.write_text(approved_path.read_text(encoding="utf-8") + "\n", encoding="utf-8")
        with self.assertRaisesRegex(Phase2Error, "stale"):
            ScenePlanService().validate(self.project, self.root)

    def test_invalid_shot_order_gap_and_narration_coverage_fail(self) -> None:
        shots = [self.shot("shot-001", "scene-001", 1, 0, 2, "First sentence."),
                 self.shot("shot-002", "scene-001", 3, 2.5, 4, "Wrong sentence.")]
        self.write_plan(shots)
        with self.assertRaises(Phase2Error):
            ScenePlanService().validate(self.project, self.root)

    def test_quality_tier_boundaries_are_enforced(self) -> None:
        invalid = self.shot("shot-001", "scene-001", 1, 0, 2, "First sentence.", 9)
        invalid["quality_tier"] = "B"
        self.write_plan([invalid, self.shot("shot-002", "scene-001", 2, 2, 4, "Second sentence.")])
        with self.assertRaises(ArtifactValidationError):
            ScenePlan.from_dict(json.loads((self.project / "scenes" / "scene-plan-001.json").read_text(encoding="utf-8")))

    def test_prompt_package_validates_scene_references(self) -> None:
        package = self.prompt_package()
        (self.project / "flow").mkdir(exist_ok=True)
        (self.project / "flow" / "prompts-001.json").write_text(json.dumps(package), encoding="utf-8")
        result = FlowPromptService().validate(self.project, self.root)
        self.assertEqual(len(result.prompts), 2)

    def test_generation_records_are_manual_and_not_duplicated(self) -> None:
        (self.project / "flow" / "prompts-001.json").write_text(json.dumps(self.prompt_package()), encoding="utf-8")
        service = FlowPromptService()
        record = service.record(self.project, "shot-001", model="manual-flow", resolution="unverified", root=self.root)
        self.assertEqual(record.review_status, "submitted_manually")
        with self.assertRaisesRegex(Phase2Error, "already exists"):
            service.record(self.project, "shot-001", model="manual-flow", root=self.root)
        event = service.review(self.project, "shot-001", "approved", "Human review passed.", self.root)
        self.assertEqual(event["status"], "approved")
        self.assertEqual(service.generation_status(self.project, self.root)["by_status"], {"approved": 1})
        with self.assertRaisesRegex(Phase2Error, "safe video filename"):
            service.record(self.project, "shot-002", downloaded_filename="..\\outside.mp4", root=self.root)

    def test_prompt_unknown_shot_fails(self) -> None:
        package = self.prompt_package()
        package["prompts"][0]["shot_id"] = "unknown"
        (self.project / "flow" / "prompts-001.json").write_text(json.dumps(package), encoding="utf-8")
        with self.assertRaisesRegex(Phase2Error, "unknown shot"):
            FlowPromptService().validate(self.project, self.root)
