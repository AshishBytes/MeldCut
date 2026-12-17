"""9:16 split-screen & full-frame FFmpeg clip renderer with safe-area ASS captions and -14 LUFS."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ai_video_studio.channels.registry import FacecamCrop
from ai_video_studio.clipper.models import WordTiming
from ai_video_studio.phase5a.executables import MediaToolchain
from ai_video_studio.projects.service import ProjectError


@dataclass(frozen=True)
class ClipRenderRequest:
    """Parameters for rendering one vertical clip."""

    source_path: Path
    output_path: Path
    start_seconds: float
    end_seconds: float
    words: tuple[WordTiming, ...] = ()
    facecam: FacecamCrop | None = None
    handle: str = ""
    game_tag: str = ""
    text_color: str = "#FFFFFF"
    highlight_color: str = "#FACC15"
    target_lufs: float = -14.0


def _ass_color(hex_color: str) -> str:
    """Convert #RRGGBB to ASS &H00BBGGRR format."""
    cleaned = hex_color.lstrip("#")
    if len(cleaned) != 6:
        return "&H00FFFFFF"
    r, g, b = cleaned[0:2], cleaned[2:4], cleaned[4:6]
    return f"&H00{b}{g}{r}".upper()


def _format_ass_time(seconds: float) -> str:
    total_cs = max(0, int(round(seconds * 100)))
    cs = total_cs % 100
    total_s = total_cs // 100
    s = total_s % 60
    total_m = total_s // 60
    m = total_m % 60
    h = total_m // 60
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def write_clip_ass(
    words: tuple[WordTiming, ...],
    ass_path: Path,
    *,
    clip_start_offset: float = 0.0,
    handle: str = "",
    game_tag: str = "",
    text_color: str = "#FFFFFF",
    highlight_color: str = "#FACC15",
) -> Path:
    """Generate ASS subtitle file with 2-3 word chunks, safe-area positioning, and handle watermark."""
    primary = _ass_color(text_color)
    highlight = _ass_color(highlight_color)
    lines = [
        "[Script Info]",
        "ScriptType: v4.00+",
        "PlayResX: 1080",
        "PlayResY: 1920",
        "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
        f"Style: Caption,Arial,62,{primary},{highlight},&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,4,2,2,80,80,360,1",
        "Style: Watermark,Arial,30,&H80FFFFFF,&H80FFFFFF,&H00000000,&H00000000,-1,0,0,0,100,100,0,0,1,2,1,2,40,40,140,1",
        "Style: GameTag,Arial,34,&H00FFFFFF,&H00FFFFFF,&H00000000,&H99000000,-1,0,0,0,100,100,0,0,3,6,0,8,40,40,160,1",
        "",
        "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]

    if handle.strip():
        lines.append(f"Dialogue: 1,0:00:00.00,9:59:59.00,Watermark,,0,0,0,,{handle.strip()}")
    if game_tag.strip():
        lines.append(f"Dialogue: 1,0:00:00.00,0:00:02.00,GameTag,,0,0,0,,{game_tag.strip()}")

    # Group into 3-word phrases for Shorts readability.
    chunk_size = 3
    for i in range(0, len(words), chunk_size):
        chunk = words[i : i + chunk_size]
        if not chunk:
            continue
        start = max(0.0, chunk[0].start_seconds - clip_start_offset)
        end = max(start + 0.15, chunk[-1].end_seconds - clip_start_offset)
        phrase = " ".join(w.text for w in chunk).replace("\n", " ").strip()
        if phrase:
            lines.append(
                f"Dialogue: 2,{_format_ass_time(start)},{_format_ass_time(end)},Caption,,0,0,0,,{phrase}"
            )

    ass_path.parent.mkdir(parents=True, exist_ok=True)
    ass_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return ass_path


def build_render_filter(
    *,
    facecam: FacecamCrop | None,
    ass_path: Path | None,
    target_lufs: float = -14.0,
) -> tuple[str, str]:
    """Return (filter_complex, audio_filter) for 1080x1920 vertical rendering."""
    if facecam is not None:
        # Top half (1080x960): gameplay; Bottom half (1080x960): cropped facecam.
        # Slide gameplay crop left/above facecam if needed, keeping clean 16:9->9:8 aspect.
        top = "[0:v]scale=1080:960:force_original_aspect_ratio=increase,crop=1080:960[top]"
        bot = (
            f"[0:v]crop={facecam.width}:{facecam.height}:{facecam.x}:{facecam.y},"
            "scale=1080:960:force_original_aspect_ratio=increase,crop=1080:960[bot]"
        )
        stack = f"{top};{bot};[top][bot]vstack=inputs=2"
    else:
        stack = "[0:v]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920"

    if ass_path is not None:
        escaped = str(ass_path).replace("\\", "/").replace(":", "\\:")
        v_filter = f"{stack},subtitles='{escaped}'[vout]"
    else:
        v_filter = f"{stack}[vout]"

    a_filter = f"loudnorm=I={target_lufs}:TP=-1.5:LRA=11.0"
    return (v_filter, a_filter)


def render_clip_ffmpeg(request: ClipRenderRequest, *, toolchain: MediaToolchain | None = None) -> Path:
    """Render a 1080x1920 30fps H.264/AAC clip with -14 LUFS loudness and optional split-screen."""
    src = request.source_path.resolve()
    if not src.is_file():
        raise ProjectError(f"Clip source file does not exist: {src}")
    if request.end_seconds <= request.start_seconds:
        raise ProjectError("Clip end_seconds must be greater than start_seconds.")

    tools = toolchain or MediaToolchain.discover()
    out = request.output_path.resolve()
    out.parent.mkdir(parents=True, exist_ok=True)

    ass_path: Path | None = None
    if request.words or request.handle or request.game_tag:
        ass_path = out.with_suffix(".ass")
        write_clip_ass(
            request.words,
            ass_path,
            clip_start_offset=request.start_seconds,
            handle=request.handle,
            game_tag=request.game_tag,
            text_color=request.text_color,
            highlight_color=request.highlight_color,
        )

    v_filter, a_filter = build_render_filter(
        facecam=request.facecam,
        ass_path=ass_path,
        target_lufs=request.target_lufs,
    )
    duration = round(request.end_seconds - request.start_seconds, 3)

    args = [
        "-y",
        "-ss",
        f"{request.start_seconds:.3f}",
        "-t",
        f"{duration:.3f}",
        "-i",
        str(src),
        "-filter_complex",
        v_filter,
        "-map",
        "[vout]",
        "-map",
        "0:a?",
        "-af",
        a_filter,
        "-r",
        "30",
        "-c:v",
        "libx264",
        "-preset",
        "fast",
        "-crf",
        "20",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        "-movflags",
        "+faststart",
        str(out),
    ]
    tools.run_ffmpeg(args)
    if not out.is_file() or out.stat().st_size == 0:
        raise ProjectError(f"Clip render produced an empty output: {out}")
    return out
