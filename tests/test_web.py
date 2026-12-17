"""Regression coverage for the local browser application's safety and project integration."""

from __future__ import annotations

import json
import hashlib
import io
import tempfile
import time
import unittest
import wave
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

from fastapi.testclient import TestClient

from ai_video_studio.phase1.models import ScriptVersion
from ai_video_studio.assets.models import AssetManifest, AssetRecord
from ai_video_studio.web.app import DEFAULT_PROJECTS_ROOT, create_app
from ai_video_studio.web.jobs import JobManager


class WebProjectApiTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.projects_root = Path(self.temporary.name) / "projects"
        self.app = create_app(self.projects_root)
        self.client = TestClient(self.app)

    def tearDown(self) -> None:
        self.app.state.jobs.close(wait=True)
        self.client.close()
        self.temporary.cleanup()

    def test_create_rename_and_archive_project_through_api(self) -> None:
        created = self.client.post("/api/projects", json={
            "slug": "web-sample", "name": "Web Sample", "template": "vertical_explainer",
        })
        self.assertEqual(created.status_code, 201)
        project_id = created.json()["project_id"]

        renamed = self.client.patch("/api/projects/web-sample", json={
            "slug": "web-sample-renamed", "name": "Renamed Sample",
        })
        self.assertEqual(renamed.status_code, 200)
        detail = self.client.get("/api/projects/web-sample-renamed")
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(detail.json()["manifest"]["project_id"], project_id)
        self.assertEqual(detail.json()["manifest"]["name"], "Renamed Sample")

        archived = self.client.post("/api/projects/web-sample-renamed/archive")
        self.assertEqual(archived.status_code, 200)
        self.assertEqual(archived.json()["status"], "archived")

    def test_caption_presets_are_shared_validated_and_editable(self) -> None:
        created = self.client.post("/api/presets/captions", json={"name": "Readable", "style": {}})
        self.assertEqual(created.status_code, 201, created.text)
        preset = created.json()
        self.assertEqual(preset["style"]["fontSize"], 64)
        self.assertEqual(self.client.get("/api/presets/captions").json()["presets"], [preset])

        duplicate = self.client.post("/api/presets/captions", json={"name": "readable", "style": {}})
        self.assertEqual(duplicate.status_code, 409)

        changed = self.client.put(f"/api/presets/captions/{preset['preset_id']}", json={
            "name": "Readable Bold", "style": {"fontSize": 72, "highlightColor": "#ffcc00"},
        })
        self.assertEqual(changed.status_code, 200, changed.text)
        self.assertEqual(changed.json()["style"]["fontSize"], 72)
        self.assertEqual(changed.json()["style"]["highlightColor"], "#ffcc00")

        missing = self.client.put("/api/presets/captions/missing", json={"name": "Missing", "style": {}})
        self.assertEqual(missing.status_code, 404)
        invalid = self.client.post("/api/presets/captions", json={"name": "Invalid", "style": {"fontSize": 10}})
        self.assertEqual(invalid.status_code, 422)

    def test_editor_autosave_is_separate_from_versioned_script_artifacts(self) -> None:
        created = self.client.post("/api/projects", json={
            "slug": "script-buffer", "name": "Script Buffer", "template": "blank",
        })
        self.assertEqual(created.status_code, 201)
        buffer = {
            "title": "A local script", "topic": "How signals work", "narration_text": "First line.",
            "language": "en", "audience": "general audience", "tone": "clear", "hook": "A hook.",
        }
        saved = self.client.put("/api/projects/script-buffer/scripts/editor-buffer", json=buffer)
        self.assertEqual(saved.status_code, 200)
        project = self.projects_root / "script-buffer"
        self.assertFalse((project / "scripts" / "draft-001.json").exists())
        self.assertEqual(self.client.get("/api/projects/script-buffer/scripts/editor-buffer").json()["narration_text"], "First line.")

        version = self.client.post("/api/projects/script-buffer/scripts/save")
        self.assertEqual(version.status_code, 201)
        self.assertEqual(version.json()["version"], "001")
        self.assertTrue((project / "scripts" / "draft-001.json").is_file())
        reopened = self.client.get("/api/projects/script-buffer/scripts/editor-buffer")
        self.assertEqual(reopened.status_code, 200)
        resaved = self.client.put("/api/projects/script-buffer/scripts/editor-buffer", json=reopened.json())
        self.assertEqual(resaved.status_code, 200, resaved.text)

    def test_browser_source_entry_and_claim_fact_check_preserve_immutable_versions(self) -> None:
        created = self.client.post("/api/projects", json={
            "slug": "fact-check-web", "name": "Fact Check Web", "template": "blank",
        })
        self.assertEqual(created.status_code, 201, created.text)
        project = self.projects_root / "fact-check-web"
        buffer = {
            "title": "A sourced script", "topic": "Signal speed", "narration_text": "Radio signals travel at the speed of light.",
            "language": "en", "audience": "general audience", "tone": "clear", "hook": "",
        }
        self.assertEqual(self.client.put("/api/projects/fact-check-web/scripts/editor-buffer", json=buffer).status_code, 200)
        first_version = self.client.post("/api/projects/fact-check-web/scripts/save")
        self.assertEqual(first_version.status_code, 201, first_version.text)
        original_bytes = (project / "scripts" / "draft-001.json").read_bytes()

        source_response = self.client.post("/api/projects/fact-check-web/research/sources", json={
            "title": "NASA Radio Waves", "publisher": "NASA", "url": "https://www.nasa.gov/",
            "source_type": "web", "relevant_findings": ["Radio waves travel at the speed of light."],
        })
        self.assertEqual(source_response.status_code, 201, source_response.text)
        source_id = source_response.json()["source_id"]
        report = self.client.post("/api/projects/fact-check-web/scripts/001/fact-check/manual", json={
            "claims": [
                {"statement": "Radio signals travel at the speed of light.", "status": "verified",
                 "evidence_source_ids": [source_id], "notes": "The cited source supports this claim."},
                {"statement": "This claim contains a useful simplification.", "status": "partially_verified",
                 "evidence_source_ids": [source_id], "notes": "The source supports the core idea with qualifications."},
            ],
        })
        self.assertEqual(report.status_code, 201, report.text)
        self.assertEqual(report.json()["version"], "002")
        self.assertEqual(report.json()["overall_status"], "fact_check_complete")
        self.assertEqual((project / "scripts" / "draft-001.json").read_bytes(), original_bytes)
        checked = json.loads((project / "scripts" / "draft-002.json").read_text(encoding="utf-8"))
        self.assertEqual(checked["fact_check_status"], "fact_check_complete")
        self.assertEqual(self.client.get("/api/projects/fact-check-web/scripts/002/fact-check").json()["overall_status"], "fact_check_complete")
        approved = self.client.post("/api/projects/fact-check-web/scripts/002/approve")
        self.assertEqual(approved.status_code, 200, approved.text)
        self.assertTrue((project / "scripts" / "approved.json").is_file())

    def test_manual_fact_check_rejects_unknown_evidence_without_writing_a_version(self) -> None:
        self.client.post("/api/projects", json={"slug": "fact-check-invalid", "name": "Fact Check", "template": "blank"})
        buffer = {"title": "Claim", "topic": "Topic", "narration_text": "Claim text.", "language": "en", "audience": "general", "tone": "clear", "hook": ""}
        self.client.put("/api/projects/fact-check-invalid/scripts/editor-buffer", json=buffer)
        self.client.post("/api/projects/fact-check-invalid/scripts/save")
        response = self.client.post("/api/projects/fact-check-invalid/scripts/001/fact-check/manual", json={
            "claims": [{"statement": "Claim text.", "status": "verified", "evidence_source_ids": ["missing-source"]}],
        })
        self.assertEqual(response.status_code, 422)
        self.assertFalse((self.projects_root / "fact-check-invalid" / "scripts" / "draft-002.json").exists())

    def test_project_slug_cannot_escape_workspace_root(self) -> None:
        response = self.client.get("/api/projects/%2e%2e")
        self.assertIn(response.status_code, {400, 404})

    def test_audio_mix_api_writes_immutable_versions_and_requires_review(self) -> None:
        created = self.client.post("/api/projects", json={
            "slug": "audio-mix-api", "name": "Audio Mix API", "template": "blank",
        })
        self.assertEqual(created.status_code, 201, created.text)
        project = self.projects_root / "audio-mix-api"
        media = project / "assets" / "audio" / "music.wav"
        media.parent.mkdir(parents=True, exist_ok=True)
        payload = b"registered audio test fixture"
        media.write_bytes(payload)
        asset = AssetRecord(
            asset_id=str(uuid4()), project_id=created.json()["project_id"], shot_id=None,
            scene_id=None, asset_type="music", original_filename="music.wav", stored_filename="music.wav",
            relative_path="assets/audio/music.wav", file_size=len(payload), sha256=hashlib.sha256(payload).hexdigest(),
            mime_type="audio/wav", extension=".wav", registered_at="2026-01-01T00:00:00+00:00",
            asset_source="manual_upload", validation_status="valid", review_status="approved",
            metadata={"duration": 4.0, "streams": [{"codec_type": "audio", "codec_name": "pcm_s16le"}]},
        )
        services = self.app.state.services
        services.renderer.timeline = lambda *_args: {"audio_id": "narration-v1", "actual_duration_seconds": 10.0, "shots": []}
        services.assets.read_manifest = lambda *_args: AssetManifest(assets=[asset])
        body = {"tracks": [{
            "track_id": "music-bed", "asset_id": asset.asset_id, "asset_type": "music",
            "start_seconds": 1, "source_start_seconds": 0, "source_end_seconds": 4,
            "volume": 0.25, "fade_in_seconds": 0.5, "fade_out_seconds": 0.5,
            "loop": True, "muted": False,
        }]}
        first = self.client.post("/api/projects/audio-mix-api/audio/mix", json=body)
        self.assertEqual(first.status_code, 201, first.text)
        self.assertEqual(first.json()["version"], "001")
        second = self.client.post("/api/projects/audio-mix-api/audio/mix", json=body)
        self.assertEqual(second.status_code, 201, second.text)
        self.assertEqual(second.json()["version"], "002")
        self.assertTrue((project / "timeline" / "audio-mix-001.json").is_file())
        self.assertTrue((project / "timeline" / "audio-mix-002.json").is_file())
        current = self.client.get("/api/projects/audio-mix-api/audio/mix")
        self.assertEqual(current.status_code, 200, current.text)
        resolved = current.json()["resolved_tracks"][0]
        self.assertEqual(resolved["startFrame"], 24)
        self.assertEqual(resolved["durationInFrames"], 216)
        self.assertEqual(resolved["sourceDurationInFrames"], 96)
        self.assertEqual(resolved["fadeInFrames"], 12)

        asset.review_status = "unreviewed"
        blocked = self.client.post("/api/projects/audio-mix-api/audio/mix", json=body)
        self.assertEqual(blocked.status_code, 422)
        self.assertIn("reviewed and approved", blocked.text)
        self.assertFalse((project / "timeline" / "audio-mix-003.json").exists())

    def test_audio_asset_upload_keeps_a_safe_original_filename(self) -> None:
        created = self.client.post("/api/projects", json={
            "slug": "audio-upload", "name": "Audio Upload", "template": "blank",
        })
        self.assertEqual(created.status_code, 201, created.text)
        fixture = io.BytesIO()
        with wave.open(fixture, "wb") as handle:
            handle.setnchannels(1); handle.setsampwidth(2); handle.setframerate(8000); handle.writeframes(b"\0\0" * 800)
        response = self.client.post(
            "/api/projects/audio-upload/assets",
            data={"asset_type": "music", "asset_source": "manual_upload"},
            files={"file": (r"..\private folder\background bed.wav", fixture.getvalue(), "audio/wav")},
        )
        self.assertEqual(response.status_code, 201, response.text)
        self.assertEqual(response.json()["original_filename"], "background_bed.wav")
        self.assertTrue(response.json()["relative_path"].startswith("assets/audio/"))

    def test_caption_timing_edits_are_checksum_bound_and_immutable(self) -> None:
        created = self.client.post("/api/projects", json={
            "slug": "caption-edit", "name": "Caption Edit", "template": "blank",
        })
        self.assertEqual(created.status_code, 201, created.text)
        project = self.projects_root / "caption-edit"
        media = project / "audio" / "narration.wav"
        media.parent.mkdir(parents=True, exist_ok=True)
        payload = b"verified narration checksum fixture"
        media.write_bytes(payload)
        audio = SimpleNamespace(
            audio_id=str(uuid4()), sha256=hashlib.sha256(payload).hexdigest(),
            relative_path="audio/narration.wav", technical_metadata={"duration_seconds": 3.0},
        )
        services = self.app.state.services
        services.audio.show = lambda _project, audio_id, _root: audio if audio_id == audio.audio_id else None
        services.audio.list = lambda *_args: [audio]
        source = {
            "provider": "pycaps", "provider_version": "0.3.0", "audio_sha256": audio.sha256,
            "timestamp_provenance": "engine_verified", "word_count": 2,
            "words": [{"text": "Signal", "start_seconds": 0.0, "end_seconds": 0.4},
                      {"text": "speed", "start_seconds": 0.5, "end_seconds": 1.0}],
        }
        captions = project / "captions"; captions.mkdir(parents=True, exist_ok=True)
        source_path = captions / "words-web-001.json"
        source_path.write_text(json.dumps(source), encoding="utf-8")
        source_bytes = source_path.read_bytes()

        loaded = self.client.get(f"/api/projects/caption-edit/captions/timing/{source_path.name}")
        self.assertEqual(loaded.status_code, 200, loaded.text)
        self.assertEqual(loaded.json()["audio_id"], audio.audio_id)
        edited = self.client.put(f"/api/projects/caption-edit/captions/timing/{source_path.name}", json={
            "audio_id": audio.audio_id,
            "words": [{"text": "Radio", "start_seconds": 0.1, "end_seconds": 0.45},
                      {"text": "speed", "start_seconds": 0.55, "end_seconds": 1.05}],
        })
        self.assertEqual(edited.status_code, 201, edited.text)
        self.assertEqual(edited.json()["filename"], "words-edit-001.json")
        self.assertEqual(edited.json()["timestamp_provenance"], "manual_review_of_asr")
        edited_data = json.loads((captions / edited.json()["filename"]).read_text(encoding="utf-8"))
        self.assertEqual(edited_data["words"][0]["text"], "Radio")
        self.assertEqual(edited_data["audio_sha256"], audio.sha256)
        self.assertEqual(source_path.read_bytes(), source_bytes)

        rejected = self.client.put(f"/api/projects/caption-edit/captions/timing/{source_path.name}", json={
            "audio_id": audio.audio_id,
            "words": [{"text": "First", "start_seconds": 0.0, "end_seconds": 0.8},
                      {"text": "Overlap", "start_seconds": 0.7, "end_seconds": 1.0}],
        })
        self.assertEqual(rejected.status_code, 422)
        self.assertFalse((captions / "words-edit-002.json").exists())

    def test_scene_plan_and_prompt_package_can_be_created_through_the_web_api(self) -> None:
        created = self.client.post("/api/projects", json={
            "slug": "scene-api", "name": "Scene API", "template": "blank",
        })
        self.assertEqual(created.status_code, 201, created.text)
        project = self.projects_root / "scene-api"
        project_id = created.json()["project_id"]
        script = ScriptVersion.new(project_id, "001", "Signal demo", "Signal", "First sentence. Second sentence.")
        approved = ScriptVersion(**{
            **script.__dict__, "fact_check_status": "fact_check_complete",
            "workflow_status": "approved", "approval_status": "approved",
        })
        (project / "scripts" / "approved.json").write_text(json.dumps(approved.to_dict()), encoding="utf-8")
        request = {
            "style_notes": "Clear scientific explainer visuals with a consistent cool-blue palette.",
            "shots": [
                {"scene_title": "Signal", "narration_text": "First sentence.",
                 "visual_description": "A clear image that represents the first sentence.",
                 "camera_framing": "Vertical medium shot", "camera_movement": "Slow push in",
                 "lighting": "Soft daylight", "environment": "A clean science studio", "importance_score": 7},
                {"scene_title": "Signal", "narration_text": "Second sentence.",
                 "visual_description": "A clear image that represents the second sentence.",
                 "camera_framing": "Vertical close-up", "camera_movement": "Steady camera",
                 "lighting": "Soft daylight", "environment": "A clean science studio", "importance_score": 6},
            ],
        }
        plan = self.client.post("/api/projects/scene-api/scenes", json=request)
        self.assertEqual(plan.status_code, 201, plan.text)
        self.assertEqual(plan.json()["shot_count"], 2)
        self.assertTrue((project / "scenes" / "scene-plan-001.json").is_file())
        invalid = json.loads(json.dumps(request))
        invalid["shots"][1]["narration_text"] = "A sentence that does not belong to the script."
        rejected = self.client.post("/api/projects/scene-api/scenes", json=invalid)
        self.assertEqual(rejected.status_code, 422)
        self.assertFalse((project / "scenes" / "scene-plan-002.json").exists())
        package = self.client.post("/api/projects/scene-api/flow/prompts/generate")
        self.assertEqual(package.status_code, 201, package.text)
        self.assertEqual(package.json()["prompt_count"], 2)
        self.assertEqual(len(self.client.get("/api/projects/scene-api/flow").json()["package"]["prompts"]), 2)


