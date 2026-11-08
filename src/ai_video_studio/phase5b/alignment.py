from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

from ai_video_studio.projects.service import ProjectError

from .models import AlignedSentence, AlignedWord


def normalized_tokens(text: str) -> list[str]:
    return re.findall(r"[\w]+(?:['’][\w]+)?", text.casefold(), flags=re.UNICODE)


def validate_alignment_input(data: dict[str, Any], *, audio_duration: float, audio_id: str,
                             audio_sha256: str, script_version: str, script_sha256: str,
                             script_text: str) -> tuple[list[AlignedWord], list[AlignedSentence]]:
    if data.get("audio_id") != audio_id or data.get("audio_sha256") != audio_sha256:
        raise ProjectError("Manual alignment is bound to a different audio artifact or checksum")
    if data.get("script_version") != script_version or data.get("script_sha256") != script_sha256:
        raise ProjectError("Manual alignment is bound to a different approved script")
    if data.get("status") not in {"manually_aligned", "verified"}:
        raise ProjectError("Manual alignment input must explicitly use status manually_aligned or verified")
    raw_words = data.get("words")
    if not isinstance(raw_words, list) or not raw_words:
        raise ProjectError("Manual alignment must contain a non-empty words array")
    words: list[AlignedWord] = []
    ids: set[str] = set()
    previous_end = 0.0
    for raw in raw_words:
        if not isinstance(raw, dict):
            raise ProjectError("Each aligned word must be an object")
        word = AlignedWord(str(raw.get("word_id", "")), str(raw.get("text", "")),
                           raw.get("start_seconds", -1), raw.get("end_seconds", -1),
                           str(raw.get("timestamp_provenance", "")), raw.get("confidence"))
        if not word.word_id or word.word_id in ids:
            raise ProjectError("Aligned word IDs must be present and unique")
        if not word.text.strip() or word.timestamp_provenance not in {"manual_verified", "engine_verified"}:
            raise ProjectError("Words require text and explicit timestamp provenance")
        if word.start_seconds < 0 or word.end_seconds <= word.start_seconds or word.end_seconds > audio_duration + 1e-6:
            raise ProjectError(f"Invalid timing for aligned word {word.word_id}")
        if word.start_seconds < previous_end - 1e-6:
            raise ProjectError("Aligned words must be chronological and non-overlapping")
        if word.confidence is not None and not 0 <= float(word.confidence) <= 1:
            raise ProjectError("Word confidence must be between 0 and 1")
        ids.add(word.word_id); words.append(word); previous_end = word.end_seconds
    if normalized_tokens(" ".join(w.text for w in words)) != normalized_tokens(script_text):
        raise ProjectError("Aligned word text does not match the approved script narration")
    raw_sentences = data.get("sentences") or []
    sentences: list[AlignedSentence] = []
    sentence_ids: set[str] = set()
    previous_sentence_end = 0.0
    used_word_ids: set[str] = set()
    for raw in raw_sentences:
        sentence = AlignedSentence(str(raw.get("sentence_id", "")), str(raw.get("text", "")),
                                   raw.get("start_seconds", -1), raw.get("end_seconds", -1),
                                   list(raw.get("word_ids", [])), str(raw.get("timestamp_provenance", "")))
        if not sentence.sentence_id or sentence.sentence_id in sentence_ids:
            raise ProjectError("Sentence IDs must be present and unique")
        if sentence.end_seconds <= sentence.start_seconds or sentence.start_seconds < 0 or sentence.end_seconds > audio_duration + 1e-6:
            raise ProjectError(f"Invalid timing for sentence {sentence.sentence_id}")
        if sentence.start_seconds < previous_sentence_end - 1e-6:
            raise ProjectError("Sentences must be chronological and non-overlapping")
        if sentence.timestamp_provenance not in {"manual_verified", "engine_verified"}:
            raise ProjectError("Sentences require explicit timestamp provenance")
        if not sentence.word_ids or any(word_id not in ids for word_id in sentence.word_ids):
            raise ProjectError(f"Sentence {sentence.sentence_id} references unknown words")
        if used_word_ids.intersection(sentence.word_ids):
            raise ProjectError("A word cannot belong to multiple sentences")
        sentence_words = " ".join(next(word.text for word in words if word.word_id == word_id) for word_id in sentence.word_ids)
        if normalized_tokens(sentence_words) != normalized_tokens(sentence.text):
            raise ProjectError(f"Sentence {sentence.sentence_id} text does not match its word references")
        used_word_ids.update(sentence.word_ids)
        sentence_ids.add(sentence.sentence_id); sentences.append(sentence)
        previous_sentence_end = sentence.end_seconds
    if sentences and used_word_ids != ids:
        raise ProjectError("Sentence references must cover every aligned word")
    return words, sentences


def digest_json(data: Any) -> str:
    return hashlib.sha256(json.dumps(data, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()
