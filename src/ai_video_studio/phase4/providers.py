from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ai_video_studio.projects.service import ProjectError


@dataclass
class ProviderResult:
    provider: str
    status: str
    request_id: str | None = None
    metadata: dict[str, Any] | None = None
    error: str | None = None


class ManualAudioProvider:
    name = "manual"

    def import_file(self, source: Path) -> ProviderResult:
        if not source.is_file():
            raise ProjectError(f"Audio file does not exist: {source}")
        return ProviderResult(self.name, "imported", metadata={"source_filename": source.name})


class VoiceStudioProvider:
    name = "voicestudio_local_api"

    def __init__(self, base_url: str | None = None) -> None:
        self.base_url = base_url or os.environ.get("VOICESTUDIO_BASE_URL")

    def status(self) -> ProviderResult:
        if not self.base_url:
            return ProviderResult(self.name, "unconfigured", error="No VoiceStudio base URL is configured; endpoint contract is unavailable")
        return ProviderResult(self.name, "unsupported", metadata={"base_url_configured": True}, error="VoiceStudio API contract is not documented in this repository")

    def test_connection(self) -> ProviderResult:
        return self.status()
