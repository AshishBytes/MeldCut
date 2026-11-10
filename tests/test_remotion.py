import hashlib
import json
import shutil
import subprocess
import tempfile
import unittest
import wave
from pathlib import Path
from uuid import uuid4

from ai_video_studio.assets.service import AssetService
from ai_video_studio.integrations.remotion import render, validate_output
from ai_video_studio.phase1.models import ScriptVersion
from ai_video_studio.phase4.service import AudioService
from ai_video_studio.projects.service import ProjectService


@unittest.skipUnless(shutil.which("npm") and shutil.which("ffmpeg"), "Remotion/FFmpeg are not installed")
class RemotionSyntheticRenderTests(unittest.TestCase):
    def test_manifest_scene_audio_and_pycaps_data_render_end_to_end(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory); root = base / "projects"
            project = ProjectService().initialize("remotion-demo", root)
            manifest = json.loads((project / "project.json").read_text())
            script = ScriptVersion.new(manifest["project_id"], "001", "Demo", "Demo", "First second."
                                       )
            approved = {**script.to_dict(), "workflow_status": "approved", "approval_status": "approved"}
            approved_path = project / "scripts" / "approved.json"
            approved_path.write_text(json.dumps(approved, indent=2) + "\n")
            shot_ids = ["shot-001", "shot-002"]
            plan = {"project_id": manifest["project_id"], "script_id": script.script_id, "script_version": "001",
                    "script_content_sha256": hashlib.sha256(approved_path.read_bytes()).hexdigest(),
                    "scene_plan_id": str(uuid4()), "version": "001", "created_at": script.created_at,
                    "timing_basis": "estimated_script", "estimated_total_duration": 2.0,
                    "narrative_sections": [{"scene_id": "scene-001", "order": 1, "title": "Demo",
                                             "narration_text": "First second.", "shot_ids": shot_ids,
                                             "boundary_reason": "test"}], "continuity_references": ["continuity-001"],
                    "approval_status": "approved", "shots": []}
            for index, (shot_id, text, transition) in enumerate(zip(shot_ids, ["First", "second."], ["cut", "fade"]), 1):
                plan["shots"].append({"shot_id": shot_id, "scene_id": "scene-001", "order": index,
                    "shot_type": "generated_video", "asset_source": "flow_generated", "narration_text": text,
                    "narration_reference": ["script-001"], "estimated_start_time": index - 1.0,
                    "estimated_end_time": float(index), "estimated_duration": 1.0, "timing_confidence": "medium",
                    "boundary_reason": "test", "importance_score": 8, "quality_tier": "B",
                    "visual_description": "test clip", "camera_framing": "wide", "camera_movement": "static",
                    "lighting": "soft", "environment": "studio", "continuity_ids": ["continuity-001"],
                    "transition": transition, "generation_status": "approved"})
            (project / "scenes" / "scene-plan-001.json").write_text(json.dumps(plan, indent=2))
            (project / "scenes" / "continuity.json").write_text(json.dumps({"entries": [{"continuity_id": "continuity-001", "entity_type": "subject", "description": "test"}]}))
            audio = base / "narration.wav"
            with wave.open(str(audio), "wb") as handle:
                handle.setnchannels(1); handle.setsampwidth(2); handle.setframerate(48000); handle.writeframes(b"\0" * 48000 * 2 * 2)
            audio_artifact = AudioService().import_manual(project, audio, root=root)
            assets = AssetService()
            for index, shot_id in enumerate(shot_ids, 1):
                source = base / f"clip-{index}.mp4"
                subprocess.run(["ffmpeg", "-y", "-f", "lavfi", "-i", f"color=c={'red' if index == 1 else 'blue'}:s=640x360:d=1", "-an", str(source)], check=True, capture_output=True)
                record = assets.register(project, source, shot_id=shot_id, root=root)
                assets.record_review(project, record.asset_id, "approved", root=root)
            captions = project / "captions" / "words.json"; captions.parent.mkdir(exist_ok=True)
            captions.write_text(json.dumps({"provider": "pycaps", "provider_version": "0.3.0", "audio_sha256": audio_artifact.sha256,
                                            "timestamp_provenance": "engine_verified", "words": [{"text": "First", "start_seconds": 0.0, "end_seconds": 0.9}, {"text": "second.", "start_seconds": 1.0, "end_seconds": 1.9}]}))
            output = project / "outputs" / "remotion.mp4"
            result = render(project, output, root=root)
            self.assertEqual(result["scene_count"], 2); self.assertEqual(result["word_count"], 2)
            props = json.loads((project / "remotion" / "inputs" / "render-props.json").read_text(encoding="utf-8"))
            self.assertEqual(props["words"][0]["startSeconds"], 0.0)
            self.assertEqual(props["words"][1]["endSeconds"], 1.9)
            validation = validate_output(output)
            self.assertTrue(validation["valid"], validation)
            self.assertAlmostEqual(validation["duration_seconds"], 2.0, delta=0.15)
