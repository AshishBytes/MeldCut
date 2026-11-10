# Changelog

## Unreleased

- Connected Remotion to approved project scene clips, verified narration, and checksum-bound PyCaps
  word timings. Added configurable caption styling, line wrapping, active-word highlighting,
  source-audio muting, scene transitions, FFprobe stream/duration validation, and a synthetic
  end-to-end render regression. FFmpeg remains the fallback renderer.
- Added optional Montreal Forced Aligner integration for detection, corpus preparation, local model
  execution, and strict TextGrid-to-Phase5B conversion. MFA remains an external dependency; no
  installation or model download is performed by Studio.

## 2026-11-10

- **Added:** Repository audit and minimal implementation plan in `docs/AUDIT.md`.
- **Added:** Persistent agent context, session-start recovery instructions, workflow guides,
  configuration/troubleshooting/structure/command reference, and decision/changelog files.
- **Added:** `studio status <project>` with a saved, artifact-derived workflow snapshot at
  `reports/workflow-state.json`.
- **Added:** New projects create `input/` and `input/research/` without making them required for
  validation of older project workspaces.
- **Fixed:** Flow shot approval now appends the linked asset review event, and rendering reads that
  effective review state while preserving immutable asset records.
- **Changed:** Successful normalized clip preparations are removed from `tmp/` after registration.
- **Fixed:** FFprobe-unavailable audio test now mocks executable discovery so its expected state is
  independent of the host machine.
- **Verification:** `python -m unittest discover -s tests -v` — 74 tests passed;
  `python -m compileall -q src tests` — passed; `.venv\Scripts\studio.exe --help` and `version` —
  passed; `git diff --check` — passed (Git printed line-ending notices only).
- **Changed:** FFmpeg/FFprobe resolution now follows the documented order: PATH, environment,
  configuration. An explicit path is checked only when PATH has no executable.
- **Fixed:** The Flow review CLI now offers only the three review states supported by its service.
- **Added:** VoiceStudio local TTS generation from the exact approved narration, with configurable
  voice/model/speed/guidance scale, sentence-aware chunking, transient retries, idempotent reuse,
  force regeneration, audio validation, and persistent failed/interrupted job records.
- **Changed:** TTS and Flow documentation now reflects actual provider support. Flow submission,
  generation, and download remain manual; the separate Gemini video API was not substituted.
- **Added:** Safe VoiceStudio environment examples and a `tts_generated` asset source.
- **Verification:** `python -m unittest discover -s tests -v` — 81 tests passed;
  `python -m compileall -q src tests` — passed; `studio audio generate --help` — passed;
  `git diff --check` — passed (line-ending notices only).
# 2026-11-10

- Added a dedicated Python 3.12 PyCaps environment and pinned official repository commit reference.
- Added brownfield Remotion source under `remotion/` with an exact-version local npm setup and vertical baseline composition.
- Added `studio captions` and `studio remotion` integration commands while preserving the existing FFmpeg renderer.
