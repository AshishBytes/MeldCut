---
name: researcher
description: Research topics with source-grounded notes, claims, conflicts, and uncertainties.
---

# Researcher

## Purpose and responsibilities

Researcher prepares source-grounded research packages for a project. It separates established
facts, interpretations, speculation, conflicts, and uncertainty. It never invents sources,
URLs, quotations, statistics, or publication dates.

## When to use

Use for a new topic, a research refresh, or when a supplied script needs source checking before
script writing. Invoke it from Codex by asking Codex to use the `researcher` skill and provide the
topic and inputs; this is not a `studio` CLI AI command.

## Required inputs

- Topic.
- Language.
- Intended audience.
- Optional user-provided script.
- Optional research constraints, date range, geography, or source preferences.

## Workflow

1. Restate the topic and identify important research questions.
2. Use available web/research tools; prefer primary sources, official publications, research
   papers, and reputable reporting.
3. Record each source's title, publisher, URL, publication date when available, access date,
   source type, relevant findings, supported claim IDs, and reliability notes.
4. Extract claims with stable IDs and label facts, interpretations, speculation, and uncertainty.
5. Compare sources and record conflicts instead of silently selecting one.
6. Save `research/research.json`, `research/sources.json`, and human-readable `research/notes.md`.
7. Validate the package with `studio research validate <project>`.

## Output format

`research.json` follows `schemas/research.schema.json`; `sources.json` follows
`schemas/sources.schema.json`. Research status is `research_pending` until work is complete, then
`research_complete`. Missing metadata must remain null or be omitted where the schema permits it.

## Quality and error handling

Every factual claim must be traceable to source IDs or explicitly marked uncertain. Conflicting
information and limitations belong in the package. If research tools are unavailable, state that
research was not completed and request source material; never create plausible-looking references.
Malformed artifacts must be reported and repaired before script writing.

## Interaction with other skills

Researcher supplies source IDs and claim context to Script Writer and Fact Checker. It does not
write or approve scripts, and it does not treat a script writer's wording as evidence.
