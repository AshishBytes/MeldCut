from __future__ import annotations

import hashlib
import json
import math
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ai_video_studio.projects.service import ProjectError

from .models import AlignedSentence, AlignedWord


def normalized_tokens(text: str) -> list[str]:
    return re.findall(r"[\w]+(?:['’][\w]+)?", text.casefold(), flags=re.UNICODE)


@dataclass(frozen=True)
class TextGridInterval:
    start_seconds: float
    end_seconds: float
    text: str


def _textgrid_string(value: str) -> str:
    value = value.strip()
    if len(value) >= 2 and value[0] == '"' and value[-1] == '"':
        return bytes(value[1:-1], "utf-8").decode("unicode_escape")
    return value


def parse_textgrid(source: str | Path) -> list[TextGridInterval]:
    """Read an MFA/Praat word tier without adding a TextGrid dependency."""
    text = Path(source).read_text(encoding="utf-8-sig") if isinstance(source, Path) else source
    if "ooTextFile" not in text or "TextGrid" not in text:
        raise ProjectError("Unsupported TextGrid: expected a Praat TextGrid file")
    intervals: list[TextGridInterval] = []
    long_tier = re.search(r"item \[\d+\]:\s*\n\s*class = \"IntervalTier\"\s*\n\s*name = \"([^\"]*)\"", text)
    if long_tier:
        for tier_match in re.finditer(
            r"item \[\d+\]:\s*(.*?)(?=\n\s*item \[\d+\]:|\Z)", text, re.S
        ):
            block = tier_match.group(1)
            name = re.search(r"name = \"([^\"]*)\"", block)
            if not name or name.group(1).casefold() not in {"word", "words"}:
                continue
            for match in re.finditer(
                r"intervals \[\d+\]:\s*xmin = ([^\s]+)\s*xmax = ([^\s]+)\s*text = (\"(?:\\.|[^\"])*\")",
                block,
            ):
                intervals.append(TextGridInterval(float(match.group(1)), float(match.group(2)), _textgrid_string(match.group(3))))
            break
    else:
        tokens = re.findall(r'"(?:\\.|[^"\\])*"|[^\s]+', text)
        try:
            index = next(i for i, token in enumerate(tokens) if token.strip('"').casefold() == "intervaltier")
            name = _textgrid_string(tokens[index + 1])
            if name.casefold() not in {"word", "words"}:
                raise ProjectError(f"Unsupported TextGrid: no word tier (found {name!r})")
            count = int(tokens[index + 4])
            cursor = index + 5
            for _ in range(count):
                start, end, label = tokens[cursor:cursor + 3]
                intervals.append(TextGridInterval(float(start), float(end), _textgrid_string(label)))
                cursor += 3
        except (StopIteration, IndexError, ValueError) as exc:
            raise ProjectError("Unsupported TextGrid: could not parse an IntervalTier") from exc
    if not intervals:
        raise ProjectError("Unsupported TextGrid: no non-empty word intervals were found")
    return intervals


def _canonical_piece(text: str) -> str:
    return re.sub(r"[^\w]", "", text.casefold(), flags=re.UNICODE)


def _script_tokens(text: str) -> list[str]:
    return re.findall(r"[\w]+(?:['’][\w]+)?(?:[-–—][\w]+(?:['’][\w]+)?)*", text, flags=re.UNICODE)


def _script_sentences(text: str) -> list[tuple[str, list[str]]]:
    result: list[tuple[str, list[str]]] = []
    for match in re.finditer(r"[^.!?]+(?:[.!?]+|$)", text, flags=re.S):
        sentence = match.group(0).strip()
        if sentence and _script_tokens(sentence):
            result.append((sentence, _script_tokens(sentence)))
    return result


