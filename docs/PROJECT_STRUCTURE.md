# Project structure

Each project has one `project.json` manifest at its root. Run `studio init <slug>` to create a
workspace without overwriting an existing one. The initialized layout is:

```text
workspaces/projects/<slug>/
  project.json
  input/
    research/                 # User-provided source material (new projects)
    original-script.md        # User-supplied original; create this file
    clips/                    # Optional incoming manual Flow downloads; create when needed
    voiceover.wav             # Optional incoming TTS/manual recording; create when needed
  research/
    research.json             # Optional normalized research artifact
    sources.json              # Optional normalized source registry
    notes.md                  # Optional readable notes
  scripts/
    draft-001.json            # Versioned Codex-assisted draft
    draft-001.md
    fact-check-001.json       # Exact draft-byte hash binding
    approved.json             # Immutable explicit approval
  scenes/
    scene-plan-001.json       # Versioned plan bound to approved script SHA-256
    continuity.json
    timeline-estimate.json
  flow/
    prompts-001.json          # Versioned manual Flow package
    prompts-001.md
    generation-log.json       # Manual submission/download/review lifecycle
  assets/
    manifest.json             # Append-only registration and review events
    generated/<shot-id>/      # Unique registered video copies and derivatives
    audio/                    # Imported narration/music/SFX asset copies
    references/
    stock/
    motion-graphics/
    thumbnails/
  audio/
    manifest.json             # Generated/imported audio bound to approved script checksum
    generation-log.json       # VoiceStudio job status, output path, errors, and settings
  subtitles/
    alignments/
    generated/
  renders/                    # Render/preparation manifests (created as needed)
  outputs/                    # Unique final MP4 files
  tmp/                        # Temporary FFmpeg inputs; successful preparations are cleaned up
  qa/                         # Unique machine-readable QA runs and frame folders
  reports/                    # Human-readable QA reports and workflow-state snapshot
  logs/
  budget/                     # Optional project estimates and manual charges
```

## Authoritative paths and copies

- Keep the supplied original in `input/`; generated narration drafts are under `scripts/`.
- `scripts/approved.json` is the narration authority for downstream scene/audio artifacts.
- Scene plans and prompt packages are versioned. Do not replace prior versions.
- Downloaded Flow clips may be held in `input/clips/`; `studio assets register` makes a unique,
  project-owned copy and records a SHA-256. The incoming source remains unchanged.
- Generated/imported narration is copied into `assets/audio/`; `audio/manifest.json` binds it to
  approved script bytes. VoiceStudio job history is in `audio/generation-log.json`.
- Render outputs use unique IDs under `outputs/`; `renders/render-<id>.json` stores provenance,
  state, checks, and hash. QA reports refer to render IDs.
- `reports/workflow-state.json` is a derived status snapshot. Manifests and versioned artifacts are
  authoritative.

## Existing repository-level sample paths

The repository also has root-level `script/` and `fact-check/` sample/reference artifacts. They are
not the active manifest locations for a production project; use `workspaces/projects/<slug>/scripts/`
for new work. The existing GPS sample workspace contains legacy `script/` paths alongside the
versioned `scripts/` paths, plus historical `raw-clips/` and ignored working media. Do not delete or
bulk-migrate those user files during routine work.

## Files outside project workspaces

- `.agents/skills/`: reusable instructions for Codex-assisted research/script/fact-check/scene/Flow
  prompt tasks.
- `schemas/`: machine-readable validation contracts.
- `config/`: shared media/subtitle/provider/pricing configuration.
- `tests/`: offline tests using local temporary projects and mocks.
- `remotion/` and several package subfolders containing only `.gitkeep` are placeholders, not active
  implementations.
# Optional integration paths

The repository root `remotion/` contains the brownfield Remotion entry point and composition source. Each project may contain `captions/` for generated timing JSON and `remotion/inputs/` for small composition-input JSON; media remains in the existing project asset/audio folders and is not duplicated. `.pycaps-venv/` and `node_modules/` are local tool installations, not project artifacts.
