# AI Video Studio Agent Workflow

## Architecture

This is a CLI-first Python application. `projects/` owns project manifests and safe workspace
paths. `phase1/` owns deterministic research, script, fact-check, storage, and duration artifacts.
Codex skills in `.agents/skills/` perform AI-assisted research and writing; the Python CLI does not
invoke Codex or require an LLM API.

## Phase 1 workflow

1. Initialize and validate a project with `studio init` and `studio validate`.
2. Ask Codex to use `.agents/skills/researcher/SKILL.md`, then save research artifacts under
   `research/` and run `studio research validate <project>`.
3. Ask Codex to use `.agents/skills/script-writer/SKILL.md`, then save `scripts/draft-001.json` and
   `scripts/draft-001.md` (or the next unused version).
4. Ask Codex to use `.agents/skills/fact-checker/SKILL.md`, then save the matching
   `scripts/fact-check-001.json` with the SHA-256 of the exact draft JSON bytes, and validate it.
5. Revise only by creating a new draft version. Set a draft to `awaiting_approval` only after
   fact-checking and review.
6. Run `studio script approve <project> <version>` for explicit user approval. This creates the
   immutable `scripts/approved.json` artifact and never silently edits an earlier draft.

## Artifact rules

Research uses `research/research.json`, `research/sources.json`, and optional `research/notes.md`.
Scripts use sequential `draft-###` JSON/Markdown pairs. Fact-checks use
`fact-check-###.json` and bind to the exact draft content with `script_sha256`. Reports belong in
`reports/`. Keep relative paths, source IDs, uncertainty, and revision history intact. Do not store
credentials in any artifact.

## Phase 1 to Phase 2 handoff

After Phase 1 approval, Phase 2 may consume `scripts/approved.json`, research references, and
fact-check results for scene planning. Do not add scene planning, Flow prompts, audio, rendering,
or dashboard behavior to Phase 1.

## Phase 2 workflow

1. Ask Codex to use `.agents/skills/reels-planner/SKILL.md` with the approved script and research.
2. Save versioned `scenes/scene-plan-###.json`, `scenes/continuity.json`, and
   `scenes/timeline-estimate.json`; validate with `studio scenes validate <project>`.
3. Ask Codex to use `.agents/skills/flow-prompt-generator/SKILL.md` with the validated scene plan.
4. Save versioned `flow/prompts-###.json` and validate with `studio flow validate <project>`.
5. Submit prompts to Google Flow manually. Use `studio flow record` only for a manually confirmed
   submission. Advance confirmed lifecycle states with `studio flow transition` and use
   `studio flow review` for human review events. The CLI never claims generation or download
   success by itself.

Phase 2 must bind scene plans to the exact approved script hash, preserve all prior versions, and
leave `actual_audio` timing unused until a later audio phase.

## Phase 3 workflow

Assets are append-only records in `assets/manifest.json`; originals are preserved and registered
copies use unique names under type-specific asset folders. Register a confirmed Flow download with
its generation attempt ID using `studio assets register`, then validate it. Registration alone does
not change the Flow lifecycle. A shot cannot be approved until its downloaded Flow asset is
registered and validated.

Flow budgets are provisional until actual narration exists. Pricing is configuration, not code;
unverified entries never produce authoritative totals. Use `studio budget estimate`, `show`,
`report`, `pricing`, `set-balance`, and `record-charge`. Balances and actual charges are manual.
Never store credentials or claim Flow generation/download success without a manual confirmation.

Rendering and audio integration are implemented in the later phase sections below. Flow automation
and dashboard work remain deferred.

## Phase 4 audio workflow

Manual narration is imported with `studio audio import <project> <file>` and copied into the
project asset registry without overwriting the original. Audio artifacts bind to the exact approved
script JSON checksum. `studio audio inspect`, `validate`, `analyze`, `align`, and `timeline` expose
technical metadata and explicit pending states.

FFprobe is inspection-only. If it is unavailable, duration and codec metadata are not invented and
the artifact cannot be technically validated. No verified local speech recognizer or forced-aligner
is installed in this repository, so analysis and word-level alignment remain pending. The
VoiceStudio adapter is deliberately unconfigured because no local API contract was documented.

## Phase 5A rendering workflow

Use `studio render inspect` to verify registered video assets with real FFprobe, then `timeline` to
bind approved scene-plan shots to approved assets and verified narration timing. `prepare` creates
normalized 1080x1920/24fps H.264 derivatives without embedded clip audio. `execute` maps the Phase 4
narration to those clips and records an immutable-source render manifest. Outputs are unique and are
validated with FFprobe after rendering.

Executable discovery uses PATH first, then `AI_VIDEO_STUDIO_FFMPEG`/`AI_VIDEO_STUDIO_FFPROBE`, then
the editable `config/media-tools.json`; no paths are hardcoded. Subtitles, Remotion, publishing,
Automatic speech recognition and forced alignment remain unavailable unless a verified local engine
is installed. Phase 5B uses manually supplied, checksum-bound timestamps and one authoritative ASS
artifact. Use `studio subtitles import-alignment <project> <audio-id> <file>` with exact current
audio/script checksums, then `studio subtitles generate`, review, and explicitly approve it. The
`studio render execute --subtitles` option requires that approved current ASS artifact and records
its provenance. Never treat proportional scene timing as speech alignment. Remotion, publishing,
Flow automation, and dashboard work remain deferred.

## Phase 5C final QA workflow

`studio subtitles export-ass <project> [--subtitle-id ID] [--destination relative/path.ass]` creates
a new checksum-verified copy inside the project and refuses overwrites. For a completed render use
`studio qa inspect`, `studio qa validate`, `studio qa frames`, and `studio qa report`. Frames are
stored under unique `qa/<run-id>/` directories. Reports separate automated media checks from manual
visual review. OCR, glyph correctness, and semantic subtitle synchronization remain manual checks.