def convert_mfa_textgrid(
    textgrid: str | Path,
    *,
    script_text: str,
    audio_id: str,
    audio_sha256: str,
    script_version: str,
    script_sha256: str,
    audio_duration: float,
    provider_version: str | None = None,
    source_filename: str | None = None,
) -> dict[str, Any]:
    """Convert one MFA word tier into the existing Studio alignment input contract."""
    intervals = parse_textgrid(textgrid)
    if not math.isfinite(audio_duration) or audio_duration <= 0:
        raise ProjectError("MFA conversion requires a finite positive audio duration")
    for interval in intervals:
        if not math.isfinite(interval.start_seconds) or not math.isfinite(interval.end_seconds):
            raise ProjectError(f"Non-finite MFA interval for {interval.text!r}")
        if interval.end_seconds <= interval.start_seconds:
            raise ProjectError(f"Invalid MFA interval {interval.start_seconds}..{interval.end_seconds} for {interval.text!r}")
        if interval.start_seconds < 0 or interval.end_seconds > audio_duration + 1e-6:
            raise ProjectError(f"MFA interval out of audio range: {interval.start_seconds}..{interval.end_seconds}")
    script_tokens = _script_tokens(script_text)
    mfa_tokens = [item for item in intervals if item.text.strip() and item.text.strip().casefold() not in {"sil", "sp", ""}]
    words: list[dict[str, Any]] = []
    cursor = 0
    for token_index, original in enumerate(script_tokens):
        target = _canonical_piece(original)
        candidates: list[tuple[int, int]] = []
        combined = ""
        for end in range(cursor, len(mfa_tokens)):
            combined += _canonical_piece(mfa_tokens[end].text)
            if combined == target:
                candidates.append((cursor, end + 1))
            if len(combined) >= len(target) and combined != target:
                break
        if len(candidates) != 1:
            found = " ".join(item.text for item in mfa_tokens[cursor:cursor + 3])
            reason = "missing or additional MFA words" if not candidates else "ambiguous MFA token mapping"
            raise ProjectError(f"{reason} near approved token {token_index + 1} {original!r}; next MFA text: {found!r}")
        start_index, end_index = candidates[0]
        selected = mfa_tokens[start_index:end_index]
        words.append({
            "word_id": f"mfa-w{token_index + 1:04d}", "text": original,
            "start_seconds": selected[0].start_seconds, "end_seconds": selected[-1].end_seconds,
            "timestamp_provenance": "engine_verified", "confidence": None,
        })
        cursor = end_index
    if cursor != len(mfa_tokens):
        extra = mfa_tokens[cursor].text
        raise ProjectError(f"Unexpected MFA word {extra!r} after approved narration token sequence")
    sentences: list[dict[str, Any]] = []
    word_cursor = 0
    for sentence_index, (sentence_text, sentence_tokens) in enumerate(_script_sentences(script_text), 1):
        ids = [item["word_id"] for item in words[word_cursor:word_cursor + len(sentence_tokens)]]
        if len(ids) != len(sentence_tokens):
            raise ProjectError(f"Sentence {sentence_index} is missing aligned words")
        selected = words[word_cursor:word_cursor + len(sentence_tokens)]
        sentences.append({
            "sentence_id": f"mfa-s{sentence_index:04d}", "text": sentence_text,
            "start_seconds": selected[0]["start_seconds"], "end_seconds": selected[-1]["end_seconds"],
            "word_ids": ids, "timestamp_provenance": "engine_verified",
        })
        word_cursor += len(sentence_tokens)
    if word_cursor != len(words):
        raise ProjectError("Sentence segmentation did not cover every approved script token")
    return {
        "audio_id": audio_id, "audio_sha256": audio_sha256, "script_version": script_version,
        "script_sha256": script_sha256, "status": "manually_aligned", "provider": "mfa",
        "provider_version": provider_version, "words": words, "sentences": sentences,
        "source_filename": source_filename or (str(textgrid) if isinstance(textgrid, Path) else None),
        "notes": ["MFA engine output converted; human review remains required, especially for technical terms and suspicious intervals."],
    }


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
        if not math.isfinite(float(word.start_seconds)) or not math.isfinite(float(word.end_seconds)):
            raise ProjectError(f"Non-finite timing for aligned word {word.word_id}")
        if word.start_seconds < 0 or word.end_seconds <= word.start_seconds or word.end_seconds > audio_duration + 1e-6:
            raise ProjectError(f"Invalid timing for aligned word {word.word_id}")
        if word.start_seconds < previous_end - 1e-6:
            raise ProjectError(f"Aligned word overlap detected at {word.word_id}: starts at {word.start_seconds} before {previous_end}")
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
        if not math.isfinite(float(sentence.start_seconds)) or not math.isfinite(float(sentence.end_seconds)):
            raise ProjectError(f"Non-finite timing for sentence {sentence.sentence_id}")
        if sentence.end_seconds <= sentence.start_seconds or sentence.start_seconds < 0 or sentence.end_seconds > audio_duration + 1e-6:
            raise ProjectError(f"Invalid timing for sentence {sentence.sentence_id}")
        if sentence.start_seconds < previous_sentence_end - 1e-6:
            raise ProjectError(f"Sentence overlap detected at {sentence.sentence_id}: starts at {sentence.start_seconds} before {previous_sentence_end}")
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
