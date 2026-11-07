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
   submission, and `studio flow review` for a human review event. The CLI never claims generation
   or download success by itself.

Phase 2 must bind scene plans to the exact approved script hash, preserve all prior versions, and
leave `actual_audio` timing unused until a later audio phase.
