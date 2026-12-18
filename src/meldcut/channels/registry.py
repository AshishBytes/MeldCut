"""Multi-channel configuration registry with atomic persistence."""

from __future__ import annotations

import json
import os
import re
import tempfile
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from meldcut.core.config import ConfigError, load_json_config

DEFAULT_CHANNELS_CONFIG = Path("config/channels.json")
CHANNEL_ID_PATTERN = re.compile(r"^[a-z0-9][a-z0-9_-]{0,47}$")
SUPPORTED_PLATFORMS = ("youtube_shorts", "youtube_long", "instagram_reels", "x")
ALLOWED_PRIVACY_MODES = ("private", "unlisted", "draft")
ALLOWED_AUTOPILOT_MODES = ("manual", "review_gated", "scheduled_autopilot")


@dataclass(frozen=True)
class FacecamCrop:
    """OBS/source pixel coordinates for cropping the creator facecam."""

    x: int
    y: int
    width: int
    height: int

    def __post_init__(self) -> None:
        if self.x < 0 or self.y < 0 or self.width <= 0 or self.height <= 0:
            raise ConfigError("FacecamCrop x/y must be >= 0 and width/height must be > 0.")


@dataclass(frozen=True)
class UploadPolicy:
    """Safety and rate-limit rules for automated uploads on a channel."""

    privacy: str = "private"
    min_score: float = 6.0
    max_daily_uploads: int = 70
    bandwidth_cap_mbps: float = 6.0
    require_human_review: bool = True
    autopilot_mode: str = "review_gated"
    min_spacing_minutes: int = 120

    def __post_init__(self) -> None:
        if self.privacy not in ALLOWED_PRIVACY_MODES:
            raise ConfigError(f"UploadPolicy privacy must be one of {ALLOWED_PRIVACY_MODES}, got '{self.privacy}'.")
        if not (0.0 <= self.min_score <= 10.0):
            raise ConfigError("UploadPolicy min_score must be between 0 and 10.")
        if self.max_daily_uploads < 1:
            raise ConfigError("UploadPolicy max_daily_uploads must be >= 1.")
        if self.bandwidth_cap_mbps <= 0:
            raise ConfigError("UploadPolicy bandwidth_cap_mbps must be > 0.")
        if self.autopilot_mode not in ALLOWED_AUTOPILOT_MODES:
            raise ConfigError(
                f"UploadPolicy autopilot_mode must be one of {ALLOWED_AUTOPILOT_MODES}, got '{self.autopilot_mode}'."
            )
        if self.min_spacing_minutes < 0:
            raise ConfigError("UploadPolicy min_spacing_minutes must be >= 0.")


@dataclass(frozen=True)
class ChannelProfile:
    """Configuration for a single target channel/brand across platforms."""

    channel_id: str
    name: str
    handle: str
    language: str = "English"
    caption_language: str = "English"
    style_rules_path: str = ""
    caption_preset: str = "default"
    facecam_crop: FacecamCrop | None = None
    target_platforms: tuple[str, ...] = ("youtube_shorts",)
    upload_policy: UploadPolicy = UploadPolicy()
    enabled: bool = True

    def __post_init__(self) -> None:
        if not CHANNEL_ID_PATTERN.match(self.channel_id):
            raise ConfigError(
                f"Invalid channel_id '{self.channel_id}'. Use 1-48 lowercase letters, digits, '-' or '_'."
            )
        if not self.name.strip():
            raise ConfigError(f"Channel '{self.channel_id}' must have a non-empty name.")
        if not self.target_platforms:
            raise ConfigError(f"Channel '{self.channel_id}' must target at least one platform.")
        invalid = [p for p in self.target_platforms if p not in SUPPORTED_PLATFORMS]
        if invalid:
            raise ConfigError(
                f"Channel '{self.channel_id}' has unsupported platforms {invalid}. Supported: {SUPPORTED_PLATFORMS}."
            )


@dataclass(frozen=True)
class ChannelRegistry:
    """Collection of configured channels."""

    schema_version: int
    channels: dict[str, ChannelProfile]

    def get(self, channel_id: str) -> ChannelProfile:
        channel = self.channels.get(channel_id)
        if channel is None:
            raise ConfigError(f"Unknown channel '{channel_id}'.")
        return channel

    def list_enabled(self) -> list[ChannelProfile]:
        return [ch for ch in self.channels.values() if ch.enabled]