@unittest.skipUnless(
    (DEFAULT_PROJECTS_ROOT / "how-does-gps-work" / "project.json").is_file(),
    "Local how-does-gps-work workspace not present",
)
class WebGpsProjectTests(unittest.TestCase):
    def test_existing_gps_project_loads_without_rewriting_authoritative_artifacts(self) -> None:
        project = DEFAULT_PROJECTS_ROOT / "how-does-gps-work"
        paths = [
            project / "project.json",
            project / "scripts" / "approved.json",
            project / "assets" / "manifest.json",
            project / "audio" / "manifest.json",
            project / "scenes" / "scene-plan-001.json",
            project / "scenes" / "continuity.json",
            project / "flow" / "prompts-001.json",
            project / "flow" / "generation-log.json",
            project / "captions" / "words.json",
            project / "remotion" / "inputs" / "render-props.json",
            project / "reports" / "workflow-state.json",
        ]
        before = {path: path.read_bytes() for path in paths}
        app = create_app(DEFAULT_PROJECTS_ROOT)
        client = TestClient(app)
        try:
            response = client.get("/api/projects/how-does-gps-work")
            self.assertEqual(response.status_code, 200, response.text)
            data = response.json()
            self.assertEqual(data["manifest"]["project_id"], "76da6efa-91f0-4ebc-9ce6-22a59ec2c221")
            self.assertEqual(data["latest_script"]["version"], "002")
            self.assertEqual(data["audio_count"], 1)
            self.assertEqual(data["scene_count"], 9)
            self.assertEqual(data["asset_count"], 10)
            self.assertEqual(data["production_status"], "rendered")
            self.assertEqual(data["workflow"]["current_stage"], "validation")
            stages = {item["stage_id"]: item for item in data["workflow"]["stages"]}
            self.assertEqual(stages["render"]["status"], "complete")
            self.assertEqual(stages["validation"]["status"], "pending")
            self.assertIn("remotion-final-002.mp4", {item["filename"] for item in data["outputs"]})
            output = next(item for item in data["outputs"] if item["filename"] == "remotion-final-002.mp4")
            self.assertTrue(output["validation"]["valid"])
            project_list = client.get("/api/projects").json()
            gps = next(item for item in project_list if item["slug"] == "how-does-gps-work")
            self.assertEqual(gps["production_status"], "rendered")
            self.assertEqual(gps["latest_output"], "remotion-final-002.mp4")
            for endpoint in ("assets", "flow", "captions", "timeline"):
                response = client.get(f"/api/projects/how-does-gps-work/{endpoint}")
                self.assertEqual(response.status_code, 200, response.text)
        finally:
            app.state.jobs.close(wait=True)
            client.close()
        self.assertEqual(before, {path: path.read_bytes() for path in paths})


class PersistentWebJobTests(unittest.TestCase):
    def test_job_history_survives_manager_restart(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            database = Path(temporary) / "jobs.sqlite3"
            manager = JobManager(database)
            job = manager.submit("sample", "unit.quick", lambda _job, _progress: {"value": 7})
            deadline = time.monotonic() + 3
            while time.monotonic() < deadline:
                job = manager.get(job["job_id"])
                if job and job["status"] in {"complete", "failed"}:
                    break
                time.sleep(0.01)
            self.assertEqual(job["status"], "complete")
            self.assertEqual(job["result"], {"value": 7})
            manager.close(wait=True)

            recovered = JobManager(database)
            try:
                stored = recovered.get(job["job_id"])
                self.assertEqual(stored["status"], "complete")
                self.assertEqual(stored["result"], {"value": 7})
            finally:
                recovered.close(wait=True)


if __name__ == "__main__":
    unittest.main()
