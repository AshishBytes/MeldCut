# MeldCut — agent instructions

## Session start (required)

Before any task:

1. Read this file and `docs/PROJECT_STATE.md`.
2. Read `docs/WORKFLOW.md` for production operations and the relevant module guide before changing
   a subsystem.
3. Inspect the current implementation, manifests, configuration, tests, and working tree. Compare
   documentation with code when they disagree.
4. Check current status and completed work. Do not rebuild existing functionality or repeat a
   verified task without a reason.

## Purpose and architecture

This is a CLI-first Python 3.11+ application for reproducible vertical short-form video projects.
`studio` performs deterministic project, artifact, media, and validation operations, with an
explicit VoiceStudio local TTS adapter. Codex skills in `.agents/skills/` perform optional
AI-assisted research, script writing, fact checking, scene planning, and prompt writing. The CLI
does not call Codex or an LLM, and it does not automate Google Flow or a browser.

- `projects/`: manifest creation, workspace path safety, and pipeline status.
- `phase1/`: research, versioned script drafts, fact-check binding, approval, duration estimates.
- `phase2/`: script-bound scene plans, Flow prompt validation, manual Flow lifecycle records.
- `assets/`: append-only asset records, file hashes, technical inspection, review events.
- `budget/`: provisional estimates and manually recorded pricing, balances, and charges.
- `phase4/`: VoiceStudio local TTS, manual narration import, FFprobe inspection, explicit pending audio analysis/alignment.
- `phase5a/`: FFmpeg/FFprobe discovery, clip preparation, narration render, output validation.
- `phase5b/`: manual checksum-bound alignment and ASS generation/approval/export.
- `phase5c/`: technical final QA, frame extraction, and reports that retain manual review items.
- `integrations/`: optional PyCaps caption export and Remotion orchestration adapters; the Python CLI remains the main orchestrator.
- `cli/`: `argparse` entry point; `schemas/` and `config/` define data contracts and settings.

Projects live under `workspaces/projects/<slug>/`. The root `project.json` is the project manifest;
project artifacts use relative paths. `studio status` writes a derived snapshot to
`reports/workflow-state.json`; source artifacts remain authoritative.

## Production workflow and commands

Read `docs/WORKFLOW.md` for inputs, success criteria, and recovery at each stage. The normal flow:

1. `studio init <slug>` then put originals under `input/`.
2. Optionally use the researcher skill; validate saved packages with `studio research validate`.
3. Use the script-writer and fact-checker skills to create versioned artifacts; explicitly approve
   with `studio script approve <project> <version>`.
4. Generate narration with `studio audio generate <project>` using the running VoiceStudio desktop
   API, or import externally generated narration with `studio audio import <project> <file>`.
5. Use reels-planner and flow-prompt-generator skills; validate with `studio scenes validate` and
   `studio flow validate`.
6. Submit and download Flow clips manually. Record only confirmed actions with `studio flow`,
   register copies with `studio assets register`, and explicitly review/approve each shot.
7. Generate PyCaps word timings with `studio captions generate`, then render with
   `studio remotion render <project>`. Remotion consumes the project manifest, approved scene
   plan, registered clips, verified narration, and PyCaps provenance directly. Validate with
   `studio remotion validate`; `studio render execute <project>` remains the FFmpeg fallback.
8. Inspect next actions with `studio status <project>`.

Optional local integrations: activate `.pycaps-venv` only for PyCaps work (`.\.pycaps-venv\Scripts\Activate.ps1`); keep the existing `.venv` for Studio. PyCaps is pinned in `requirements-pycaps.txt` and handles transcription/word timestamps. Remotion lives in `remotion/`, uses exact aligned npm versions from `package.json`, and handles composition rendering. Use `studio captions status|generate` and `studio remotion status|preview|render|validate`. FFmpeg/FFprobe remain the inspection and fallback path. Google Flow remains manual.

