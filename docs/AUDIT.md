# Repository audit

**Audit date:** 2026-11-10  
**Scope:** tracked source, configuration, schemas, skills, tests, CLI help, and the checked-in
sample project metadata. Runtime media folders were inspected by name and manifest; user media was
not modified.

## Current architecture

The repository is a Python 3.11+ package with no declared runtime dependencies. Setuptools exposes
the `studio` command, implemented with the standard-library `argparse` CLI. JSON schemas and
configuration live at the repository root; project workspaces default to
`workspaces/projects/<project-slug>/`.

- `projects/` validates safe workspace paths and creates/loads the project manifest.
- `phase1/` validates research, versioned script drafts, fact-checks, approvals, and duration
  estimates. The AI-assisted work is performed by Codex skills, not by the CLI.
- `phase2/` validates checksum-bound scene plans and Flow prompt packages and tracks manually
  confirmed Flow lifecycle events.
- `assets/` registers immutable copies, records hashes, and inspects media when FFprobe exists.
- `budget/` estimates and records Flow costs; the price registry is intentionally empty/unverified.
- `phase4/` imports manual narration, checks it with FFprobe, and records explicit pending states for
  speech analysis and alignment. VoiceStudio is an unsupported, disabled adapter.
- `phase5a/` discovers FFmpeg/FFprobe and normalizes and renders verified clips with narration.
- `phase5b/` imports manually verified, checksum-bound alignment and generates/approves ASS.
- `phase5c/` performs technical QA and reports manual visual/audio review items.
- `schemas/`, `config/`, `.agents/skills/`, and `tests/` hold artifact contracts, configuration,
  AI-assisted workflow instructions, and standard-library `unittest` coverage.

## Existing operational workflow and commands

The real workflow is: initialize/validate; optionally save and validate research; create a script
draft with the script-writer skill; fact-check and explicitly approve it; plan scenes and create
Flow prompts with skills; submit prompts and download clips manually; register and approve each
clip; import narration audio; create and validate a render timeline; prepare and render with
FFmpeg; optionally create/approve subtitles; then run QA.

The CLI command groups currently available are `version`, `init`, `validate`, `research`, `script`,
`fact-check`, `scenes`, `flow`, `assets`, `budget`, `audio`, `subtitles`, `render`, and `qa`.
Rendering is one `studio render execute <project> --audio-id <id>` operation after prerequisites
are satisfied; clip generation is not an automated CLI operation.

The five version-controlled `.agents/skills/*/SKILL.md` files are the prompt/workflow templates.
There is no separate prompt-template directory and no code path that calls an LLM, TTS provider,
Google Flow API, or browser automation.

## Findings

### Working foundations

- Project names and project-relative paths are validated; duplicate project initialization preserves
  existing files.
- Script drafts and scene plans are versioned; approvals and downstream artifacts bind to content
  hashes.
- Manual Flow lifecycle, retry, review, asset registration, and billing events are explicitly
  distinguished from inferred success.
- FFmpeg/FFprobe discovery is configurable through PATH, environment variables, and
  `config/media-tools.json`; output files and render manifests use unique IDs.
- Initial source inspection found that explicit media-tool paths overrode PATH, contrary to the
  supplied root workflow rule. The resolver and tests now use the documented PATH-first order.
- Subtitle artifacts bind to the exact audio, script, alignment, and configuration. QA separates
  automated media checks from human review.
- Tests use temporary projects and mock FFprobe/FFmpeg or provider behavior where applicable.

### Gaps and risks

- There is no actual TTS generation adapter. `manual` is the only available audio path;
  VoiceStudio is explicitly unsupported and disabled because no API contract is documented.
- There is no automated clip-generation adapter or batch generation command. Google Flow submission
  and download are manual by design; the CLI correctly avoids claiming generation or download
  success.
- There is no single project status/roll-up command or persistent session handoff/status document.
  State is spread across manifests and stage artifacts.
