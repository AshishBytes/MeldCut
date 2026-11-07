---
name: reels-planner
description: Convert an approved short-form script into adaptive narrative sections and shot plans.
---

# Reels Planner

## Purpose

Create a source-grounded, adaptive scene plan from an approved Phase 1 script. This skill plans
narrative sections and individual shots; it does not render video or submit anything to Google Flow.

## Inputs

- `scripts/approved.json` and its exact content hash.
- Validated research package.
- Language, audience, tone, and the Reels profile.
- Optional visual references.

## Workflow

1. Read the approved narration in its original order and identify meaningful narrative boundaries.
2. Divide it into sections by narrative purpose, not arbitrary word counts.
3. Split sections into only the shots needed to communicate the idea clearly.
4. Map every narration passage to one or more shots without inventing timestamps.
5. Estimate a continuous timeline from the approved script duration estimate; record timing
   confidence and boundary reasons.
6. Score every shot from 1–10 using narrative importance, visual complexity, recognizable subjects,
   detail, continuity, screen time, and emotional impact.
7. Assign tier A for 9–10, B for 6–8, or C for 1–5. Keep resolution/model configurable.
8. Create stable continuity IDs only for recurring characters, objects, or locations that narration
   actually requires.
9. Classify each shot's type and asset source; use generated video only where it adds value.
10. Save a versioned scene plan, `scenes/continuity.json`, and `scenes/timeline-estimate.json`.
11. Run `studio scenes validate <project>`.

## Output requirements

Follow `schemas/scene-plan.schema.json` and `schemas/continuity.schema.json`. Use
`timing_basis: estimated_script`; `actual_audio` is reserved for a future phase. Bind the plan to
the exact approved script with `script_content_sha256`. Ensure shot order is contiguous, durations
are positive, the timeline has no gaps or overlaps, and concatenated shot narration covers the
approved script.

## Quality and safety

Do not force equal shot durations, exact word timestamps, or unnecessary clips. Do not modify the
approved script. If timing is uncertain, state why. Reject stale or missing approved scripts and
ask for review rather than planning from a draft.

## Interaction with other skills

Consume Researcher and Script Writer artifacts. Produce input for Flow Prompt Generator. Do not
generate Flow prompts, claim generation success, or approve a script.
