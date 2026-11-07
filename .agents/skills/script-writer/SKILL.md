---
name: script-writer
description: Write source-grounded short-form narration drafts with adaptive duration estimates.
---

# Script Writer

## Purpose and responsibilities

Script Writer turns an approved research package or user-provided script into a clear, engaging
short-form narration draft while preserving factual context. It does not invent facts and does
not claim that the CLI invoked an AI runtime.

## When to use

Use after research is available, or when the user explicitly supplies an existing script for
revision. Invoke it from Codex by asking Codex to use the `script-writer` skill. Save each revision
as a new sequential version; never overwrite an earlier draft.

## Required inputs

- Research package or existing script.
- Topic, language, target audience, and tone.
- Optional user-supplied duration bounds; never assume a fixed 30, 60, or 90 seconds.

## Workflow

1. Inspect research claims, source IDs, conflicts, and uncertainties.
2. Choose an appropriate narrative shape: hook, context, development, payoff, and optional CTA;
   omit sections that do not fit naturally.
3. Write natural spoken narration separately from production notes.
4. Preserve important context and label uncertain claims instead of overstating them.
5. Estimate duration using the project's transparent duration estimator.
6. Create the next `scripts/draft-###.json` and matching `.md` file atomically.
7. Set workflow status to `draft_created` or `revision_required`, never `approved`.
8. Ask Fact Checker to review independently, then set `awaiting_approval` only after revisions.

## Output format

Follow `schemas/script.schema.json`. Include title, topic, language, audience, tone, hook,
narration text, word count, duration estimate and assumptions, research references, uncertain
claims, fact-check status, approval status, timestamp, and revision history.

## Quality and error handling

Avoid filler and artificial padding. A duration estimate is not an audio measurement. If research
is absent or claims are unclear, record the limitation and request clarification rather than
inventing material. If a version file exists, create a new version.

## Interaction with other skills

Script Writer consumes Researcher outputs and sends factual claims to Fact Checker. It may apply
Fact Checker's recommended corrections only in a new version. It never approves a script.
