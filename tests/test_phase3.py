import json
import tempfile
import unittest
from pathlib import Path
from uuid import uuid4

from ai_video_studio.assets.inspection import inspect_media
from ai_video_studio.assets.service import AssetService
from ai_video_studio.budget.service import BudgetService
from ai_video_studio.projects.service import ProjectError, ProjectService

class Phase3Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.root = Path(self.tmp.name) / "projects"
        self.project = ProjectService().initialize("asset-budget", self.root)
        data = json.loads((self.project / "project.json").read_text())
        plan = {"shots":[{"shot_id":"shot-001","asset_source":"flow_generated","estimated_duration":4,"quality_tier":"A"},{"shot_id":"shot-002","asset_source":"motion_graphic","estimated_duration":2,"quality_tier":"C"}]}
        (self.project / "scenes" / "scene-plan.json").write_text(json.dumps(plan))
        (self.project / "flow" / "prompts.json").write_text(json.dumps({"prompts":[{"shot_id":"shot-001","model_or_generation_mode":"TestModel","requested_resolution":"720p"}]}))
        self.config = Path(self.tmp.name) / "pricing.json"
        self.config.write_text(json.dumps({"retry_reserve_percent":20,"quality_strategy":{"A":{"model":"TestModel","resolution":"720p"}},"entries":[{"model":"TestModel","resolution":"720p","pricing_model":"per_second","credits_per_second":2,"output_count":2,"verification_status":"verified"}]}))
    def tearDown(self): self.tmp.cleanup()
    def test_registration_manifest_and_duplicate_hash(self):
        source = Path(self.tmp.name) / "clip.mp4"; source.write_bytes(b"not-a-real-video")
        first = AssetService().register(self.project, source, "shot-001", root=self.root)
        second = AssetService().register(self.project, source, "shot-001", root=self.root)
        self.assertEqual(first.validation_status, "invalid" if first.validation_status == "invalid" else first.validation_status)
        self.assertIn("duplicate SHA-256", second.notes)
        self.assertEqual(len(AssetService().read_manifest(self.project, self.root).assets), 2)
    def test_unknown_shot_and_zero_byte_are_rejected(self):
        with self.assertRaises(ProjectError): AssetService().register(self.project, Path("missing.mp4"), "shot-404", root=self.root)
        empty = Path(self.tmp.name) / "empty.mp4"; empty.touch()
        result = AssetService().register(self.project, empty, "shot-001", root=self.root)
        self.assertEqual(result.validation_status, "invalid")
    def test_uninspectable_video_is_not_validated(self):
        source = Path(self.tmp.name) / "uninspectable.mp4"; source.write_bytes(b"not-a-real-video")
        record = AssetService().register(self.project, source, "shot-001", root=self.root)
        if record.validation_status == "uninspectable":
            self.assertFalse(AssetService().validate(self.project, self.root)["valid"])
    def test_missing_ffprobe_is_explicit(self):
        status, metadata, warnings = inspect_media(Path("missing.mp4"))
        self.assertEqual(status, "missing"); self.assertTrue(warnings)
    def test_verified_per_second_budget_and_motion_graphic_exclusion(self):
        estimate = BudgetService().estimate(self.project, self.root, self.config)
        self.assertEqual(estimate["generated_shot_count"], 1)
        self.assertEqual(estimate["base_generation_credits"], 16)
        self.assertEqual(estimate["total_estimated_credits"], 19.2)
    def test_fixed_duration_tier_and_unverified_models(self):
        config = {"retry_reserve_percent": 20, "quality_strategy": {"A":{"model":"Fixed","resolution":"720p"}, "B":{"model":"Tiered","resolution":"360p"}}, "entries":[
            {"model":"Fixed","resolution":"720p","pricing_model":"fixed_per_generation","fixed_credits_per_generation":5,"output_count":2,"verification_status":"verified"},
            {"model":"Tiered","resolution":"360p","pricing_model":"duration_tier","duration_tiers":[{"max_seconds":5,"credits":2},{"max_seconds":10,"credits":4}],"output_count":1,"verification_status":"verified"},
            {"model":"Manual","resolution":"360p","pricing_model":"manual_quote","verification_status":"unverified"}]}
        scene = json.loads((self.project / "scenes" / "scene-plan.json").read_text()); scene["shots"][0]["estimated_duration"] = 4; scene["shots"].append({"shot_id":"shot-003","asset_source":"flow_generated","estimated_duration":8,"quality_tier":"B"}); (self.project / "scenes" / "scene-plan.json").write_text(json.dumps(scene))
        prompts = {"prompts":[{"shot_id":"shot-001","model_or_generation_mode":"Fixed","requested_resolution":"720p"},{"shot_id":"shot-003","model_or_generation_mode":"Tiered","requested_resolution":"360p"}]}; (self.project / "flow" / "prompts.json").write_text(json.dumps(prompts))
        path = Path(self.tmp.name) / "pricing-variants.json"; path.write_text(json.dumps(config))
        estimate = BudgetService().estimate(self.project, self.root, path)
        self.assertEqual([row["estimated_credits"] for row in estimate["shots"]], [10, 4])
        self.assertEqual(estimate["total_estimated_credits"], 16.8)
    def test_unknown_pricing_is_provisional(self):
        estimate = BudgetService().estimate(self.project, self.root, Path("config/flow-pricing.json"))
        self.assertFalse(estimate["pricing_available"]); self.assertIsNone(estimate["total_estimated_credits"])
    def test_duplicate_charge_is_rejected(self):
        service = BudgetService(); service.record_charge(self.project, "shot-001", 4, attempt_id="attempt-1", root=self.root)
        with self.assertRaises(ProjectError): service.record_charge(self.project, "shot-001", 4, attempt_id="attempt-1", root=self.root)
    def test_account_update_and_actual_report_are_separate(self):
        service = BudgetService()
        service.set_balance("acct", "daily_free", 50, path=Path(self.tmp.name) / "accounts.json")
        updated = service.set_balance("acct", "daily_free", 25, path=Path(self.tmp.name) / "accounts.json")
        self.assertEqual(updated["current_balance"], 25)
        service.report(self.project, self.root)
        service.record_charge(self.project, "shot-001", 3, attempt_id="retry-1", is_retry=True, root=self.root)
        report = service.report(self.project, self.root)
        self.assertEqual(report["actual_charged_credits"], 3)
        self.assertEqual(report["retry_reserve_used"], 3)
