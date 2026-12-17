"""Multi-channel & multi-platform distribution (YouTube Shorts, Instagram Reels, X)."""

from meldcut.publishing.adapters import (
    InstagramReelsAdapter,
    PlatformAdapter,
    PublishPayload,
    PublishResult,
    XVideoAdapter,
    YouTubeShortsAdapter,
    get_adapter,
)
from meldcut.publishing.service import DistributionService, PublishJob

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
