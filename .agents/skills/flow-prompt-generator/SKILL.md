---
name: flow-prompt-generator
description: Generate actionable per-shot Google Flow prompt packages for manual submission.
---

# Flow Prompt Generator

## Purpose

Turn a validated scene plan into a structured prompt package for manual Google Flow submission.
This skill does not automate a browser, call a Flow API, or claim that a clip was generated.

## Inputs

- Validated versioned scene plan.
- Continuity registry and shot plan.
- Visual references.
- Reels profile.

## Workflow

1. Validate the scene plan before writing prompts.
2. Create exactly one prompt per shot that is marked `flow_generated`.
3. Describe subject, environment, action, framing, camera movement, lighting, atmosphere, style,
   aspect ratio, and continuity instructions concretely.
4. Keep one clear visual action per short shot and avoid contradictory instructions.
5. Add a negative prompt/exclusions field where it prevents common errors; avoid unnecessary text
   inside generated footage.
6. Preserve the shot's importance, quality tier, duration estimate, and continuity IDs.
7. Leave model, resolution, and generation mode null unless verified by the current Flow interface
   or user-provided configuration. `9:16` is the project output profile; it is not proof of a Flow
   parameter being supported.
8. Save `flow/prompts-###.json` and a readable `flow/prompts-###.md` without overwriting earlier
   packages.
9. Run `studio flow validate <project>`.

## Output requirements

Follow `schemas/flow-prompts.schema.json`. The package must identify the exact scene-plan ID and
version and contain exactly one prompt for each shot. Use manual statuses such as `planned` or
`ready_for_flow`; never use `generated` or `downloaded` without user/file confirmation.

## Interaction with other skills

Consume Reels Planner output. Its prompts are handed to the user for manual Flow submission. Flow
status is tracked by the CLI; this skill does not retry rejected shots or edit approved media.
