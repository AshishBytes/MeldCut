"""Pause-snapped clip boundary calculation (never cut mid-word)."""

from __future__ import annotations

from ai_video_studio.clipper.models import WordTiming


def snap_to_pauses(
    words: list[WordTiming],
    target_start: float,
    target_end: float,
    *,
    min_pause_seconds: float = 0.25,
    max_duration: float | None = None,
) -> tuple[float, float]:
    """Adjust target_start and target_end to the nearest inter-word pauses >= min_pause_seconds."""
    if target_end <= target_start:
        return (max(0.0, target_start), max(0.0, target_start))
    if not words:
        end = min(target_end, max_duration) if max_duration is not None else target_end
        return (max(0.0, target_start), max(0.0, end))

    ordered = sorted(words, key=lambda w: w.start_seconds)
    # Candidate pause boundaries: start before first word, gaps >= min_pause_seconds, end after last word.
    boundaries: list[float] = [max(0.0, ordered[0].start_seconds - 0.1)]
    for prev_w, next_w in zip(ordered, ordered[1:]):
        gap = next_w.start_seconds - prev_w.end_seconds
        if gap >= min_pause_seconds:
            boundaries.append(round((prev_w.end_seconds + next_w.start_seconds) / 2.0, 3))
    last_end = ordered[-1].end_seconds + 0.1
    if max_duration is not None:
        last_end = min(last_end, max_duration)
    boundaries.append(last_end)

    snapped_start = min(boundaries, key=lambda b: abs(b - target_start))
    valid_ends = [b for b in boundaries if b > snapped_start + 0.5]
    snapped_end = min(valid_ends, key=lambda b: abs(b - target_end)) if valid_ends else last_end
    if max_duration is not None:
        snapped_end = min(snapped_end, max_duration)
    return (round(max(0.0, snapped_start), 3), round(max(snapped_start, snapped_end), 3))
