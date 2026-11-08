from __future__ import annotations

import os
import shutil
from pathlib import Path

from ai_video_studio.projects.service import ProjectError


def _font_candidates() -> dict[str, Path]:
    result: dict[str, Path] = {}
    locations = [Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts",
                 Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "Windows" / "Fonts"]
    for location in locations:
        if location.is_dir():
            for file in location.iterdir():
                if file.suffix.lower() in {".ttf", ".otf", ".ttc"}:
                    result[file.stem.casefold()] = file
    # Common Windows family aliases. Registry/font metadata is preferred when available.
    aliases = {"arial": "arial", "segoe ui": "segoeui", "mangal": "mangal",
               "nirmala ui": "nirmala", "noto sans devanagari": "notosansdevanagari"}
    for family, stem in aliases.items():
        for key, path in list(result.items()):
            if stem in key:
                result[family] = path
    try:
        import winreg
        for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
            key_path = r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Fonts"
            with winreg.OpenKey(hive, key_path) as key:
                for index in range(winreg.QueryInfoKey(key)[1]):
                    name, value, _ = winreg.EnumValue(key, index)
                    family = name.split("(", 1)[0].strip().casefold()
                    candidate = Path(value)
                    if not candidate.is_absolute():
                        candidate = locations[0] / candidate
                    if candidate.is_file():
                        result[family] = candidate
    except (OSError, ImportError):
        pass
    return result


def resolve_font(requested: str, fallbacks: list[str] | None = None) -> dict[str, str]:
    candidates = _font_candidates()
    names = [requested, *(fallbacks or [])]
    for index, name in enumerate(names):
        key = name.casefold().strip()
        path = candidates.get(key)
        if path is None:
            path = next((value for family, value in candidates.items() if key in family or family in key), None)
        if path is not None:
            return {"requested": requested, "selected": name, "path": str(path), "fallback_used": str(index > 0)}
    raise ProjectError(f"Configured subtitle font is unavailable and no fallback was found: {', '.join(names)}")
