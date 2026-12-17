"""Plain-English system, media toolchain, GPU, AI provider, and disk diagnostics."""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from ai_video_studio.channels.registry import DEFAULT_CHANNELS_CONFIG, load_channels
from ai_video_studio.core.config import ConfigError
from ai_video_studio.integrations.remotion import pycaps_status, remotion_status
from ai_video_studio.phase5a.executables import MediaToolchain
from ai_video_studio.projects.service import ProjectError
from ai_video_studio.providers.config import DEFAULT_AI_PROVIDERS_CONFIG, load_ai_providers

MIN_FREE_DISK_GB = 10.0


@dataclass(frozen=True)
class DoctorCheck:
    """Single diagnostic check result."""

    name: str
    status: str  # "ok" | "warn" | "fail"
    summary: str
    fix: str = ""


@dataclass(frozen=True)
class DoctorReport:
    """Aggregated diagnostic report for the local environment."""

    overall: str  # "ok" | "warn" | "fail"
    checks: tuple[DoctorCheck, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "overall": self.overall,
            "checks": [asdict(item) for item in self.checks],
        }


def _check_python() -> DoctorCheck:
    ver = sys.version_info
    ok = (ver.major, ver.minor) >= (3, 11)
    label = f"{ver.major}.{ver.minor}.{ver.micro}"
    return DoctorCheck(
        name="python",
        status="ok" if ok else "fail",
        summary=f"Python {label}",
        fix="" if ok else "Install Python 3.11 or newer and recreate .venv.",
    )


def _check_media_tools() -> DoctorCheck:
    try:
        tools = MediaToolchain.discover()
        return DoctorCheck(
            name="ffmpeg",
            status="ok",
            summary=f"ffmpeg {tools.ffmpeg_version}, ffprobe {tools.ffprobe_version}",
        )
    except ProjectError as exc:
        return DoctorCheck(
            name="ffmpeg",
            status="fail",
            summary=str(exc),
            fix="Install FFmpeg/FFprobe on PATH or set AI_VIDEO_STUDIO_FFMPEG and AI_VIDEO_STUDIO_FFPROBE.",
        )