Run `studio --help` or read `docs/COMMAND_REFERENCE.md` for exact syntax. VoiceStudio TTS is
available through its documented local API. Google Flow prompt submission, generation, and download
remain manual because no public Flow generation API contract is available to this CLI. Never
describe manual Flow work as automatic generation.

## Configuration and media requirements

Runtime dependencies are empty in `pyproject.toml`. Install Python 3.11+ and FFmpeg/FFprobe
separately. Media executable resolution is PATH first, then `MELDCUT_FFMPEG` /
`MELDCUT_FFPROBE` (with `AI_VIDEO_STUDIO_*` fallback), then `config/media-tools.json`. `config/reels-profile.json` currently
describes the fixed 1080x1920, 24 FPS, MP4/H.264/AAC profile. VoiceStudio defaults live in
`config/audio-providers.json`; environment variables override them. Local VoiceStudio uses loopback;
remote endpoints require HTTPS and an environment API key. Never put API keys in source, project
artifacts, logs, or reports.

## Artifact, asset, and recovery rules

- Preserve original inputs. Do not overwrite a draft, approval, prompt package, audio, source clip,
  render, or QA artifact; create a new version/run where the workflow requires it.
- Research stays under `research/`; original material can be under `input/research/`.
- Script drafts are sequential `scripts/draft-###.json` + `.md`; fact checks bind exact JSON bytes.
  Approval is explicit and creates immutable `scripts/approved.json`.
- Scene plans bind to the exact approved script SHA-256. Keep continuity and timeline artifacts.
- Asset manifest records are append-only. Review changes are timestamped manifest events. Register
  a manually confirmed Flow download against its generation attempt ID and verify it before approval.
- Audio binds to the current approved script checksum. FFprobe absence means unverified media; do
  not invent technical metadata. Proportional scene scaling is not speech alignment.
- Render only with all required assets and audio present and valid. Remotion uses verified
  narration duration as its composition timeline, exact PyCaps word times for captions, and
  manifest-relative clip paths. Source clip audio is muted and source aspect ratio is preserved.
  Outputs are unique; validate with FFprobe. A successful technical QA report does not prove
  subjective visual or audible quality.
- Record substantial changes, exact test results, known limitations, and next steps in
  `docs/PROJECT_STATE.md`; add meaningful changes to `docs/CHANGELOG.md`; record architectural
  changes in `docs/DECISIONS.md`. Update this file only when permanent rules or architecture change.

## Development and testing

Use the standard library unless a dependency is justified. Keep orchestration, provider adapters,
project management, rendering, and validation separate. Use typed models, safe project-relative
paths, actionable errors, atomic writes for manifests, and mocks for external operations.

```powershell
python -m unittest discover -s tests -v
python -m compileall -q src tests
```

Run tests when requested or when needed to verify an implementation. Never make real paid API calls
in ordinary tests. Do not claim verification without a successful command result.

## Decisions requiring care

- Do not move AI-assisted content generation into the Python CLI or imply an LLM is bundled.
- Do not automate Google Flow or claim generation/download without a verified provider contract and
  explicit manual evidence.
- Do not silently bypass script fact-check/approval, scene hash binding, manual Flow lifecycle,
  asset registration/review, audio checksums, or subtitle provenance.
- Keep research optional. Keep actual audio timing out of Phase 2 estimates; use it only in the
  audio/render workflow.
- Preserve existing project compatibility when adding directories or fields. Do not delete or
  migrate ignored user media as cleanup.
- Do not add rendering, audio, or dashboard responsibilities back into Phase 1.

## Known limitations

Google Flow submission/download remains manual. ASR, forced alignment, background music/SFX mixing,
and fully automatic subtitles are not implemented. Current scene timing may be proportionally
scaled to verified audio duration; semantic synchronization and visual review remain human tasks.
See `docs/PROJECT_STATE.md` for the latest verification and handoff.
