"""Configurable AI clip analyzer (Gemini multimodal audio, Claude, OpenAI, or Ollama)."""

from __future__ import annotations

import base64
import json
import os
import re
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from meldcut.clipper.models import ClipAnalysis, WordTiming
from meldcut.projects.service import ProjectError
from meldcut.providers.config import AIProvidersRegistry, load_ai_providers

DEFAULT_SWEAR_WORDS = ("fuck", "shit", "bitch", "asshole", "bastard", "bc", "mc", "madarchod", "bhenchod", "chutiya")


def star_swear_words(text: str, extra_words: tuple[str, ...] = ()) -> str:
    """Mask profanity while keeping the first letter readable (e.g. f***)."""
    words = DEFAULT_SWEAR_WORDS + extra_words
    result = text
    for bad in words:
        pattern = re.compile(rf"\b{re.escape(bad)}\b", re.IGNORECASE)
        result = pattern.sub(lambda m: m.group(0)[0] + "*" * max(2, len(m.group(0)) - 1), result)
    return result


def build_clip_prompt(
    *,
    caption_language: str,
    channel_name: str,
    game_or_topic: str,
    transcript_words: list[WordTiming],
    brain_context: str = "",
) -> str:
    """Build the structured prompt for caption cleanup, speaker filtering, title, and 1-10 virality score."""
    word_list = [{"t": round(w.start_seconds, 2), "e": round(w.end_seconds, 2), "w": w.text} for w in transcript_words]
    context_block = f"\n{brain_context.strip()}\n\n" if brain_context.strip() else "\n"
    return (
        f"You are an expert short-form video editor for channel '{channel_name}'.\n"
        f"Topic/Game: {game_or_topic or 'General'}.\n"
        f"Target caption language: {caption_language}."
        f"{context_block}"
        "Analyze the clip audio/transcript and return STRICT JSON with keys:\n"
        '  "title": string (catchy, channel style, always include exact topic/game if relevant),\n'
        '  "hashtags": list of 3-6 hashtag strings,\n'
        '  "mood": one of "funny", "hype", "fail", "shock", "wholesome",\n'
        '  "score": number 1.0-10.0 ("will this perform well on Shorts/Reels/X today?"),\n'
        '  "captions": list of {"text": string, "start_seconds": float, "end_seconds": float, "speaker": "me"|"friend"|"game"} '
        "(drop game-character lines; keep spoken creator/friend lines aligned to Whisper timings).\n"
        f"Whisper words: {json.dumps(word_list)}"
    )


def _call_gemini_audio(
    *,
    model: str,
    api_key: str,
    prompt: str,
    audio_path: Path | None,
) -> dict[str, Any]:
    parts: list[dict[str, Any]] = [{"text": prompt}]
    if audio_path and audio_path.is_file() and audio_path.stat().st_size <= 15 * 1024 * 1024:
        mime = "audio/wav" if audio_path.suffix.lower() == ".wav" else "audio/mp4"
        encoded = base64.b64encode(audio_path.read_bytes()).decode("ascii")
        parts.append({"inline_data": {"mime_type": mime, "data": encoded}})

    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
    body = json.dumps({
        "contents": [{"parts": parts}],
        "generationConfig": {"responseMimeType": "application/json"},
    }).encode("utf-8")
    req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise ProjectError(f"Gemini API HTTP {exc.code}: {exc.reason}") from exc
    except urllib.error.URLError as exc:
        raise ProjectError(f"Gemini API network error: {exc.reason}") from exc

    text = payload["candidates"][0]["content"]["parts"][0]["text"]
    return json.loads(text)


def _call_ollama(*, base_url: str, model: str, prompt: str) -> dict[str, Any]:
    url = base_url.rstrip("/") + "/api/generate"
    body = json.dumps({"model": model, "prompt": prompt, "format": "json", "stream": False}).encode("utf-8")
    req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=90) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except Exception as exc:
        raise ProjectError(f"Ollama request failed: {exc}") from exc
    return json.loads(payload["response"])


def analyze_clip(
    *,
    audio_path: Path | None,
    transcript_words: list[WordTiming],
    caption_language: str,
    channel_name: str,
    game_or_topic: str = "",
    channel_id: str = "",
    brain_context: str = "",
    provider_override: str | None = None,
    model_override: str | None = None,
    registry: AIProvidersRegistry | None = None,
) -> ClipAnalysis:
    """Analyze a clip using the configured AI provider (Gemini audio-first, Ollama, etc.)."""
    reg = registry or load_ai_providers()
    route = reg.route_for("understand_audio", override_provider=provider_override, override_model=model_override)
    provider_cfg = reg.providers[route.provider]
    resolved_brain_context = brain_context
    if not resolved_brain_context and channel_id:
        from meldcut.brain.service import BrainService

        resolved_brain_context = BrainService().compose_prompt_context(channel_id, task="clipper")
    prompt = build_clip_prompt(
        caption_language=caption_language,
        channel_name=channel_name,
        game_or_topic=game_or_topic,
        transcript_words=transcript_words,
        brain_context=resolved_brain_context,
    )

    if route.provider == "gemini":
        api_key = os.environ.get(provider_cfg.api_key_env, "").strip()
        if not api_key:
            raise ProjectError(f"Missing {provider_cfg.api_key_env} in environment for Gemini clip analysis.")
        raw = _call_gemini_audio(model=route.model, api_key=api_key, prompt=prompt, audio_path=audio_path)
    elif route.provider == "ollama":
        base_url = os.environ.get(provider_cfg.base_url_env, provider_cfg.base_url).strip() or "http://127.0.0.1:11434"
        raw = _call_ollama(base_url=base_url, model=route.model, prompt=prompt)
    else:
        raise ProjectError(
            f"Provider '{route.provider}' is configured for routing; live REST adapter currently supports 'gemini' and 'ollama'."
        )

    captions: list[WordTiming] = []
    for item in raw.get("captions", []):
        speaker = str(item.get("speaker", "me"))
        if speaker == "game":
            continue
        captions.append(
            WordTiming(
                text=star_swear_words(str(item.get("text", "")).strip()),
                start_seconds=float(item.get("start_seconds", 0.0)),
                end_seconds=float(item.get("end_seconds", 0.0)),
                speaker=speaker,
            )
        )

    return ClipAnalysis(
        title=str(raw.get("title", "Untitled Clip")).strip(),
        hashtags=tuple(str(h) for h in raw.get("hashtags", [])),
        mood=str(raw.get("mood", "hype")),
        score=float(raw.get("score", 5.0)),
        caption_language=caption_language,
        captions=tuple(captions),
        provider=route.provider,
        model=route.model,
    )
