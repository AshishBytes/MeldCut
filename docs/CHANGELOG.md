# Changelog

## Unreleased

- **Changed (2026-12-17):** Rebranded **AI Video Studio** to **MeldCut** (`meldcut` Python package &
  CLI with `studio` / `ai_video_studio` compatibility shims, `MELDCUT_*` env vars with legacy
  fallback, `meldcut-remotion` npm package keeping `StudioVertical`, `meldcut-theme` fallback,
  geometric SVG/PNG/ICO brand assets under `web/public/branding/`, updated Vite proxy `8766`,
  and `docs/BRANDING.md` + `docs/MIGRATION_TO_MELDCUT.md`).
- **Added (2026-12-17):** Transformed `ai-video-studio` in-place with configurable AI providers
  (`config/ai-providers.json`), multi-channel registry (`config/channels.json`), `-14 LUFS` loudness
  normalization, `studio doctor` / `/api/doctor`, Live & VOD AI Clipper (`src/ai_video_studio/clipper/`,
  OBS WebSocket/Replay Buffer, Shout/Chat/Hotkey triggers, `yt-dlp` VOD ingest, pause-snapped cuts,
  9:16 split-screen FFmpeg rendering), Reference-Driven AI Editor (`src/ai_video_studio/editor/`,
  `STYLE_RULES.md`, `references/NOTES.txt`, `>= 9.7/10` critic gate), Multi-Platform Distribution
  (`src/ai_video_studio/publishing/`, YouTube Shorts Private-first, Instagram Reels, X), and modular
  React pages (`web/src/ui.tsx`, `web/src/pages/ClipperPage.tsx`, `AIEditorPage.tsx`,
  `DistributionPage.tsx`).
- **Added:** Local React/FastAPI browser workspace with project lifecycle, artifact inspection and
  editing flows, a validated script-bound scene editor, deterministic Flow prompt drafts, persisted
  web jobs, media/review, supported caption styling, timeline cut/fade edits, Remotion render/export,
  and a Windows `start.bat` entry point. The CLI and authoritative
  project artifacts remain in place; Flow generation and unsupported AI/audio/editing features are
  not presented as automatic capabilities.
- **Fixed:** Opening a project through the web status API no longer writes its workflow snapshot.
  Flow prompt edits now start a new lifecycle per prompt version while retaining earlier attempts
  and approvals. Remotion props inputs use unique names when the existing project props artifact is
  already present.
- **Added:** Browser entry for citation references and claim-by-claim manual fact-check review.
- **Added:** A persistent shared caption preset library with validated create/update operations,
  duplicate-name protection, cross-project apply controls, and a visible preset list.
- **Improved:** Large PyCaps word timing files now show 50 editable words per page.
- **Added:** `share.bat` and a PowerShell helper for temporary ngrok or Cloudflare Tunnel sharing,
  optional ngrok basic authentication via environment variables, and a more reliable existing-server
  check in `start.bat`.
- **Fixed:** `share.bat` now resolves per-user `cloudflared.exe` installations correctly, including
  email-protected Quick Tunnels, and uses HTTP/2 for networks that block Cloudflare QUIC.
  Evidence source IDs are validated, review reports bind to exact script bytes, and the source draft
  remains unchanged while a new review version is created for approval.
- **Added:** Versioned music/SFX mix editing in Audio Studio. Uploaded audio is registered as a
  project asset, reviewed explicitly, then saved as a narration-bound mix consumed by Remotion with
  source trim, track offset, gain, fades, mute and optional looping. Preflight rechecks approval,
  checksum, inspected audio stream and timing bounds.
- **Fixed:** Browser media registration now keeps a sanitized original upload filename in the asset
  history instead of exposing the random temporary staging name.
- **Added:** Caption word text and timing correction in the browser. Saving creates a new immutable
  version bound to the exact narration checksum, labels edited ASR provenance, and becomes the
  current Remotion caption source without replacing the original PyCaps output.
- **Fixed:** Script editor buffers loaded from existing versions now accept their web metadata during
  autosave. New exclusive artifact writes use an atomic same-directory link so concurrent writes
  cannot replace an artifact created by another request.
- **Changed:** Browser project status now recognizes legacy MP4 outputs that pass current profile
  validation. It marks the render available while leaving final QA pending when no versioned report
  exists; existing manifests and workflow snapshots remain untouched.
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
