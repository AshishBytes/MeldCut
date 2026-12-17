# Project state and session handoff

**Last updated:** 2026-12-17 (Asia/Kolkata)
**Development phase:** Unified AI Clipper, Reference-Driven AI Editor, and Multi-Channel/Multi-Platform Distribution integrated in-place alongside the existing CLI and web workspace.
**Last completed milestone:** Configurable AI provider routing, multi-channel registry, `-14 LUFS` loudness normalization, `studio doctor`, Live/VOD AI Clipper + 9:16 split-screen renderer, Reference-Driven AI Editor (`>= 9.7` critic gate), Multi-Platform Distribution (YouTube Shorts Private-first, Instagram Reels, X), and modular React UI pages (`web/src/pages/`).
**Current implementation status:** Research, script approval, scene planning, Flow prompt/lifecycle,
asset management, VoiceStudio/manual audio, versioned Remotion music/SFX mixes, PyCaps caption timing
correction and styling, FFmpeg rendering, subtitles, technical QA, and Remotion rendering are implemented. Flow
generation/download remain manual because no public Google Flow API contract is available to this
CLI.
**Current active task:** Expand the web MVP toward the remaining timeline, research, and customization
requirements while preserving existing production invariants. Google Flow generation and download
remain manual.
**Next recommended task:** Add broader browser acceptance coverage, then continue the full nonlinear
timeline and advanced workflow gaps.

## Current project status

The deterministic CLI and staged artifact workflows are usable. Research remains optional. Script
approval, scene validation, manual Flow lifecycle, VoiceStudio/manual audio, FFmpeg rendering,
subtitles, and technical QA have integrity checks. Narration generation is available through the
VoiceStudio local API. The fully automated “prepare narration + TTS + batch generate Flow clips”
path is not complete because Google Flow does not publish a generation API contract for this CLI.
The render stage runs as one command after reviewed clips and verified narration are available.

`studio status <project>` derives stage status, timestamps, errors, and output paths from authoritative
artifacts and saves a current view at `reports/workflow-state.json`. Refresh the snapshot by running
the command; it is not an independent source of truth.

The browser workspace starts on Windows with `start.bat` and opens `http://127.0.0.1:8766`. It calls
existing Python services and reads the existing GPS project in place. It now supports manual browser
citation entry and a claim-by-claim review that writes a new exact-hash-bound script version without
changing its source draft. Its supported scope and remaining gaps are maintained in
`docs/web-app/IMPLEMENTATION_STATUS.md`; the timeline editor remains sequence-based, while Audio
Studio now supports reviewed, versioned music/SFX mixes. Caption styles can be saved into a shared
local preset library and applied to other projects. Research generation, advanced effects, and
render customization are not yet complete.
For remote testing, `share.bat` can bridge the loopback server through an installed ngrok or
Cloudflare Tunnel client; ngrok can use temporary basic authentication through environment variables.
The tunnel is temporary and the current app has no built-in authentication.

## Completed work

- Audited Python modules, CLI routes, schemas, configuration, skills, tests, sample project
  artifacts, README, and repository layout. Findings and a minimal plan are in `docs/AUDIT.md`.
- Preserved the phased architecture and existing project compatibility.
- Added `input/` and `input/research/` to new projects without making them required for validation of
  existing workspaces.
- Added `studio status <project>` and persistent workflow snapshots.
- Connected Flow shot approval to an append-only asset review event. Render selection now reads the
  effective review event and still checks asset validation and checksums.
- Removed successfully registered normalized temporary MP4s after render preparation.
- Made the missing-FFprobe test deterministic by mocking executable discovery.
- Added regression coverage for status persistence, stale QA exclusion, Flow asset review events,
  missing render clips, failed render preflight, final audio/video profile validation, and PATH-first
  media executable resolution.
- Created `AGENTS.md`, `docs/PROJECT_STATE.md`, `docs/WORKFLOW.md`, `docs/DECISIONS.md`,
  `docs/CHANGELOG.md`, `docs/GETTING_STARTED.md`, `docs/COMMAND_REFERENCE.md`,
  `docs/CONFIGURATION.md`, `docs/RESEARCH_WORKFLOW.md`, `docs/TROUBLESHOOTING.md`, and
  `docs/PROJECT_STRUCTURE.md`.
- Integrated the documented VoiceStudio local `/v1/audio/speech` API as `studio audio generate`.
  It reads only explicitly approved narration, binds output to exact script bytes, supports model,
  voice, speed, language, and guidance scale, chunks at the documented input limit, retries transient
  failures, reuses a matching verified result, preserves forced generations, and records job errors.
