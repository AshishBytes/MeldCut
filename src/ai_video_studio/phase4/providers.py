from __future__ import annotations

import json
import math
import os
import re
import time
import wave
from contextlib import ExitStack
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen
from uuid import uuid4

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
    default_base_url = "http://127.0.0.1:3900/v1"
    max_input_chars = 4096

    def __init__(self, base_url: str | None = None, config_path: Path | None = None) -> None:
        config_path = config_path or Path(__file__).resolve().parents[3] / "config" / "audio-providers.json"
        provider_config: dict[str, Any] = {}
        if config_path.is_file():
            try:
                config = json.loads(config_path.read_text(encoding="utf-8"))
                raw = config.get(self.name, {}) if isinstance(config, dict) else {}
                provider_config = raw if isinstance(raw, dict) else {}
            except (OSError, json.JSONDecodeError) as exc:
                raise ProjectError(f"Invalid VoiceStudio configuration: {config_path}") from exc
        environment_fields = {
            "base_url_env": "VOICESTUDIO_BASE_URL",
            "api_key_env": "VOICESTUDIO_API_KEY",
            "model_env": "VOICESTUDIO_MODEL",
            "voice_env": "VOICESTUDIO_VOICE",
            "speed_env": "VOICESTUDIO_SPEED",
            "guidance_scale_env": "VOICESTUDIO_GUIDANCE_SCALE",
        }
        for key, default in environment_fields.items():
            if not isinstance(provider_config.get(key, default), str):
                raise ProjectError(f"VoiceStudio configuration field {key} must be a string")
        if provider_config.get("response_format", "wav") != "wav":
            raise ProjectError("VoiceStudio output is currently fixed to WAV")
        if not isinstance(provider_config.get("enabled", True), bool):
            raise ProjectError("VoiceStudio enabled setting must be true or false")
        self.config = provider_config
        configured_url = provider_config.get("base_url")
        if configured_url is not None and not isinstance(configured_url, str):
            raise ProjectError("VoiceStudio base_url must be a string")
        self.base_url_env = provider_config.get("base_url_env", "VOICESTUDIO_BASE_URL")
        self.api_key_env = provider_config.get("api_key_env", "VOICESTUDIO_API_KEY")
        self.base_url = (
            base_url or os.environ.get(self.base_url_env) or configured_url or self.default_base_url
        ).rstrip("/")
        self.api_key = os.environ.get(self.api_key_env) or os.environ.get("OMNIVOICE_API_KEY")
        self.default_model = (
            os.environ.get(provider_config.get("model_env", "VOICESTUDIO_MODEL"))
            or provider_config.get("model", "omnivoice")
        )
        self.default_voice = (
            os.environ.get(provider_config.get("voice_env", "VOICESTUDIO_VOICE"))
            or provider_config.get("voice", "default")
        )
        if (not isinstance(self.default_model, str) or not self.default_model.strip()
                or not isinstance(self.default_voice, str) or not self.default_voice.strip()):
            raise ProjectError("VoiceStudio model and voice defaults must be non-empty strings")
        try:
            speed_setting = provider_config.get("speed", 1.0)
            speed_env = provider_config.get("speed_env", "VOICESTUDIO_SPEED")
            speed_setting = os.environ.get(speed_env, speed_setting)
            guidance_setting = provider_config.get("guidance_scale", 2.0)
            guidance_setting = os.environ.get(
                provider_config.get("guidance_scale_env", "VOICESTUDIO_GUIDANCE_SCALE"),
                guidance_setting,
            )
            self.default_speed = float(speed_setting)
            self.default_guidance_scale = float(guidance_setting)
            self.default_retries = int(provider_config.get("retries", 2))
            configured_max = int(provider_config.get("max_input_chars", self.max_input_chars))
        except (TypeError, ValueError) as exc:
            message = "VoiceStudio model defaults, speed, retries, and input limit must be valid values"
            raise ProjectError(message) from exc
        if (not 0.25 <= self.default_speed <= 4.0 or self.default_guidance_scale < 0
                or not math.isfinite(self.default_guidance_scale)
                or not 0 <= self.default_retries <= 10):
            raise ProjectError("VoiceStudio speed, guidance scale, or retry configuration is invalid")
        if not 1 <= configured_max <= self.max_input_chars:
            raise ProjectError(f"VoiceStudio max_input_chars must be between 1 and {self.max_input_chars}")
        self.max_input_chars = configured_max

    def status(self) -> ProviderResult:
        if not self.config.get("enabled", True):
            return ProviderResult(
                self.name,
                "disabled",
                error="VoiceStudio is disabled in config/audio-providers.json",
            )
        return ProviderResult(self.name, "configured", metadata={"api_key_configured": bool(self.api_key)})

    def test_connection(self) -> ProviderResult:
        if not self.config.get("enabled", True):
            return ProviderResult(
                self.name,
                "disabled",
                error="VoiceStudio is disabled in config/audio-providers.json",
            )
        health_url = self._health_url()
        try:
            headers = {"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}
            with urlopen(Request(health_url, headers=headers, method="GET"), timeout=3) as response:
                payload = json.loads(response.read().decode("utf-8"))
            if not isinstance(payload, dict) or payload.get("status") != "ok":
                return ProviderResult(
                    self.name,
                    "unavailable",
                    error="VoiceStudio health endpoint returned an unexpected response",
                )
            return ProviderResult(
                self.name,
                "available",
                metadata={"health": "ok", "version": payload.get("version")},
            )
        except (HTTPError, URLError, TimeoutError, OSError, json.JSONDecodeError):
            return ProviderResult(
                self.name,
                "unavailable",
                error="VoiceStudio local API did not answer its health check",
            )

    def synthesize(
        self,
        text: str,
        destination: Path,
        *,
        voice: str = "default",
        model: str = "omnivoice",
        speed: float = 1.0,
        guidance_scale: float | None = None,
        language: str | None = None,
        retries: int = 2,
    ) -> ProviderResult:
        if not self.config.get("enabled", True):
            raise ProjectError("VoiceStudio generation is disabled in config/audio-providers.json")
        if not text.strip():
            raise ProjectError("Approved narration is empty")
        if not 0.25 <= speed <= 4.0:
            raise ProjectError("VoiceStudio speed must be between 0.25 and 4.0")
        if guidance_scale is None:
            guidance_scale = self.default_guidance_scale
        if guidance_scale < 0 or not math.isfinite(guidance_scale):
            raise ProjectError("VoiceStudio guidance scale must be a finite, non-negative number")
        if retries < 0 or retries > 10:
            raise ProjectError("VoiceStudio retries must be between 0 and 10")
        chunks = split_narration(text, self.max_input_chars)
        destination.parent.mkdir(parents=True, exist_ok=True)
        if destination.exists():
            raise ProjectError(f"Refusing to overwrite generated audio: {destination}")

        work_dir = destination.parent / f".voicestudio-{uuid4().hex}"
        work_dir.mkdir()
        retry_count = 0
        try:
            chunk_paths: list[Path] = []
            for index, chunk in enumerate(chunks, start=1):
                chunk_path = work_dir / f"chunk-{index:04d}.wav"
                retry_count += self._request_chunk(
                    chunk, chunk_path, voice=voice, model=model, speed=speed,
                    guidance_scale=guidance_scale, language=language, retries=retries,
                )
                chunk_paths.append(chunk_path)
            if len(chunk_paths) == 1:
                chunk_paths[0].replace(destination)
            else:
                combine_wav_files(chunk_paths, destination)
            if not destination.is_file() or destination.stat().st_size == 0:
                raise ProjectError("VoiceStudio returned an empty audio file")
        except Exception:
            destination.unlink(missing_ok=True)
            raise
        finally:
            for item in work_dir.iterdir():
                item.unlink(missing_ok=True)
            work_dir.rmdir()
        return ProviderResult(
            self.name,
            "generated",
            metadata={
                "model": model,
                "voice": voice,
                "speed": speed,
                "guidance_scale": guidance_scale,
                "language": language,
                "response_format": "wav",
                "chunk_count": len(chunks),
                "retry_count": retry_count,
                "input_characters": len(" ".join(text.split())),
            },
        )

    def _request_chunk(
        self,
        text: str,
        destination: Path,
        *,
        voice: str,
        model: str,
        speed: float,
        guidance_scale: float,
        language: str | None,
        retries: int,
    ) -> int:
        self._validate_endpoint()
        endpoint = (
            f"{self.base_url}/audio/speech" if self.base_url.endswith("/v1")
            else f"{self.base_url}/v1/audio/speech"
        )
        body: dict[str, Any] = {
            "model": model,
            "voice": voice,
            "input": text,
            "response_format": "wav",
            "speed": speed,
            "guidance_scale": guidance_scale,
        }
        if language:
            body["language"] = language
        headers = {"Content-Type": "application/json", "Accept": "audio/wav"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        request = Request(endpoint, data=json.dumps(body).encode("utf-8"), headers=headers, method="POST")
        for attempt in range(retries + 1):
            try:
                with urlopen(request, timeout=300) as response:
                    content_type = response.headers.get("Content-Type", "").lower()
                    audio_bytes = response.read()
                if content_type.startswith("application/json") or not audio_bytes:
                    raise ProjectError("VoiceStudio did not return audio data")
                destination.write_bytes(audio_bytes)
                return attempt
            except HTTPError as exc:
                status_code = exc.code
                exc.close()
                if status_code not in {408, 425, 429, 500, 502, 503, 504} or attempt >= retries:
                    raise ProjectError(f"VoiceStudio speech request failed with HTTP {status_code}") from None
            except (URLError, TimeoutError, OSError) as exc:
                if attempt >= retries:
                    raise ProjectError(f"VoiceStudio speech request failed ({type(exc).__name__})") from None
            time.sleep(min(2 ** attempt, 8))
        raise ProjectError("VoiceStudio speech request failed after retries")

    def _health_url(self) -> str:
        parsed = urlparse(self.base_url)
        self._validate_endpoint(parsed)
        prefix = parsed.path.removesuffix("/v1").rstrip("/")
        return f"{parsed.scheme}://{parsed.netloc}{prefix}/health"

    def _validate_endpoint(self, parsed=None) -> None:
        parsed = parsed or urlparse(self.base_url)
        if (parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username
                or parsed.password or parsed.query or parsed.fragment):
            raise ProjectError(
                "VoiceStudio URL must be HTTP(S) without credentials, query, or fragment"
            )
        local_hosts = {"localhost", "127.0.0.1", "::1"}
        if parsed.hostname.lower() not in local_hosts and (parsed.scheme != "https" or not self.api_key):
            raise ProjectError("Remote VoiceStudio endpoints require HTTPS and VOICESTUDIO_API_KEY")


def split_narration(text: str, max_chars: int = VoiceStudioProvider.max_input_chars) -> list[str]:
    """Split normalized narration at sentence/word boundaries under the API text limit."""
    normalized = " ".join(text.split())
    if not normalized:
        raise ProjectError("Approved narration is empty")
    sentences = re.split(r"(?<=[.!?])\s+", normalized)
    chunks: list[str] = []
    current = ""
    for sentence in sentences:
        words = sentence.split()
        piece = ""
        for word in words:
            if len(word) > max_chars:
                raise ProjectError(
                    f"A narration token exceeds VoiceStudio's {max_chars}-character input limit"
                )
            candidate = f"{piece} {word}".strip()
            if len(candidate) > max_chars:
                if piece:
                    if current and len(current) + 1 + len(piece) <= max_chars:
                        current = f"{current} {piece}"
                    elif piece:
                        if current:
                            chunks.append(current)
                        current = piece
                piece = word
            else:
                piece = candidate
        if piece:
            candidate = f"{current} {piece}".strip()
            if len(candidate) <= max_chars:
                current = candidate
            else:
                if current:
                    chunks.append(current)
                current = piece
    if current:
        chunks.append(current)
    if any(len(chunk) > max_chars for chunk in chunks):
        raise ProjectError("Could not split narration within the VoiceStudio input limit")
    return chunks


def combine_wav_files(sources: list[Path], destination: Path) -> None:
    """Combine PCM WAV chunks; reject incompatible output instead of corrupting it."""
    try:
        with ExitStack() as stack:
            readers = [stack.enter_context(wave.open(str(path), "rb")) for path in sources]
            params = readers[0].getparams()
            if params.comptype != "NONE":
                raise ProjectError("VoiceStudio returned a compressed WAV that cannot be safely combined")
            incompatible = any(
                reader.getparams()[:3] != params[:3] or reader.getcomptype() != "NONE"
                for reader in readers[1:]
            )
            if incompatible:
                raise ProjectError("VoiceStudio returned WAV chunks with incompatible audio formats")
            with wave.open(str(destination), "wb") as writer:
                writer.setparams(params)
                silence = b"\0" * int(params.framerate * params.nchannels * params.sampwidth * 0.18)
                for index, reader in enumerate(readers):
                    writer.writeframes(reader.readframes(reader.getnframes()))
                    if index < len(readers) - 1:
                        writer.writeframes(silence)
    except (wave.Error, EOFError, OSError) as exc:
        destination.unlink(missing_ok=True)
        raise ProjectError(f"Could not combine VoiceStudio WAV chunks: {exc}") from exc
