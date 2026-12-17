"""Multi-channel & multi-platform distribution (YouTube Shorts, Instagram Reels, X)."""

from ai_video_studio.publishing.adapters import (
    InstagramReelsAdapter,
    PlatformAdapter,
    PublishPayload,
    PublishResult,
    XVideoAdapter,
    YouTubeShortsAdapter,
    get_adapter,
)
from ai_video_studio.publishing.service import DistributionService, PublishJob

__all__ = [
    "DistributionService",
    "InstagramReelsAdapter",
    "PlatformAdapter",
    "PublishJob",
    "PublishPayload",
    "PublishResult",
    "XVideoAdapter",
    "YouTubeShortsAdapter",
    "get_adapter",
]
