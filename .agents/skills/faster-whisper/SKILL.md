---
name: faster-whisper
description: Transcribe audio/video locally for free with SYSTRAN/faster-whisper (word-level timestamps, VAD, CTranslate2) using .pycaps-venv instead of paid ElevenLabs/Scribe APIs.
---

# Faster-Whisper (Free Local Transcription)

## Purpose and responsibilities

Use `faster-whisper` (installed in `.pycaps-venv`, Python 3.12) whenever a workflow needs fast,
free, local speech-to-text with word-level timestamps—replacing ElevenLabs Scribe or other paid
transcription APIs.

## Command

```powershell
.\.pycaps-venv\Scripts\python.exe -c "import json; from faster_whisper import WhisperModel; m = WhisperModel('small', device='cpu', compute_type='int8'); segs, _ = m.transcribe(r'<AUDIO_OR_VIDEO>', word_timestamps=True); words = [{'text': w.word.strip(), 'start_seconds': round(w.start, 3), 'end_seconds': round(w.end, 3)} for s in segs for w in (s.words or [])]; print(json.dumps(words, indent=2))"
```

## Rules

- Always use `word_timestamps=True` so sub-second gaps, pauses, and caption sync stay accurate.
- Prefer `device="cuda", compute_type="float16"` when CUDA is available, falling back to `device="cpu", compute_type="int8"`.
- Never call ElevenLabs for transcription; use `faster-whisper` (and VoiceStudio `voice` for TTS).
