import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from uuid import uuid4

from ai_video_studio.assets.service import AssetService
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
        # Phase 3 approval integrity: the fixture represents a previously
        # validated downloaded asset without requiring a real media file.
        (self.project / "assets" / "manifest.json").write_text(json.dumps({
            "schema_version": 1, "manifest_version": 1, "assets": [{
                "asset_id": str(uuid4()), "project_id": self.project_id, "shot_id": "shot-001",
                "scene_id": "scene-001", "asset_type": "flow_video", "original_filename": "fixture.mp4",
                "stored_filename": "fixture.mp4", "relative_path": "assets/generated/shot-001/fixture.mp4",
                "file_size": 1, "sha256": hashlib.sha256(b"fixture").hexdigest(), "mime_type": "video/mp4", "extension": ".mp4",
                "registered_at": "2026-11-08T00:00:00+00:00", "asset_source": "flow_generated",
                "validation_status": "valid", "review_status": "unreviewed", "metadata": {}, "notes": "fixture"
            }], "events": []}), encoding="utf-8")
        (self.project / "assets" / "generated" / "shot-001").mkdir(parents=True, exist_ok=True)
        (self.project / "assets" / "generated" / "shot-001" / "fixture.mp4").write_bytes(b"fixture")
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

    def test_new_scene_plan_version_does_not_overwrite_previous_version(self) -> None:
        original_path = self.project / "scenes" / "scene-plan-001.json"
        original_content = original_path.read_text(encoding="utf-8")
        next_path = self.project / "scenes" / "scene-plan-002.json"
        next_data = json.loads(original_content)
        next_data["version"] = "002"
        next_data["scene_plan_id"] = str(uuid4())
        next_path.write_text(json.dumps(next_data), encoding="utf-8")
        self.assertEqual(original_path.read_text(encoding="utf-8"), original_content)
        self.assertEqual(ScenePlanService().validate(self.project, self.root).version, "002")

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
        manifest_path = self.project / "assets" / "manifest.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8")); manifest["assets"][0]["generation_attempt_id"] = record.record_id
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
        self.assertEqual(record.review_status, "submitted_manually")
        with self.assertRaisesRegex(Phase2Error, "cannot be downloaded"):
            service.transition(self.project, "shot-001", "downloaded", "Too early", root=self.root)
        with self.assertRaisesRegex(Phase2Error, "before it is downloaded"):
            service.review(self.project, "shot-001", "reviewing", "Too early", self.root)
        with self.assertRaises(Phase2Error):
            service.review(self.project, "shot-001", "approved", "Too early", self.root)
        service.transition(self.project, "shot-001", "generated", "Manual generation result confirmed.", root=self.root)
        service.transition(self.project, "shot-001", "downloaded", "Downloaded file confirmed.", "file-check", "shot-001.mp4", self.root)
        reviewing_event = service.review(self.project, "shot-001", "reviewing", "Ready for human review.", self.root)
        approved_event = service.review(self.project, "shot-001", "approved", "Human review passed.", self.root)
        self.assertTrue(reviewing_event["review_id"])
        self.assertTrue(approved_event["review_id"])
        with self.assertRaisesRegex(Phase2Error, "already exists"):
            service.record(self.project, "shot-001", model="manual-flow", root=self.root)
        log = json.loads((self.project / "flow" / "generation-log.json").read_text(encoding="utf-8"))
        self.assertTrue(all(item["transitioned_at"] and item["action_source"] for item in log["transitions"]))
        self.assertEqual(log["transitions"][-1]["to_status"], "approved")
        self.assertEqual(service.generation_status(self.project, self.root)["by_status"], {"approved": 1})
        assets = json.loads((self.project / "assets" / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(assets["assets"][0]["review_status"], "unreviewed")
        self.assertEqual(assets["events"][-1]["review_status"], "approved")
        asset_manifest = AssetService().read_manifest(self.project, self.root)
        self.assertEqual(AssetService.effective_review_status(asset_manifest, asset_manifest.assets[0]), "approved")
        with self.assertRaisesRegex(Phase2Error, "safe video filename"):
            service.record(self.project, "shot-002", downloaded_filename="..\\outside.mp4", root=self.root)

    def test_new_prompt_version_starts_fresh_without_erasing_approved_history(self) -> None:
        package = self.prompt_package()
        (self.project / "flow").mkdir(exist_ok=True)
        (self.project / "flow" / "prompts-001.json").write_text(json.dumps(package), encoding="utf-8")
        old_prompt = package["prompts"][0]
        (self.project / "flow" / "generation-log.json").write_text(json.dumps({
            "records": [{"record_id": "old-attempt", "shot_id": "shot-001",
                         "prompt_id": old_prompt["prompt_id"], "prompt_version": "001",
                         "review_status": "submitted_manually"}],
            "reviews": [],
            "transitions": [{"transition_id": "old-approved", "shot_id": "shot-001",
                             "record_id": "old-attempt", "from_status": "reviewing",
                             "to_status": "approved", "transitioned_at": "2026-11-08",
                             "action_source": "web", "notes": "Approved old clip."},
                            {"transition_id": "legacy-ready", "shot_id": "shot-001",
                             "record_id": None, "from_status": "planned",
                             "to_status": "ready_for_flow", "transitioned_at": "2026-11-08",
                             "action_source": "web", "notes": "Legacy prompt lifecycle event."}],
        }), encoding="utf-8")

        new_package = json.loads(json.dumps(package))
        new_package["prompt_package_id"] = str(uuid4())
        new_package["version"] = "002"
        new_package["prompts"][0]["prompt_id"] = str(uuid4())
        new_package["prompts"][0]["prompt_version"] = "002"
        new_package["prompts"][0]["generation_status"] = "planned"
        (self.project / "flow" / "prompts-002.json").write_text(json.dumps(new_package), encoding="utf-8")

        service = FlowPromptService()
        ready = service.transition(self.project, "shot-001", "ready_for_flow", "Revised prompt ready.", root=self.root)
        self.assertEqual(ready["prompt_version"], "002")
        record = service.record(self.project, "shot-001", model="manual-flow", root=self.root)
        self.assertEqual(record.prompt_version, "002")
        log = json.loads((self.project / "flow" / "generation-log.json").read_text(encoding="utf-8"))
        self.assertEqual([item["record_id"] for item in log["records"]], ["old-attempt", record.record_id])
        self.assertEqual(log["transitions"][-1]["record_id"], record.record_id)

    def test_rejected_and_failed_shots_require_explicit_retry(self) -> None:
        (self.project / "flow" / "prompts-001.json").write_text(json.dumps(self.prompt_package()), encoding="utf-8")
        service = FlowPromptService()
        first = service.record(self.project, "shot-001", root=self.root)
        manifest_path = self.project / "assets" / "manifest.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8")); manifest["assets"][0]["generation_attempt_id"] = first.record_id
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
        service.transition(self.project, "shot-001", "generated", "Generated result confirmed.", root=self.root)
        service.transition(self.project, "shot-001", "downloaded", "Downloaded result confirmed.", "file-check", "first.mp4", self.root)
        service.review(self.project, "shot-001", "reviewing", "Review started.", self.root)
        service.review(self.project, "shot-001", "rejected", "Continuity mismatch.", self.root)
        asset_manifest = AssetService().read_manifest(self.project, self.root)
        self.assertEqual(AssetService.effective_review_status(asset_manifest, asset_manifest.assets[0]), "rejected")
        with self.assertRaisesRegex(Phase2Error, "retry event"):
            service.record(self.project, "shot-001", root=self.root)
        service.transition(self.project, "shot-001", "retry_pending", "Retry explicitly requested.", root=self.root)
        service.transition(self.project, "shot-001", "ready_for_flow", "Retry is ready for manual submission.", root=self.root)
        retry = service.record(self.project, "shot-001", root=self.root)
        self.assertNotEqual(retry.record_id, "")
        self.assertEqual(service.generation_status(self.project, self.root)["records"], 2)
        with self.assertRaises(Phase2Error):
            service.transition(self.project, "shot-001", "downloaded", "Invalid retry transition.", "cli", "retry.mp4", self.root)

    def test_rejected_attempt_does_not_invalidate_previous_approved_attempt(self) -> None:
        prompt_path = self.project / "flow" / "prompts-001.json"
        prompt_path.write_text(json.dumps(self.prompt_package()), encoding="utf-8")
        service = FlowPromptService()
        first = service.record(self.project, "shot-001", root=self.root)
        manifest_path = self.project / "assets" / "manifest.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8")); manifest["assets"][0]["generation_attempt_id"] = first.record_id
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
        service.transition(self.project, "shot-001", "generated", "First result confirmed.", root=self.root)
        service.transition(self.project, "shot-001", "downloaded", "First download confirmed.", "file-check", "first.mp4", self.root)
        service.review(self.project, "shot-001", "reviewing", "First review.", self.root)
        service.review(self.project, "shot-001", "approved", "First attempt approved.", self.root)
        package = self.prompt_package()
        package["prompts"][0]["prompt_id"] = str(uuid4())
        package["prompts"][0]["prompt_version"] = "002"
        prompt_path.write_text(json.dumps(package), encoding="utf-8")
        service.record(self.project, "shot-001", root=self.root)
        service.transition(self.project, "shot-001", "generated", "Second result confirmed.", root=self.root)
        service.transition(self.project, "shot-001", "downloaded", "Second download confirmed.", "file-check", "second.mp4", self.root)
        service.review(self.project, "shot-001", "reviewing", "Second review.", self.root)
        service.review(self.project, "shot-001", "rejected", "Second attempt rejected for continuity.", self.root)
        self.assertEqual(service.generation_status(self.project, self.root)["by_status"], {"approved": 1, "rejected": 1})

    def test_failed_shot_requires_explicit_retry_before_resubmission(self) -> None:
        (self.project / "flow" / "prompts-001.json").write_text(json.dumps(self.prompt_package()), encoding="utf-8")
        service = FlowPromptService()
        service.record(self.project, "shot-001", root=self.root)
        service.transition(self.project, "shot-001", "failed", "Manual submission failed.", root=self.root)
        with self.assertRaisesRegex(Phase2Error, "retry event"):
            service.record(self.project, "shot-001", root=self.root)
        service.transition(self.project, "shot-001", "retry_pending", "Retry explicitly requested after failure.", root=self.root)
        service.transition(self.project, "shot-001", "ready_for_flow", "Retry ready for manual submission.", root=self.root)
        self.assertEqual(service.record(self.project, "shot-001", root=self.root).review_status, "submitted_manually")

    def test_prompt_unknown_shot_fails(self) -> None:
        package = self.prompt_package()
        package["prompts"][0]["shot_id"] = "unknown"
        (self.project / "flow" / "prompts-001.json").write_text(json.dumps(package), encoding="utf-8")
        with self.assertRaisesRegex(Phase2Error, "unknown shot"):
            FlowPromptService().validate(self.project, self.root)

    def test_non_generated_shots_do_not_require_or_accept_flow_prompts(self) -> None:
        plan_path = self.project / "scenes" / "scene-plan-001.json"
        plan = json.loads(plan_path.read_text(encoding="utf-8"))
        plan["shots"][1]["asset_source"] = "motion_graphic"
        plan_path.write_text(json.dumps(plan), encoding="utf-8")
        package = self.prompt_package()
        (self.project / "flow" / "prompts-001.json").write_text(json.dumps(package), encoding="utf-8")
        with self.assertRaisesRegex(Phase2Error, "Non-generated shot"):
            FlowPromptService().validate(self.project, self.root)
        package["prompts"] = package["prompts"][:1]
        (self.project / "flow" / "prompts-001.json").write_text(json.dumps(package), encoding="utf-8")
        self.assertEqual(len(FlowPromptService().validate(self.project, self.root).prompts), 1)
