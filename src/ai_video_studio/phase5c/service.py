from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from ai_video_studio.assets.inspection import sha256_file
from ai_video_studio.phase1.storage import ArtifactStorage
from ai_video_studio.phase5a.inspection import inspect_video
from ai_video_studio.phase5a.service import RenderService
from ai_video_studio.projects.service import ProjectError


class QualityAssuranceService:
    def __init__(self, storage: ArtifactStorage | None = None) -> None:
        self.storage = storage or ArtifactStorage()
        self.render = RenderService(self.storage)

    def _project(self, project: Path, root: Path) -> Path:
        path = self.storage.project_path(project, root)
        (path / "qa").mkdir(parents=True, exist_ok=True)
        return path

    def _manifest(self, path: Path, render_id: str) -> tuple[Path, dict]:
        file = path / "renders" / f"render-{render_id}.json"
        if not file.is_file():
            raise ProjectError(f"Unknown render: {render_id}")
        try:
            return file, json.loads(file.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise ProjectError(f"Invalid render manifest: {file}") from exc

    def inspect(self, project: Path, render_id: str, root: Path = Path("workspaces/projects")) -> dict:
        path = self._project(project, root); _, manifest = self._manifest(path, render_id)
        output = path / manifest.get("output_path", "")
        if not output.is_file():
            raise ProjectError(f"Rendered output is missing: {output}")
        metadata = inspect_video(output, self.render.toolchain())
        audio_signal = self._audio_signal(output)
        duration_delta = abs(float(metadata.get("duration_seconds") or 0) - float(metadata.get("audio_duration_seconds") or 0))
        checks = {"complete_status": manifest.get("status") == "complete", "file_size": output.stat().st_size > 0,
                  "resolution": metadata.get("width") == 1080 and metadata.get("height") == 1920,
                  "aspect_ratio": metadata.get("display_aspect_ratio") in {"9:16", None} or abs(metadata.get("width", 0) / metadata.get("height", 1) - 9 / 16) < .0001,
                  "frame_rate": self.render.validate_output(output)["checks"].get("frame_rate", False),
                  "video_codec": metadata.get("video_codec") == "h264", "pixel_format": metadata.get("pixel_format") == "yuv420p",
                  "audio_present": metadata.get("audio_stream_present") is True, "audio_codec": metadata.get("audio_codec") == "aac",
                  "audio_duration_consistent": duration_delta <= .15, "audio_not_silent": audio_signal["audible"],
                  "duration_positive": metadata.get("duration_seconds", 0) > 0}
        result = {"render_id": render_id, "valid": all(checks.values()), "checks": checks, "metadata": metadata,
                  "output_relative_path": manifest.get("output_path"), "output_sha256": sha256_file(output),
                  "subtitle_provenance": manifest.get("subtitle_provenance"), "audio_signal": audio_signal,
                  "manual_review_required": ["subtitle_visibility", "caption_placement", "glyph_rendering", "audio_quality", "semantic_sync", "scene_transitions", "black_frames"]}
        return result

    def _audio_signal(self, output: Path) -> dict:
        try:
            result = self.render.toolchain().run_ffmpeg(["-i", str(output), "-af", "volumedetect", "-f", "null", "-"])
            text = (result.stderr or "")
        except ProjectError as exc:
            return {"audible": False, "status": "unavailable", "error": str(exc)}
        match = re.search(r"mean_volume:\s*(-?\d+(?:\.\d+)?) dB", text)
        mean = float(match.group(1)) if match else None
        return {"audible": mean is not None and mean > -60.0, "mean_volume_db": mean, "status": "verified" if mean is not None else "unavailable"}

    def frames(self, project: Path, render_id: str, root: Path = Path("workspaces/projects")) -> dict:
        path = self._project(project, root); _, manifest = self._manifest(path, render_id)
        output = path / manifest.get("output_path", "")
        if not output.is_file(): raise ProjectError(f"Rendered output is missing: {output}")
        metadata = inspect_video(output, self.render.toolchain()); duration = float(metadata.get("duration_seconds") or 0)
        run_id = str(uuid4()); directory = path / "qa" / run_id; directory.mkdir(parents=True, exist_ok=False)
        times = sorted(set([0.0, max(0.0, duration / 2), max(0.0, duration - .1)])); frames = []
        for index, timestamp in enumerate(times, 1):
            target = directory / f"frame-{index:03d}.png"
            self.render.toolchain().run_ffmpeg(["-y", "-ss", f"{timestamp:.3f}", "-i", str(output), "-frames:v", "1", str(target)])
            frames.append({"path": str(target.relative_to(path)).replace("\\", "/"), "timestamp_seconds": timestamp, "sha256": sha256_file(target)})
        result = {"qa_run_id": run_id, "render_id": render_id, "created_at": datetime.now(timezone.utc).isoformat(), "frames": frames,
                  "manual_review_required": True, "checklist": ["Subtitle visibility", "Centering and safe areas", "English/Hindi glyphs", "Highlight appearance", "Readability", "Audio quality", "Narration sync", "Scene transitions", "Black frames/corruption"]}
        (directory / "frames.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
        return result

    def validate(self, project: Path, render_id: str, root: Path = Path("workspaces/projects")) -> dict:
        result = self.inspect(project, render_id, root)
        path = self._project(project, root); run_id = str(uuid4())
        payload = {"qa_run_id": run_id, "created_at": datetime.now(timezone.utc).isoformat(), **result}
        (path / "qa" / f"qa-{run_id}.json").write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        return payload

    def report(self, project: Path, render_id: str, root: Path = Path("workspaces/projects")) -> dict:
        result = self.validate(project, render_id, root)
        path = self._project(project, root); report_path = path / "reports" / f"qa-{result['qa_run_id']}.md"; report_path.parent.mkdir(exist_ok=True)
        lines = [f"# QA report: {render_id}", "", f"Automated checks: {'PASS' if result['valid'] else 'FAIL'}", "", "## Automated checks", ""]
        lines.extend(f"- `{key}`: {'PASS' if value else 'FAIL'}" for key, value in result["checks"].items())
        lines.extend(["", "## Manual review required", "", *[f"- [ ] {item}" for item in result["manual_review_required"]], ""])
        report_path.write_text("\n".join(lines), encoding="utf-8")
        result["report_relative_path"] = str(report_path.relative_to(path)).replace("\\", "/")
        return result
