"""Adaptive Shout, Live Chat Spike/Hype, Hotkey triggers, and 40s Moment Merger."""

from __future__ import annotations

from collections import deque
from statistics import median
from uuid import uuid4

from ai_video_studio.clipper.models import MergedMoment, TriggerEvent


class ShoutDetector:
    """Adaptive mic-level shout detector (3-min speaking baseline + delta dB)."""

    def __init__(
        self,
        *,
        baseline_window_seconds: float = 180.0,
        delta_db: float = 13.0,
        floor_db: float = -13.0,
        speaking_threshold_db: float = -30.0,
        min_sustained_seconds: float = 1.0,
    ) -> None:
        self.baseline_window_seconds = baseline_window_seconds
        self.delta_db = delta_db
        self.floor_db = floor_db
        self.speaking_threshold_db = speaking_threshold_db
        self.min_sustained_seconds = min_sustained_seconds
        self._speaking_samples: deque[tuple[float, float]] = deque()
        self._loud_samples: deque[tuple[float, float]] = deque()

    def current_threshold_db(self) -> float:
        if not self._speaking_samples:
            return self.floor_db
        baseline = median(db for _, db in self._speaking_samples)
        return max(baseline + self.delta_db, self.floor_db)

    def feed(self, timestamp_seconds: float, mic_db: float) -> TriggerEvent | None:
        """Feed one mic dB sample and return a TriggerEvent on sustained shout."""
        cutoff = timestamp_seconds - self.baseline_window_seconds
        while self._speaking_samples and self._speaking_samples[0][0] < cutoff:
            self._speaking_samples.popleft()

        threshold = self.current_threshold_db()
        if mic_db >= threshold:
            self._loud_samples.append((timestamp_seconds, mic_db))
            loud_cutoff = timestamp_seconds - self.min_sustained_seconds
            while self._loud_samples and self._loud_samples[0][0] < loud_cutoff:
                self._loud_samples.popleft()
            span = self._loud_samples[-1][0] - self._loud_samples[0][0]
            if len(self._loud_samples) >= 2 and span >= self.min_sustained_seconds * 0.9:
                peak_db = max(db for _, db in self._loud_samples)
                self._loud_samples.clear()
                return TriggerEvent(
                    trigger_type="shout",
                    timestamp_seconds=timestamp_seconds,
                    moment_seconds=timestamp_seconds,
                    strength=round(peak_db - threshold, 2),
                    detail=f"Mic {peak_db:.1f} dB >= threshold {threshold:.1f} dB",
                )
        else:
            self._loud_samples.clear()
            if mic_db > self.speaking_threshold_db:
                self._speaking_samples.append((timestamp_seconds, mic_db))
        return None


class ChatSpikeDetector:
    """10-second bucket chat spike & hype-word detector with stream warmup and delay offset."""

    def __init__(
        self,
        *,
        bucket_seconds: float = 10.0,
        baseline_window_seconds: float = 180.0,
        multiplier: float = 2.5,
        min_messages: int = 5,
        warmup_seconds: float = 300.0,
        delay_offset_seconds: float = 12.0,
        hype_words: tuple[str, ...] = ("clip", "clip it", "lol", "omg", "😂", "🤣"),
        hype_min_count: int = 4,
        hype_min_ratio: float = 0.333,
    ) -> None:
        self.bucket_seconds = bucket_seconds
        self.baseline_window_seconds = baseline_window_seconds
        self.multiplier = multiplier
        self.min_messages = min_messages
        self.warmup_seconds = warmup_seconds
        self.delay_offset_seconds = delay_offset_seconds
        self.hype_words = tuple(w.lower() for w in hype_words)
        self.hype_min_count = hype_min_count
        self.hype_min_ratio = hype_min_ratio
        self._history: deque[tuple[float, int]] = deque()

    def evaluate_bucket(
        self,
        bucket_end_seconds: float,
        messages: list[str],
        *,
        stream_elapsed_seconds: float,
    ) -> TriggerEvent | None:
        """Evaluate one 10s chat bucket; returns TriggerEvent if spike or hype detected."""
        count = len(messages)
        cutoff = bucket_end_seconds - self.baseline_window_seconds
        while self._history and self._history[0][0] < cutoff:
            self._history.popleft()

        normal = median(c for _, c in self._history) if self._history else 0.0
        self._history.append((bucket_end_seconds, count))

        if stream_elapsed_seconds < self.warmup_seconds or count == 0:
            return None

        moment_ts = max(0.0, bucket_end_seconds - self.delay_offset_seconds)
        if count >= self.min_messages and (normal <= 0 or count >= normal * self.multiplier):
            return TriggerEvent(
                trigger_type="chat_spike",
                timestamp_seconds=bucket_end_seconds,
                moment_seconds=moment_ts,
                strength=round(count / max(normal, 1.0), 2),
                detail=f"{count} msgs in {self.bucket_seconds:.0f}s (median {normal:.1f})",
            )

        hype_hits = sum(1 for msg in messages if any(w in msg.lower() for w in self.hype_words))
        if hype_hits >= self.hype_min_count and (hype_hits / count) >= self.hype_min_ratio:
            return TriggerEvent(
                trigger_type="chat_hype",
                timestamp_seconds=bucket_end_seconds,
                moment_seconds=moment_ts,
                strength=round(hype_hits / count, 2),
                detail=f"{hype_hits}/{count} hype messages",
            )
        return None


class MomentMerger:
    """Merge triggers within cooldown window into a single clip moment."""

    def __init__(
        self,
        *,
        pre_seconds: float = 38.0,
        post_seconds: float = 14.0,
        cooldown_seconds: float = 40.0,
    ) -> None:
        self.pre_seconds = pre_seconds
        self.post_seconds = post_seconds
        self.cooldown_seconds = cooldown_seconds
        self._active: list[MergedMoment] = []

    def add_trigger(self, event: TriggerEvent) -> MergedMoment:
        """Add a trigger, merging with an existing moment if within cooldown_seconds."""
        for idx, existing in enumerate(self._active):
            if abs(event.moment_seconds - existing.moment_seconds) <= self.cooldown_seconds:
                merged = MergedMoment(
                    moment_id=existing.moment_id,
                    moment_seconds=existing.moment_seconds,
                    start_seconds=min(existing.start_seconds, max(0.0, event.moment_seconds - self.pre_seconds)),
                    end_seconds=max(existing.end_seconds, event.moment_seconds + self.post_seconds),
                    triggers=(*existing.triggers, event),
                    score_boost=round(existing.score_boost + 1.0, 2),
                )
                self._active[idx] = merged
                return merged

        moment = MergedMoment(
            moment_id=uuid4().hex[:12],
            moment_seconds=event.moment_seconds,
            start_seconds=max(0.0, event.moment_seconds - self.pre_seconds),
            end_seconds=event.moment_seconds + self.post_seconds,
            triggers=(event,),
            score_boost=0.0,
        )
        self._active.append(moment)
        return moment
