"""Transparent adaptive narration-duration estimation."""

from __future__ import annotations

from dataclasses import asdict, dataclass


DEFAULT_SPEAKING_RATES = {"en": 150, "hi": 130, "es": 145, "fr": 145}


@dataclass
class DurationEstimate:
    estimated_seconds: float
    lower_seconds: float
    upper_seconds: float
    word_count: int
    speaking_rate_wpm: float
    assumptions: list[str]
    confidence: str

    def to_dict(self) -> dict:
        return asdict(self)


def estimate_duration(text: str, language: str = "en", speaking_rate: float | None = None,
                      minimum_seconds: float | None = None,
                      maximum_seconds: float | None = None) -> DurationEstimate:
    if not isinstance(text, str):
        raise ValueError("narration text must be a string")
    rate = DEFAULT_SPEAKING_RATES.get(language, DEFAULT_SPEAKING_RATES["en"]) if speaking_rate is None else speaking_rate
    if isinstance(rate, bool) or not isinstance(rate, (int, float)) or rate <= 0:
        raise ValueError("speaking_rate must be a positive number")
    if minimum_seconds is not None and (isinstance(minimum_seconds, bool) or minimum_seconds < 0):
        raise ValueError("minimum_seconds must be non-negative")
    if maximum_seconds is not None and (isinstance(maximum_seconds, bool) or maximum_seconds <= 0):
        raise ValueError("maximum_seconds must be positive")
    if minimum_seconds is not None and maximum_seconds is not None and minimum_seconds > maximum_seconds:
        raise ValueError("minimum_seconds cannot exceed maximum_seconds")

    word_count = len(text.split())
    speech_seconds = word_count / float(rate) * 60
    punctuation_pauses = text.count(".") + text.count("!") + text.count("?")
    comma_pauses = text.count(",") + text.count(";") + text.count(":")
    pause_seconds = punctuation_pauses * 0.25 + comma_pauses * 0.10
    central = speech_seconds + pause_seconds
    lower = central * 0.92
    upper = central * 1.08
    if minimum_seconds is not None:
        lower = max(lower, minimum_seconds)
    if maximum_seconds is not None:
        upper = min(upper, maximum_seconds)
    if lower > upper:
        lower = upper = max(minimum_seconds or 0, min(central, maximum_seconds or central))
    estimated = max(lower, min(central, upper))
    assumptions = [
        f"{rate:g} words per minute for language '{language}'",
        "0.25 seconds per sentence-ending punctuation mark",
        "0.10 seconds per comma, semicolon, or colon",
        "lower and upper estimates represent an 8% speaking-rate variance",
    ]
    return DurationEstimate(round(estimated, 2), round(lower, 2), round(upper, 2), word_count,
                            float(rate), assumptions, "medium")
