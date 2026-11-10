"""Adapters for the separately installed PyCaps and Remotion toolchains."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any
from uuid import uuid4

from ai_video_studio.projects.service import ProjectError
from ai_video_studio.phase5a.service import RenderService
from ai_video_studio.phase5a.audio_mix import resolve_audio_mix
from ai_video_studio.assets.inspection import sha256_file


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[3]


def _project_path(project: Path, root: Path) -> Path:
    root = Path(root).resolve()
    path = Path(project)
    path = path if path.is_absolute() else root / path
    path = path.resolve()
    try:
        path.relative_to(root)
    except ValueError as exc:
        raise ProjectError(f"Project must be inside the workspace root: {root}") from exc
    if not (path / "project.json").is_file():
        raise ProjectError(f"Missing project manifest: {path / 'project.json'}")
    return path


def _apply_timeline_editor(project_path: Path, timeline: dict[str, Any]) -> dict[str, Any]:
    """Apply the latest validated web timeline order and supported transitions."""
    editor_dir = project_path / "timeline"
    edits = sorted(editor_dir.glob("edits-[0-9][0-9][0-9].json")) if editor_dir.is_dir() else []
    if not edits:
        return timeline
    try:
        edit = json.loads(edits[-1].read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ProjectError(f"Could not read saved timeline editor version: {exc}") from exc
    by_id = {shot["shot_id"]: shot for shot in timeline.get("shots", [])}
    order = edit.get("shot_order")
    transitions = edit.get("transitions", {})
    if not isinstance(order, list) or len(order) != len(by_id) or set(order) != set(by_id):
        raise ProjectError("Saved timeline editor version does not cover the current validated scene plan")
    if not isinstance(transitions, dict) or any(value not in {"cut", "fade"} for value in transitions.values()):
        raise ProjectError("Saved timeline editor version contains an unsupported transition")
    current = 0.0
    shots = []
    for shot_id in order:
        shot = dict(by_id[shot_id])
        duration = float(shot["end_seconds"]) - float(shot["start_seconds"])
        shot["start_seconds"] = current
        shot["end_seconds"] = current + duration
        shot["transition"] = transitions.get(shot_id, "cut")
        current += duration
        shots.append(shot)
    updated = dict(timeline)
    updated["shots"] = shots
    updated["timeline_editor_version"] = edit.get("version")
    return updated


def _pycaps_python() -> Path | None:
    candidate = _repo_root() / ".pycaps-venv" / "Scripts" / "python.exe"
    return candidate if candidate.is_file() else None


def pycaps_status() -> dict[str, Any]:
    python = _pycaps_python()
    result: dict[str, Any] = {"environment": str(python.parent.parent) if python else None, "available": False}
    if not python:
        result["error"] = "Dedicated .pycaps-venv is missing"
        return result
    probe = subprocess.run([str(python), "-c", "import pycaps; print(getattr(pycaps, '__version__', 'unknown'))"], capture_output=True, text=True)
    cli = python.parent / "pycaps.exe"
    result.update({"available": probe.returncode == 0 and cli.is_file(), "python": probe.stdout.strip(), "cli": str(cli), "cli_exists": cli.is_file()})
    if probe.returncode:
        result["error"] = probe.stderr.strip()
    return result


def remotion_status() -> dict[str, Any]:
    package = _repo_root() / "package.json"
    node = shutil.which("node")
    npm = shutil.which("npm") or shutil.which("npm.cmd")
    node_modules = _repo_root() / "node_modules" / "remotion"
    result: dict[str, Any] = {"package_json": str(package), "node": node, "npm": npm, "installed": node_modules.is_dir()}
    if npm and package.is_file():
        probe = subprocess.run([npm, "exec", "--", "remotion", "versions"], cwd=_repo_root(), capture_output=True, text=True)
        result["version"] = probe.stdout.strip() or probe.stderr.strip()
        result["available"] = probe.returncode == 0
    else:
        result["available"] = False
    return result


def generate_captions(audio: Path, destination: Path, model: str = "tiny", language: str | None = None) -> dict[str, Any]:
    python = _pycaps_python()
    if not python:
        raise ProjectError("PyCaps is not installed; create .pycaps-venv first")
    audio = Path(audio).resolve()
    destination = Path(destination).resolve()
    if not audio.is_file():
        raise ProjectError(f"Audio file does not exist: {audio}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    script = (
        "import json, sys; "
        "from pycaps.transcriber import FasterWhisperAudioTranscriber; "
        "doc=FasterWhisperAudioTranscriber(model_size=sys.argv[2], language=(sys.argv[3] or None), device='cpu', compute_type='int8').transcribe(sys.argv[1]); "
        "words=[{'text':w.text.strip(),'start_seconds':w.time.start,'end_seconds':w.time.end} for s in doc.segments for w in s.get_words() if w.text.strip()]; "
        "json.dump({'provider':'pycaps','words':words,'word_count':len(words)}, open(sys.argv[4],'w',encoding='utf-8'), indent=2); print(json.dumps({'word_count':len(words)}))"
    )
    run = subprocess.run([str(python), "-c", script, str(audio), model, language or "", str(destination)], capture_output=True, text=True)
    if run.returncode:
        raise ProjectError(f"PyCaps transcription failed: {run.stderr.strip()}")
    data = json.loads(destination.read_text(encoding="utf-8"))
    data.update({"audio": str(audio), "audio_sha256": sha256_file(audio), "model": model,
                 "provider_version": "pycaps", "timestamp_provenance": "engine_verified"})
    destination.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return data


def render(project: Path, destination: Path, title: str = "AI Video Studio", root: Path = Path("workspaces/projects"), caption_file: Path | None = None) -> dict[str, Any]:
    project_path = _project_path(project, root)
    npm = shutil.which("npm") or shutil.which("npm.cmd")
    if not npm:
        raise ProjectError("npm is not available on PATH")
    destination = Path(destination)
    if not destination.is_absolute():
        destination = project_path / destination
    destination = destination.resolve()
    if destination.exists():
        raise ProjectError(f"Refusing to overwrite Remotion output: {destination}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    if caption_file is None:
        candidates = list((project_path / "captions").glob("*.json"))
        caption_file = max(candidates, key=lambda item: (item.stat().st_mtime_ns, item.name)) if candidates else None
    project_path = _project_path(project, root)
    timeline = RenderService().timeline(project, root)
    timeline = _apply_timeline_editor(project_path, timeline)
    audio_artifact = RenderService().audio.show(project, timeline["audio_id"], root)
    audio_path = (project_path / audio_artifact.relative_path).resolve()
    audio_src = audio_artifact.relative_path.replace("\\", "/")
    words: list[dict[str, Any]] = []
    caption_provenance: dict[str, Any] | None = None
    if caption_file is not None:
        caption_path = Path(caption_file)
        if not caption_path.is_absolute():
            caption_path = project_path / caption_path
        if not caption_path.is_file():
            raise ProjectError(f"Caption data file does not exist: {caption_path}")
        raw = json.loads(caption_path.read_text(encoding="utf-8"))
        if raw.get("provider") != "pycaps" or raw.get("audio_sha256") != audio_artifact.sha256:
            raise ProjectError("Caption data must be PyCaps output bound to the current narration checksum")
        raw_words = raw.get("words", [])
        words = [{"text": word.get("text", ""),
                  "startSeconds": float(word.get("startSeconds", word.get("start_seconds", -1))),
                  "endSeconds": float(word.get("endSeconds", word.get("end_seconds", -1)))}
                 for word in raw_words if isinstance(word, dict) and word.get("text")]
        caption_provenance = {"provider": raw.get("provider"), "provider_version": raw.get("provider_version"),
                              "source": str(caption_path), "audio_sha256": raw.get("audio_sha256"),
                              "timestamp_provenance": raw.get("timestamp_provenance", "engine_verified")}
    if not words:
        raise ProjectError("No PyCaps word-timing JSON was found; generate captions before the Remotion render")
    mix_files = sorted((project_path / "timeline").glob("audio-mix-[0-9][0-9][0-9].json"))
    audio_tracks: list[dict[str, Any]] = []
    if mix_files:
        try:
            mix_data = json.loads(mix_files[-1].read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ProjectError(f"Could not read saved audio mix: {exc}") from exc
        audio_tracks = resolve_audio_mix(project_path, timeline, mix_data, root=root)
    scenes = []
    for item in timeline["shots"]:
        source = item["source"]
        media = (project_path / source["relative_path"]).resolve()
        if not media.is_file() or sha256_file(media) != source["sha256"]:
            raise ProjectError(f"Registered scene asset is missing or stale: {media}")
        scenes.append({"shotId": item["shot_id"], "src": source["relative_path"].replace("\\", "/"),
                       "startFrame": round(item["start_seconds"] * 24),
                       "endFrame": round(item["end_seconds"] * 24),
                       "transition": "fade" if item.get("transition") in {"fade", "crossfade"} else "cut"})
    style: dict[str, Any] = {}
    style_file = project_path / "remotion" / "caption-style.json"
    if style_file.is_file():
        style = json.loads(style_file.read_text(encoding="utf-8"))
    props_dir = project_path / "remotion" / "inputs"
    props_dir.mkdir(parents=True, exist_ok=True)
    base_props = props_dir / "render-props.json"
    props_file = base_props if not base_props.exists() else props_dir / f"render-props-{uuid4().hex[:8]}.json"
    duration_frames = max(1, round(float(timeline["actual_duration_seconds"]) * 24))
    props_file.write_text(json.dumps({"title": title, "words": words, "audioSrc": audio_src,
                                      "durationInFrames": duration_frames,
                                      "scenes": scenes, "captionProvenance": caption_provenance,
                                      "captionStyle": style, "audioTracks": audio_tracks}, indent=2) + "\n", encoding="utf-8")
    run = subprocess.run([npm, "exec", "--", "remotion", "render", "remotion/index.ts", "StudioVertical", str(destination), "--props", str(props_file), "--public-dir", str(project_path), "--frames", f"0-{duration_frames - 1}"], cwd=_repo_root(), capture_output=True, text=True)
    if run.returncode:
        raise ProjectError(f"Remotion render failed: {run.stderr.strip() or run.stdout.strip()}")
    return {"output": str(destination), "caption_file": str(caption_file) if caption_file else None, "word_count": len(words),
            "caption_provenance": caption_provenance, "audio": str(audio_path), "audio_sha256": audio_artifact.sha256,
            "scene_count": len(scenes), "duration_seconds": timeline["actual_duration_seconds"], "stdout": run.stdout[-2000:]}


def validate_output(path: Path) -> dict[str, Any]:
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        raise ProjectError("ffprobe is not available on PATH")
    path = Path(path).resolve()
    if not path.is_file():
        raise ProjectError(f"Remotion output does not exist: {path}")
    run = subprocess.run([ffprobe, "-v", "error", "-show_format", "-show_streams", "-of", "json", str(path)], capture_output=True, text=True)
    if run.returncode:
        raise ProjectError(f"ffprobe could not inspect Remotion output: {run.stderr.strip()}")
    metadata = json.loads(run.stdout)
    video = next((s for s in metadata.get("streams", []) if s.get("codec_type") == "video"), {})
    audio = next((s for s in metadata.get("streams", []) if s.get("codec_type") == "audio"), {})
    duration = float(metadata.get("format", {}).get("duration") or 0)
    result = {"valid": video.get("width") == 1080 and video.get("height") == 1920 and video.get("codec_name") == "h264" and video.get("r_frame_rate") == "24/1" and audio.get("codec_name") == "aac" and duration > 0, "path": str(path), "duration_seconds": duration, "video": {"codec": video.get("codec_name"), "width": video.get("width"), "height": video.get("height"), "frame_rate": video.get("r_frame_rate")}, "audio": {"codec": audio.get("codec_name"), "sample_rate": audio.get("sample_rate"), "channels": audio.get("channels")}, "metadata": metadata}
    return result
