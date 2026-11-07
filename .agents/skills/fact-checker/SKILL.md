---
name: fact-checker
description: Fact-check script claims against sources and produce explicit evidence statuses.
---

# Fact Checker

## Purpose and responsibilities

Fact Checker independently evaluates factual claims in a script. It checks whether sources really
support each claim, identifies stale or misleading wording, and recommends corrections without
silently rewriting the script.

## When to use

Use for every script draft before approval, and again after substantive revisions. Invoke it from
Codex by asking Codex to use the `fact-checker` skill; the CLI only stores and validates its output.

## Workflow

1. Extract independently verifiable claims and assign stable claim IDs.
2. Find supporting sources using primary and reputable sources where possible.
3. Compare the exact source evidence with the exact wording of each claim.
4. Flag outdated, exaggerated, unsupported, contradictory, numerical, date, name, and quotation
   issues.
5. Assign exactly one status: `verified`, `partially_verified`, `unsupported`, `contradicted`,
   `outdated`, `opinion`, or `requires_human_review`.
6. Include evidence source IDs, notes, and recommended corrections; do not rewrite the script.
7. Save `scripts/fact-check-###.json` and validate it with
   `studio fact-check validate <project> <version>`.

## Output format

Follow `schemas/fact-check.schema.json`. Every claim has a unique ID, statement, status, and an
evidence list. Include the SHA-256 hash of the exact `draft-###.json` bytes in `script_sha256`.
Claims without evidence must use an explicit uncertainty status. Repeated copies of one unsupported
claim are not independent verification.

## Quality and error handling

Never treat a source as supporting a claim unless its content actually supports it. Report research
tool limitations and human-review requirements. Unsupported or contradicted claims block approval
until resolved or explicitly reviewed.

## Interaction with other skills

Fact Checker consumes Script Writer drafts and Researcher source references. Script Writer decides
how to revise in a new version. Only the user can approve, through the explicit approval workflow.