- Registered TTS outputs as project assets; verified duration/codec/sample rate/channels with
  FFprobe. Uninspectable output is preserved but generation exits unsuccessfully and status reports
  attention required. API credentials are environment-only.
- Updated agent instructions, CLI/configuration/operation guides, `.env.example`, architectural
  decision records, changelog, and audit follow-up for VoiceStudio and Google Flow support.
- Added mocked TTS coverage for request shape, retries, long-script chunk combination, failures,
  checksum-bound reuse, force regeneration, and uninspectable output preservation.
- Installed official PyCaps `0.3.0` from commit `e2d36edfa08e3307d65b15bb20f17399dc2c9b40` in
  repository-local `.pycaps-venv` (Python 3.12), including Playwright Chromium. Added
  `studio captions status|generate`, exporting PyCaps word-level timing JSON without a duplicate
  caption video.
- Installed aligned Remotion `4.0.542` packages and added a 1080x1920/24 FPS `StudioVertical`
  composition under `remotion/`, plus `studio remotion status|preview|render|validate`.
- Connected `studio remotion render <project>` to the validated project timeline: approved clips are
  selected in scene-plan order, verified narration is authoritative for composition duration,
  source clip audio is muted, source aspect ratio is preserved, and cut/fade transitions avoid
  timeline gaps. PyCaps JSON is checksum-bound to the narration and provenance is retained.
  Caption styling supports position, colors, word highlighting, grouping, and line wrapping through
  `remotion/caption-style.json`.
- Added a synthetic end-to-end Remotion regression using local WAV/MP4 assets and a real render;
  it validates 1080x1920/24 H.264/AAC output and narration-duration matching.
- Added an optional, dependency-free MFA integration boundary under `phase5b`: MFA detection,
  project-local WAV/TXT corpus preparation, conservative local-model execution, long/short Praat
  TextGrid conversion, exact approved-token mapping, checksum binding, sentence coverage, and
  explicit human-review notes. MFA was not installed and no production alignment was run.
- Added `docs/web-app/architecture.md`, `feature-mapping.md`, `implementation-roadmap.md`, and a
  maintained status handoff describing the browser application's real capabilities and gaps.
- Added a FastAPI API beside the CLI for project management, research/script artifacts, VoiceStudio,
  scenes, Flow prompts/lifecycle, media and review, PyCaps caption operations, timeline edits,
  Remotion render/validation, exports and diagnostics. Routes call services directly.
- Added a browser scene editor that builds or versions a plan from an explicitly approved script,
  checks exact narration coverage and script hash, versions its visual details, and appends its style
  reference without replacing existing continuity records. Added deterministic Flow prompt drafts
  from validated shots; users review/edit them before manual generation.
- Added persistent SQLite web jobs with progress/event streaming, a React/TypeScript workspace shell,
  and a Windows `start.bat` startup entry point.
- Preserved the GPS project UUID and existing artifacts on browser reads; the web integration check
  covers its nine shots, narration, ten assets, prior render, and artifact bytes.
- Added browser citation entry and claim-by-claim fact-check editing. The API checks registered source
  IDs, writes a review report against a new immutable script copy, and applies the existing explicit
  approval rules. Unknown evidence IDs are rejected without creating a partial script version.
- Fixed Script Studio autosave for loaded versions by accepting its stored version metadata; added a
  browser verification that the existing GPS draft now reports `Autosaved`. Exclusive web artifact
  writes now avoid replacing a file won by a concurrent request.
- Browser project status recognizes the existing GPS MP4 as rendered after profile validation while
  keeping the missing versioned QA report pending; it does not mutate the manifest or CLI status
  snapshot.
- Prevented web project opens from writing `reports/workflow-state.json`. Flow prompt edits now reset
  lifecycle state per prompt version while retaining earlier approval and attempt history.
- The browser MVP does not meet the requested full-platform definition of done: no bundled AI
  research/script/scene generation, full multitrack visual timeline, arbitrary graphics/effects,
  configurable render profile, or publishing integration. Music/SFX has basic reviewed Remotion mix
  support; ducking and loudness processing remain unavailable. See
  `docs/web-app/IMPLEMENTATION_STATUS.md`.

## Pending work by priority

### Critical

- One-command Google Flow clip generation remains unavailable: official Flow docs describe the web
  app, and the available Gemini video API is a separate product. A public Flow generation contract
  or user selection of a different provider is required before implementing a clip-generation
  adapter.

### High

- Run the first real MFA alignment for `how-does-gps-work` after separately installing MFA and
  compatible local English dictionary/acoustic models; inspect technical terms and approve the
  resulting alignment before subtitle generation.

