# Architectural decisions

This file records active decisions that affect compatibility and production claims. Update an
entry's status when superseding a decision; do not silently reverse it.

## ADR-001 — Keep the Python CLI deterministic and provider-neutral

- **Date:** 2026-11-08
- **Context:** The project needs repeatable artifact validation and safe orchestration without
  assuming an AI/provider framework.
- **Decision:** The stdlib Python CLI manages projects and artifacts. AI-assisted writing/research
  is performed through version-controlled Codex skills. External providers need explicit adapters.
- **Alternatives:** Embed model calls in CLI; bind project core directly to one vendor.
- **Reason:** Separates creative operations and paid external services from deterministic project
  lifecycle operations and keeps tests offline.
- **Consequences:** The CLI creates TTS audio only through an explicit provider adapter; research,
  scene plans, and creative writing remain outside the CLI.
- **Status:** Active.

## ADR-002 — Research stays optional and evidence stays traceable

- **Date:** 2026-11-08
- **Context:** Some supplied scripts are complete; others need source-grounded preparation.
- **Decision:** Research artifacts are optional. When present, claims and sources use separate
  validated artifacts with source IDs and uncertainty.
- **Alternatives:** Require research on every project; place opaque references only in narration.
- **Reason:** Supports user research, Codex research, and finished scripts without forcing one path.
- **Consequences:** Fact checking may still block approval when a script makes unsupported claims.
- **Status:** Active.

## ADR-003 — Google Flow success requires manual confirmation

- **Date:** 2026-11-08
- **Context:** No verified Flow API or browser automation contract is present.
- **Decision:** Prompt submission, generation, download, and visual review remain explicit manual
  lifecycle events. The CLI never infers that a clip was generated from a prompt or file name.
- **Alternatives:** Automate a browser; infer completion from a local file; invent an API adapter.
- **Reason:** Avoids false success and provider-specific assumptions.
- **Consequences:** A one-command clip generation operation is not currently available.
- **Status:** Active. Google's published Flow materials still document the web workflow, not a
  public generation API for this CLI. The separate Gemini video API is not treated as Flow.

## ADR-004 — Script and downstream media artifacts bind to checksums

- **Date:** 2026-11-08
- **Context:** Edits can make fact checks, scene plans, audio, alignments, or renders stale.
- **Decision:** Bind downstream artifacts to exact script/audio hashes, preserve prior versions, and
  require explicit approval gates.
- **Alternatives:** Update one mutable script/plan/audio pointer without provenance.
- **Reason:** Makes stale artifacts detectable and keeps history reviewable.
- **Consequences:** Substantive changes require new versions and downstream regeneration/review.
- **Status:** Active.

## ADR-005 — Asset registrations are append-only; review state is an event

- **Date:** 2026-11-10
- **Context:** A Flow shot could reach `approved` in the generation log while its registered asset
  remained `unreviewed`, so rendering found no approved source.
- **Decision:** Keep asset records immutable and append timestamped review events to the asset
  manifest. Flow approval records the matching asset review event; rendering reads the effective
  state from the event log.
- **Alternatives:** Mutate an asset record; require a separate unconnected approval command.
- **Reason:** Preserves asset history and makes the existing human approval action usable by render.
- **Consequences:** Readers must compute the latest review event for an asset, falling back to the
  record's initial review field for older project compatibility.
- **Status:** Active.

## ADR-006 — Project status is a derived snapshot

- **Date:** 2026-11-10
- **Context:** Stage progress was split among project, audio, asset, Flow, render, and QA artifacts.
- **Decision:** `studio status` derives stage state from those authoritative files and saves the
  latest view at `reports/workflow-state.json`.
- **Alternatives:** Maintain a second independent mutable stage ledger; put all stage state in
  `project.json`.
- **Reason:** Avoids a conflicting source of truth while providing a persistent session handoff.
- **Consequences:** The snapshot is refreshed when `studio status` runs; timestamps/errors reflect
  source artifacts and can be null for pending steps.
- **Status:** Active.

## ADR-007 — Rendering keeps originals and cleans successful temporary preparations

- **Date:** 2026-11-10
- **Context:** Rendering normalizes source clips before concat; the working folder accumulated
  duplicate temporary MP4s after successful registration.
- **Decision:** Register normalized derivatives as project assets, then delete the successful
  temporary source copy. Preserve original Flow media and retain failed-run diagnostics.
- **Alternatives:** Concatenate source clips directly; keep every intermediate in `tmp/` indefinitely.
- **Reason:** Normalizes mixed source formats and avoids unnecessary working-file accumulation.
- **Consequences:** A normalized derivative remains registered under the project assets; a failed
  FFmpeg preparation may leave a temporary file for diagnosis.
- **Status:** Active.

## ADR-008 — Resolve media tools from PATH before explicit configuration

- **Date:** 2026-11-10
- **Context:** The repository's permanent workflow instructions specify PATH-first discovery, but
  the prior resolver gave explicit environment/config values precedence.
- **Decision:** Check PATH first for each executable, then the corresponding environment variable,
  then the JSON path. If PATH has no executable and the selected explicit path is invalid, report
  the error rather than silently falling through.
- **Alternatives:** Always prefer explicit paths; silently fall back from a broken configured path.
- **Reason:** Match the documented workstation contract while keeping missing/broken tool errors
  actionable.
- **Consequences:** A configured path does not override a valid executable found on PATH. Tests mock
  PATH explicitly to validate both precedence and missing-tool behavior.
- **Status:** Active.

## ADR-009 — Use the documented VoiceStudio local speech API for TTS

- **Date:** 2026-11-10
- **Context:** The user selected VoiceStudio for narration. Its desktop application publishes a
  local OpenAI-compatible speech endpoint with a 4096-character input limit and supported voice,
  model, speed, language, and guidance-scale fields.
- **Decision:** Add a VoiceStudio adapter using the local `/v1/audio/speech` endpoint. Generate WAV,
  split longer narration at sentence/word boundaries, safely combine compatible PCM WAV chunks,
  bind each result to the exact approved-script SHA-256, preserve prior generations, retry transient
  errors, and skip an already verified matching result unless `--force` is used.
- **Alternatives:** Continue manual-only narration; use an undocumented app route; select another
  hosted TTS provider.
- **Reason:** VoiceStudio is the user's selected provider and has a documented, locally served API.
  WAV output simplifies safe chunk concatenation and downstream FFmpeg handling.
- **Consequences:** The desktop app must be running. FFprobe is required for a successful verified
  generation. Credentials are environment-only; remote endpoints require HTTPS and a key. Pitch is
  not exposed by the documented endpoint.
- **Status:** Active.

## Rebrand to MeldCut, Version Reconciliation, and Vite Proxy Port (2026-12-17)

- **Decision:** Rebrand the Python package/CLI/app to `meldcut` / `MeldCut` while preserving `studio`,
  `ai_video_studio`, `AI_VIDEO_STUDIO_*`, `studio-theme`, and `StudioVertical` compatibility.
  Keep package version `0.1.0` (`pyproject.toml`, `meldcut.__version__`) and FastAPI API version
  `0.2.0` (`FastAPI(title="MeldCut", version="0.2.0")`) independent—`0.2.0` was introduced with the
  web API and no bump or tag is created during rebranding. Update `web/vite.config.ts` API proxy from
  stale `8765` to `8766` (matching `start.bat`) with `MELDCUT_API_URL` env override.
- **Status:** Active.