def _check_gpu() -> DoctorCheck:
    nvidia_smi = shutil.which("nvidia-smi")
    if not nvidia_smi:
        return DoctorCheck(
            name="gpu",
            status="warn",
            summary="No NVIDIA GPU detected (nvidia-smi not found); Whisper/FFmpeg will use CPU.",
            fix="Optional: install NVIDIA drivers + CUDA if you have an RTX GPU for faster transcription/encoding.",
        )
    try:
        proc = subprocess.run(
            [nvidia_smi, "--query-gpu=name,memory.total", "--format=csv,noheader"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            gpu_line = proc.stdout.strip().splitlines()[0].strip()
            return DoctorCheck(name="gpu", status="ok", summary=f"NVIDIA GPU: {gpu_line}")
    except (OSError, subprocess.SubprocessError):
        pass
    return DoctorCheck(
        name="gpu",
        status="warn",
        summary="nvidia-smi found but GPU query failed; CPU fallback will be used.",
        fix="Check NVIDIA driver status with `nvidia-smi`.",
    )


def _check_pycaps() -> DoctorCheck:
    info = pycaps_status()
    if info.get("available"):
        return DoctorCheck(name="pycaps", status="ok", summary=f"PyCaps ready ({info.get('python', 'unknown')})")
    return DoctorCheck(
        name="pycaps",
        status="warn",
        summary=str(info.get("error") or "Dedicated .pycaps-venv is not ready"),
        fix="Create .pycaps-venv with requirements-pycaps.txt for local word-level Whisper timings.",
    )


def _check_remotion() -> DoctorCheck:
    info = remotion_status()
    if info.get("available"):
        raw_ver = re.sub(r"\x1b\[[0-9;]*m", "", str(info.get("version", "installed")))
        first_line = raw_ver.splitlines()[0].strip() if raw_ver else "installed"
        match = re.search(r"On version:\s*([^\s]+)", raw_ver)
        ver_label = f"Remotion {match.group(1)}" if match else "Remotion ready"
        node_match = re.search(r"Node\.JS\s*=\s*([^\s,]+)", first_line)
        node_label = f" (Node {node_match.group(1)})" if node_match else ""
        return DoctorCheck(name="remotion", status="ok", summary=f"{ver_label}{node_label}")
    return DoctorCheck(
        name="remotion",
        status="warn",
        summary="Remotion dependencies or Node/npm not available; FFmpeg fallback remains usable.",
        fix="Install Node.js and run `npm install` in the repository root.",
    )


def _check_ai_providers(config_path: Path = DEFAULT_AI_PROVIDERS_CONFIG) -> DoctorCheck:
    try:
        registry = load_ai_providers(config_path)
    except ConfigError as exc:
        return DoctorCheck(
            name="ai_providers",
            status="fail",
            summary=str(exc),
            fix="Fix config/ai-providers.json syntax or schema.",
        )
    configured = [name for name, p in registry.providers.items() if p.enabled and p.is_configured()]
    missing = [name for name, p in registry.providers.items() if p.enabled and not p.is_configured()]
    if configured and not missing:
        return DoctorCheck(
            name="ai_providers",
            status="ok",
            summary=f"Enabled AI providers configured: {', '.join(configured)}",
        )
    if configured:
        return DoctorCheck(
            name="ai_providers",
            status="warn",
            summary=f"Configured: {', '.join(configured)}; missing keys/URLs for: {', '.join(missing)}",
            fix="Add missing keys to .env (e.g. GEMINI_API_KEY, ANTHROPIC_API_KEY) or disable unused providers.",
        )
    return DoctorCheck(
        name="ai_providers",
        status="warn",
        summary=f"No enabled AI providers have credentials configured ({', '.join(missing) or 'none enabled'}).",
        fix="Set GEMINI_API_KEY or ANTHROPIC_API_KEY in .env (or enable local Ollama).",
    )


def _check_channels(config_path: Path = DEFAULT_CHANNELS_CONFIG) -> DoctorCheck:
    try:
        registry = load_channels(config_path)
    except ConfigError as exc:
        return DoctorCheck(
            name="channels",
            status="fail",
            summary=str(exc),
            fix="Fix config/channels.json.",
        )
    enabled = registry.list_enabled()
    return DoctorCheck(
        name="channels",
        status="ok",
        summary=f"{len(registry.channels)} channel(s) configured ({len(enabled)} enabled)",
    )


def _check_disk(workspace_root: Path = Path(".")) -> DoctorCheck:
    usage = shutil.disk_usage(workspace_root.resolve())
    free_gb = usage.free / (1024 ** 3)
    ok = free_gb >= MIN_FREE_DISK_GB
    return DoctorCheck(
        name="disk",
        status="ok" if ok else "warn",
        summary=f"{free_gb:.1f} GB free on workspace drive",
        fix="" if ok else f"Free up disk space (at least {MIN_FREE_DISK_GB:.0f} GB recommended for raw clips and models).",
    )


def run_doctor(
    *,
    ai_providers_path: Path = DEFAULT_AI_PROVIDERS_CONFIG,
    channels_path: Path = DEFAULT_CHANNELS_CONFIG,
    workspace_root: Path = Path("."),
) -> DoctorReport:
    """Run all local environment and configuration diagnostics."""
    checks = (
        _check_python(),
        _check_media_tools(),
        _check_gpu(),
        _check_pycaps(),
        _check_remotion(),
        _check_ai_providers(ai_providers_path),
        _check_channels(channels_path),
        _check_disk(workspace_root),
    )
    statuses = {c.status for c in checks}
    overall = "fail" if "fail" in statuses else ("warn" if "warn" in statuses else "ok")
    return DoctorReport(overall=overall, checks=checks)


def format_doctor_report(report: DoctorReport) -> str:
    """Render a plain-English multi-line diagnostic summary."""
    lines = [f"Studio Doctor: {report.overall.upper()}"]
    for check in report.checks:
        tag = {"ok": "[OK]", "warn": "[WARN]", "fail": "[FAIL]"}.get(check.status, "[?]")
        lines.append(f"  {tag:<6} {check.name}: {check.summary}")
        if check.fix:
            lines.append(f"         Fix: {check.fix}")
    return "\n".join(lines)