- Add a complete FFmpeg integration test using synthetic local clips/audio, covering mixed inputs,
  duration behavior, stream validation, output checksum, and interruption/resume.
- Decide whether project output profiles should become truly configurable. Today `reels-profile.json`
  documents current fixed values while model validation and rendering keep matching defaults in
  code.
- Define whether narration timing should be semantically aligned before scenes or continue using
  verified audio duration scaling plus manual subtitle alignment.
- Perform human audiovisual review of the Remotion output for caption visibility, semantic scene
  sync, transitions, black frames, and audio quality. Technical validation does not establish these.

### Medium

- Extend basic music/SFX rendering with side-chain/ducking and loudness/clipping analysis where a
  measured implementation can be validated.
- Add a schema for `reports/workflow-state.json` if external tools begin consuming the snapshot.
- Review style/lint consistency in dense existing CLI/render/budget modules without changing
  behavior.
- Legacy root `script/`, `fact-check/`, empty `.gitkeep` placeholder packages, and sample workspace files
  in `workspaces/projects/how-does-gps-work/` were cleaned from repository tracking (`workspaces/` remains
  local-only via `.gitignore`).

### Low

- Add additional worked examples for non-Flow asset sources after renderer support exists.
- Add optional subtitle export and profile presets only after user requirements are settled.

## Known bugs and limitations

| Issue | Affected area | Status / reproduction | Proposed direction |
|---|---|---|---|
| Google Flow clip generation is manual. | `phase2/`, Flow skills/config | CLI tracks manual prompt submission/download/review; no public Flow generation API contract is available. | Add only after a supported official contract or explicit alternate provider choice. |
| VoiceStudio has not been verified against a live desktop app in this environment. | `phase4/providers.py`, local VoiceStudio | Mocked API tests pass; local health check timed out because VoiceStudio was not running. | Start VoiceStudio and run `studio audio provider test <project>`. |
| Music/SFX mix is basic. | `phase5a/audio_mix.py`, Remotion composition | Reviewed tracks support source trim, offset, gain, fades, mute and loop; no ducking, loudness analysis or waveform editing. | Add measured side-chain and loudness controls with render validation. |
| Timing is not semantic alignment. | `phase2/`, `phase4/`, `phase5a/` | Verified audio duration scales scene timing; exact word/sentence alignment remains unavailable. | Use verified/manual alignment; never infer speech timing proportionally. |
| Render profile configuration is partly descriptive. | `config/reels-profile.json`, `projects/models.py`, `phase5a/models.py` | Runtime currently fixes 1080x1920/24fps/MP4/H.264/AAC in validated defaults. | Make it dynamic only with compatible project/schema/version handling. |
| Status is refreshed on demand. | `projects/status.py` | `studio status` writes a snapshot; other CLI commands do not update it automatically. | Run status after work; integrate event updates only if a single ledger is later required. |
| Some old sample paths coexist. | GPS sample workspace, root `script/`/`fact-check/` | Legacy and versioned artifact directories coexist; runtime media is ignored. | Keep paths intact until an explicit migration is designed. |
| OCR, visual quality, caption semantics, and black-frame review are manual. | `phase5c/` | QA output lists human checks separately. | Keep manual checklist unless a verified local analysis tool is added. |

## Architectural decisions

Active decisions are recorded in `docs/DECISIONS.md`. In brief: keep CLI deterministic and
provider-neutral; keep research optional; require manual evidence for Flow success; bind outputs to
exact hashes; keep asset registration append-only with review events; derive status snapshots from
authoritative artifacts; and preserve originals while removing successful temporary preparations.

## Verification history

- **Caption presets and pagination (2026-11-11):** Added a schema-validated shared caption preset
  store with create, update, list and cross-project apply controls, plus a saved-preset view and
  50-word pagination in Captions Studio. `.venv\\Scripts\\python.exe -m unittest discover -s tests -v`
  ran 103 tests; all passed. The targeted preset API regression, `npm run web:build`, Python
  compilation and `git diff --check` passed. The GPS caption editor loaded its existing source timing
  in the browser without saving changes to the project.
- **Web audio and captions (2026-11-11):** Added reviewed, immutable music/SFX tracks to Audio Studio
  and Remotion with offset, source trim, gain, fades, mute and loop. Caption words can be corrected
  into new narration-checksum-bound versions while preserving their PyCaps source. `npm run
  web:build`, Python compilation, `git diff --check`, and the full 102-test suite passed. The
  synthetic Remotion render includes a reviewed looping music track and consumes the newest edited
  caption artifact; FFprobe validation passed. Browser audio uploads preserve safe original
  filenames. Audio Studio and GPS overview were checked in the browser; GPS source artifacts remain
  unchanged.
