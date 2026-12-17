"""Multi-channel profile registry and distribution policies."""

from ai_video_studio.channels.registry import (
    SUPPORTED_PLATFORMS,
    ChannelProfile,
    ChannelRegistry,
    FacecamCrop,
    UploadPolicy,
    load_channels,
    save_channels,
)

__all__ = [
    "SUPPORTED_PLATFORMS",
    "ChannelProfile",
    "ChannelRegistry",
    "FacecamCrop",
    "UploadPolicy",
    "load_channels",
    "save_channels",
]