- `README.md` contains a conflicting “deferred beyond Phase 2” paragraph for rendering/QA even
  though later sections describe Phase 5A–5C as implemented.
- Flow review approval and rendering used inconsistent state: Flow approval was recorded in the
  generation log, while rendering required `AssetRecord.review_status == approved`; the CLI had no
  operation connecting the two. A reviewed, validated clip could therefore remain unusable by the
  renderer.
- The GPS sample project contains both `script/` and `scripts/` artifact conventions, a root-level
  compatibility set and a newer versioned set, plus ignored runtime media under `raw-clips/`,
  `assets/`, `tmp/`, and `outputs/`. The directories hold different lifecycles, but the coexistence
  makes the authoritative path less obvious and temporary normalized clips persist after rendering.
- `RenderService` is a dense orchestration method; output profile defaults are constructed in code
  while related profile settings also exist in JSON configuration. Background music and sound
  effects are not part of the current render graph.
- No state machine records a unified stage status, start/end timestamps, and last error. Existing
  render manifests and generation logs retain only parts of that information.
- Baseline `python -m unittest discover -s tests -v`: 67 tests run, 66 passed and one failed.
  `test_missing_ffprobe_is_uninspectable_and_analysis_pending` did not mock FFprobe discovery;
  because FFprobe is installed in this environment, its fake WAV bytes were inspected and correctly
  reported as invalid. The test needs to simulate a missing executable deterministically.
- Empty package directories (`audio/`, `flow/`, `orchestrator/`, `quality/`, `rendering/`,
  `research/`, `scenes/`, `scripts/`, `subtitles/`) and `remotion/` contain only `.gitkeep` files;
  they are placeholders rather than active modules. No dead Python implementation was identified
  in the audited source inventory.

## Configuration, dependencies, and secrets

`pyproject.toml` declares no runtime dependencies. The repo includes `config/audio-providers.json`,
`flow-pricing.json`, `media-tools.json`, `reels-profile.json`, and `subtitles.json`. FFmpeg paths
are configurable; TTS and video-provider credentials/contracts are not implemented. `.gitignore`
excludes `.env`, credentials, and generated media. No API keys are stored in tracked configuration.

## Minimal implementation plan and result

1. Preserve the phased artifact model, manual approval gates, immutable originals, and provider
   boundaries. Do not invent a TTS or Flow API contract.
2. Fix and regression-test the FFprobe-missing classification found in the baseline suite.
3. Add a concise project roll-up status command that reads authoritative manifests/artifacts and
   clearly reports the next actionable stage without asserting that manual work happened.
4. Create the requested persistent agent handoff files and beginner-facing guides, using only
   commands this CLI actually supports. Include the GPS project as a worked artifact-flow example
   and clearly distinguish manual provider operations.
5. Clarify that one-command clip generation and TTS remain provider-dependent; document the exact
   prerequisites needed to add them without weakening validation or success reporting.
6. Re-run the full requested test suite and compilation checks, then record exact results in
   `docs/PROJECT_STATE.md` and `docs/CHANGELOG.md`.

Items 1–5 have been implemented or explicitly bounded by the absent provider contracts. The final
full-suite and compile results are recorded in `docs/PROJECT_STATE.md`.

## Scope limits discovered

The repository contains neither a documented TTS API nor a supported automated video-generation
API/provider. A real “generate all clips” or “generate voiceover” command cannot be implemented or
tested honestly from the available contracts. The existing manual import/submission workflows and
the render command remain usable. A provider integration needs a selected provider, documented
request/authentication contract, and user-configured credentials; external generation is not
invoked during this audit.

## Provider follow-up after the audit

The audit findings above describe the implementation before the provider follow-up. The user
selected VoiceStudio and Google Flow. Official VoiceStudio local API documentation was verified,
then a local TTS adapter was implemented with mocked tests and environment-only credentials. Official
Google Flow materials describe the web app and data export; Google's Gemini video API is a separate
product. Flow generation therefore remains a manually confirmed browser workflow under the existing
lifecycle rules.
