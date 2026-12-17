"""Live & VOD AI Clipper engine for MeldCut."""

from meldcut.clipper.cutting import snap_to_pauses
from meldcut.clipper.models import (
    ClipAnalysis,
    ClipRecord,
    ClipperStatus,
    MergedMoment,
    TriggerEvent,
    WordTiming,
)
from meldcut.clipper.triggers import ChatSpikeDetector, MomentMerger, ShoutDetector

__all__ = [
    "ChatSpikeDetector",
    "ClipAnalysis",
    "ClipRecord",
    "ClipperStatus",
    "MergedMoment",
    "MomentMerger",
    "ShoutDetector",
    "TriggerEvent",
    "WordTiming",
    "snap_to_pauses",
]
