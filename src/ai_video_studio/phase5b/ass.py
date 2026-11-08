from __future__ import annotations

import re
from dataclasses import dataclass

from ai_video_studio.projects.service import ProjectError

from .models import AlignedSentence, AlignedWord, SubtitleConfig


def ass_time(seconds: float) -> str:
    if seconds < 0:
        raise ProjectError("ASS timestamps cannot be negative")
    total_cs = round(seconds * 100)
    h, remainder = divmod(total_cs, 360000)
    m, remainder = divmod(remainder, 6000)
    s, cs = divmod(remainder, 100)
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def escape_ass(text: str) -> str:
    return text.replace("\\", "\\\\").replace("{", "\\{").replace("}", "\\}").replace("\n", "\\N")


@dataclass
class Caption:
    start: float
    end: float
    text: str
    words: list[AlignedWord]


def captions_from_sentences(sentences: list[AlignedSentence], words_by_id: dict[str, AlignedWord], config: SubtitleConfig) -> list[Caption]:
    captions: list[Caption] = []
    for sentence in sentences:
        words = [words_by_id[item] for item in sentence.word_ids]
        for index in range(0, len(words), max(1, config.words_per_caption)):
            group = words[index:index + max(1, config.words_per_caption)]
            start, end = group[0].start_seconds, group[-1].end_seconds
            start = max(sentence.start_seconds, start)
            end = min(sentence.end_seconds, end)
            if end - start < config.min_caption_duration:
                end = min(sentence.end_seconds, start + config.min_caption_duration)
            if end <= start:
                raise ProjectError("Caption duration is not positive")
            if len(group) / (end - start) * 60 > config.max_words_per_minute:
                raise ProjectError("Caption exceeds configured reading-speed limit")
            text = " ".join(word.text for word in group)
            if len(text) > config.max_line_length:
                chunks: list[str] = []
                current = ""
                for token in text.split():
                    if current and len(current) + 1 + len(token) > config.max_line_length:
                        chunks.append(current); current = token
                    else:
                        current = f"{current} {token}".strip()
                if current: chunks.append(current)
                text = "\\N".join(chunks)
            if end - start > config.max_caption_duration:
                raise ProjectError("Caption exceeds configured maximum duration")
            captions.append(Caption(start, end, text, group))
    return captions


def _highlighted(words: list[AlignedWord], active: AlignedWord | None, config: SubtitleConfig) -> str:
    result = []
    for word in words:
        token = escape_ass(word.text)
        if active is not None and word.word_id == active.word_id:
            result.append(f"{{\\c{config.highlight_colour}}}{token}{{\\c{config.primary_colour}}}")
        else:
            result.append(token)
    return " ".join(result)


def generate_ass(sentences: list[AlignedSentence], words: list[AlignedWord], config: SubtitleConfig) -> str:
    if not sentences:
        raise ProjectError("At least one timed sentence is required")
    by_id = {word.word_id: word for word in words}
    captions = captions_from_sentences(sentences, by_id, config)
    header = """[Script Info]\nScriptType: v4.00+\nPlayResX: 1080\nPlayResY: 1920\nScaledBorderAndShadow: yes\n\n[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\nStyle: Default,{font},{size},{primary},{highlight},{outline},{back},-1,0,0,0,100,100,0,0,1,{ol},{shadow},2,80,80,{margin},1\n\n[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n""".format(font=config.font_name, size=config.font_size, primary=config.primary_colour, highlight=config.highlight_colour, outline=config.outline_colour, back=config.back_colour, ol=config.outline, shadow=config.shadow, margin=config.margin_v)
    lines = [header.rstrip("\n")]
    for caption in captions:
        if config.word_highlight:
            for active in caption.words:
                start = max(caption.start, active.start_seconds)
                end = min(caption.end, active.end_seconds)
                if end > start:
                    lines.append(f"Dialogue: 0,{ass_time(start)},{ass_time(end)},Default,,0,0,0,,{_highlighted(caption.words, active, config)}")
        else:
            lines.append(f"Dialogue: 0,{ass_time(caption.start)},{ass_time(caption.end)},Default,,0,0,0,,{escape_ass(caption.text)}")
    return "\n".join(lines) + "\n"


def validate_ass(content: str) -> None:
    if "PlayResX: 1080" not in content or "PlayResY: 1920" not in content or "[Events]" not in content:
        raise ProjectError("ASS file is missing required headers")
    for line in content.splitlines():
        if line.startswith("Dialogue:"):
            parts = line.split(",", 9)
            if len(parts) != 10 or not re.match(r"^\d+:\d{2}:\d{2}\.\d{2}$", parts[1]) or not re.match(r"^\d+:\d{2}:\d{2}\.\d{2}$", parts[2]):
                raise ProjectError("Invalid ASS dialogue event")
