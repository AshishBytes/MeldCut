# Optional research workflow

Research can be done by you, by Codex when explicitly requested, or skipped when your script is
complete and adequately supported. None of these paths is mandatory just to initialize a project.

## Add material you already have

Keep original PDFs, notes, links, papers, and web excerpts under:

```text
workspaces/projects/<project>/input/research/
```

This is user-provided source material. The normalized research package produced for the project
belongs in:

```text
workspaces/projects/<project>/research/research.json
workspaces/projects/<project>/research/sources.json
workspaces/projects/<project>/research/notes.md   (optional)
```

The raw material is not automatically parsed by the CLI. Provide it to Codex or review it yourself.

## Ask Codex to research

Ask Codex explicitly to use `.agents/skills/researcher/SKILL.md` and provide the topic, audience,
language, constraints, and supplied material. The researcher skill uses available web/research tools,
prefers primary sources, records URLs and relevant dates, and distinguishes verified facts,
interpretations, conflicts, and uncertainty. It writes the schema-conforming package above; validate
the result:

```powershell
studio research status gps-explainer
studio research validate gps-explainer
```

The CLI validates stored research; it does not perform web research or invent citations.

## Use a finished script without research

Save the original under `input/original-script.md`, then ask Codex to use the script-writer skill to
prepare narration. If your script already contains all necessary sourced facts, do not run the
researcher skill and leave the project's `research/` folder empty. Fact-check the draft before
approval; a fact-check may find unsupported statements and ask for sources even if a research stage
was skipped.

## Preserve sources and contradictions

Each factual claim should point to source IDs. Preserve source URLs and available titles, publisher,
dates, source type, and reliability notes. If sources conflict, record the conflict and uncertainty
instead of silently choosing one. Do not store invented sources, copied credentials, or private
tokens in research artifacts.

## Source-grounded script writing and fact checking

After research or supplied evidence is ready, ask Codex to use:

- `.agents/skills/script-writer/SKILL.md` for the next versioned narration draft.
- `.agents/skills/fact-checker/SKILL.md` for claim-by-claim review bound to that exact draft JSON.

Then validate with `studio script validate <project> <version>` and
`studio fact-check validate <project> <version>`. Explicitly approve only after review. See
[Getting started](GETTING_STARTED.md#4-prepare-and-approve-narration) for the copy-paste sequence.