- **Browser MVP (2026-11-10):** `npm run web:build` and
  `.venv\\Scripts\\python.exe -m compileall -q src tests` passed. The full suite ran 99 tests; all
  passed. GPS read-only integration checked existing project artifacts. A browser check showed the
  existing `remotion-final-002.mp4` with playback/download controls. A non-failing Starlette warning
  notes the current `httpx` TestClient integration is deprecated.
- **Web runtime:** Uvicorn served the app at `http://127.0.0.1:8766`; `/api/health` returned ready,
  and the browser rendered the dashboard and existing GPS project view. Port 8765 was already used
  by a separate local media fixture, so the startup entry uses 8766.

- **Baseline:** `python -m unittest discover -s tests -v` ran 67 tests; 66 passed and the
  missing-FFprobe test failed because it did not mock FFprobe discovery on a machine where FFprobe is
  installed.
- **Targeted post-change:** `python -m unittest tests.test_phase5a tests.test_phase2 tests.test_status -v`
  ran 23 tests and passed.
- **Final suite:** `python -m unittest discover -s tests -v` ran 74 tests; all passed.
- **Compilation:** `python -m compileall -q src tests` passed.
- **CLI:** `& .\\.venv\\Scripts\\studio.exe --help` and `& .\\.venv\\Scripts\\studio.exe version`
  passed. Bare `studio` was not on this shell's PATH because the venv was not activated; the
  documented activation step exposes it.
- **Whitespace:** `git diff --check` passed; Git emitted only configured LF-to-CRLF notices.
- **Manual integration:** No new full FFmpeg render or audiovisual review was run. Unit tests mock
  FFmpeg/FFprobe and provider behavior where appropriate.
- **External APIs:** No paid or provider API calls were made.
- **Manual audiovisual review:** Not performed; caption visibility, semantic sync, transitions,
  black frames, and audio quality remain manual review items.
- **Provider follow-up suite:** `python -m unittest discover -s tests -v` ran 81 tests; all passed.
- **Provider follow-up compilation:** `python -m compileall -q src tests` passed.
- **CLI help:** `& .\\.venv\\Scripts\\studio.exe audio generate --help` passed and shows the implemented options.
- **VoiceStudio live check:** A read-only loopback health request timed out because no local VoiceStudio
  service was listening. No TTS job or paid API call was made.
- **Flow integration:** No Flow request/download was made; direct automation remains unavailable.
- **PyCaps:** import and CLI passed; a local narration smoke test using the `tiny` faster-whisper
  backend produced 119 word timestamps in a temporary JSON file.
- **Remotion:** `remotion versions` reported all packages on `4.0.542`; TypeScript compilation
  passed. `python -m unittest tests.test_remotion -v` performed a real synthetic two-clip render
  with verified WAV narration and PyCaps-bound word timings; FFprobe validation passed for a
  2.0-second, 48-frame, 1080x1920, 24 FPS, H.264/AAC MP4. No populated user project was present
  under `workspaces/projects`, so no real project render or audiovisual review was claimed.
- **Existing regression suite:** `python -m unittest discover -s tests -v` ran 81 tests; all passed.
  Compilation and `git diff --check` passed.
- **Whitespace:** `git diff --check` passed; Git emitted configured LF-to-CRLF notices only.

## Last session handoff

- **Date/time:** 2026-11-10 13:00 Asia/Kolkata.
- **Changed:** Connected Remotion to manifest-bound approved clips, verified narration, and
  checksum-bound PyCaps word timings. Added configurable captions, source-audio muting, fade/cut
  transitions, public-directory media serving, and stream/duration validation. Preserved the
  FFmpeg fallback and manual Google Flow lifecycle.
- **Verified:** Full suite (82 tests), TypeScript compilation, Python compilation, synthetic
  two-clip full Remotion render, FFprobe validation, and `git diff --check` passed.
- **Limited:** No populated project exists under `workspaces/projects` in this checkout, so the
  synthetic render is the only full render performed. Human audiovisual review remains pending.
- **Incomplete:** One-command Google Flow clip generation; manual Flow UI generation/download remain
  required. No credentials are configured in the repository.
- **Incomplete:** Human review of caption visibility, semantic scene sync, transitions, black frames,
  and audio quality. One-command Google Flow clip generation remains unavailable.
- **Next steps:** Run `studio captions generate` and `studio remotion render <project>` for the first
  populated project, then review the output before calling it production-ready.