def _parse_channel(raw: Any) -> ChannelProfile:
    if not isinstance(raw, dict):
        raise ConfigError("Each channel entry must be a JSON object.")
    raw_crop = raw.get("facecam_crop")
    crop: FacecamCrop | None = None
    if raw_crop is not None:
        if not isinstance(raw_crop, dict):
            raise ConfigError("facecam_crop must be an object or null.")
        crop = FacecamCrop(
            x=int(raw_crop["x"]),
            y=int(raw_crop["y"]),
            width=int(raw_crop["width"]),
            height=int(raw_crop["height"]),
        )
    raw_policy = raw.get("upload_policy") or {}
    if not isinstance(raw_policy, dict):
        raise ConfigError("upload_policy must be a JSON object.")
    policy = UploadPolicy(
        privacy=str(raw_policy.get("privacy", "private")),
        min_score=float(raw_policy.get("min_score", 6.0)),
        max_daily_uploads=int(raw_policy.get("max_daily_uploads", 70)),
        bandwidth_cap_mbps=float(raw_policy.get("bandwidth_cap_mbps", 6.0)),
        require_human_review=bool(raw_policy.get("require_human_review", True)),
        autopilot_mode=str(raw_policy.get("autopilot_mode", "review_gated")),
        min_spacing_minutes=int(raw_policy.get("min_spacing_minutes", 120)),
    )
    platforms = tuple(str(p) for p in raw.get("target_platforms", ["youtube_shorts"]))
    return ChannelProfile(
        channel_id=str(raw.get("channel_id", "")),
        name=str(raw.get("name", "")),
        handle=str(raw.get("handle", "")),
        language=str(raw.get("language", "English")),
        caption_language=str(raw.get("caption_language", "English")),
        style_rules_path=str(raw.get("style_rules_path", "")),
        caption_preset=str(raw.get("caption_preset", "default")),
        facecam_crop=crop,
        target_platforms=platforms,
        upload_policy=policy,
        enabled=bool(raw.get("enabled", True)),
    )


def load_channels(config_path: Path = DEFAULT_CHANNELS_CONFIG) -> ChannelRegistry:
    """Load and validate config/channels.json (falling back to channels.example.json)."""
    resolved = config_path if config_path.is_absolute() or config_path.parent != Path(".") else Path("config") / config_path
    if not resolved.is_file() and config_path == DEFAULT_CHANNELS_CONFIG:
        fallback = Path("config/channels.example.json")
        if fallback.is_file():
            resolved = fallback
    raw = load_json_config(resolved.resolve())
    schema_version = raw.get("schema_version", 1)
    if not isinstance(schema_version, int) or schema_version < 1:
        raise ConfigError("channels.json schema_version must be a positive integer.")
    raw_channels = raw.get("channels")
    if not isinstance(raw_channels, list):
        raise ConfigError("channels.json 'channels' must be an array.")
    channels: dict[str, ChannelProfile] = {}
    for item in raw_channels:
        profile = _parse_channel(item)
        if profile.channel_id in channels:
            raise ConfigError(f"Duplicate channel_id '{profile.channel_id}' in {config_path}.")
        channels[profile.channel_id] = profile
    return ChannelRegistry(schema_version=schema_version, channels=channels)


def save_channels(registry: ChannelRegistry, config_path: Path = DEFAULT_CHANNELS_CONFIG) -> Path:
    """Atomically persist the channel registry to JSON."""
    target = config_path.resolve()
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "schema_version": registry.schema_version,
        "channels": [
            {
                **asdict(ch),
                "target_platforms": list(ch.target_platforms),
            }
            for ch in registry.channels.values()
        ],
    }
    encoded = json.dumps(payload, indent=2) + "\n"
    fd, tmp_name = tempfile.mkstemp(prefix=".channels-", suffix=".tmp", dir=str(target.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(encoded)
        os.replace(tmp_name, target)
    except Exception:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise
    return target
