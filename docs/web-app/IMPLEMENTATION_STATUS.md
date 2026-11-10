# Web implementation status

**Last updated:** 2026-11-11 (Asia/Kolkata)
**Status:** Local web MVP implemented; the requested full nonlinear production platform is not yet
complete.

## Architecture decisions

- FastAPI and React/Vite are layered beside the CLI. API handlers call Python services directly.
- Existing project manifests, workflow records, assets and renders remain authoritative.
- SQLite stores durable web job history; media stays in project directories.
- The server binds to `127.0.0.1:8766`; no authentication or network exposure is configured.
- Google Flow stays manual. No LLM or web research provider is bundled.
- Controls are limited to supported engine behavior; details are in `feature-mapping.md`.

## Delivered

- Architecture audit, service mapping and implementation roadmap.
- FastAPI project APIs, path-safe operations, bounded uploads, ZIP import checks, backup/export,
  project lifecycle actions and filesystem history.
- SQLite job queue/history, duplicate active-job protection, restart recovery, progress updates and
  SSE events for long local operations.
- React/TypeScript dark-first application shell with all 20 requested sections linked in navigation.
- Project dashboard and project views; the existing `how-does-gps-work` project opens in place with
  its original UUID and artifact paths, registered/reviewed media, narration and output preview.
  Browser status recognizes a legacy MP4 that passes profile checks as `rendered`, leaves the
  missing run-bound QA report open, and does not rewrite the CLI workflow snapshot or manifest.
- Research/source artifact and notes inspection, browser-entered citation records with URL/source
  validation, and a claim-by-claim fact-check editor. Saving a manual review creates a new immutable
  script version and checksum-bound report; evidence IDs are checked against the project source
  registry before approval. Partially verified or outdated claims remain review outcomes, while
  unsupported, contradicted, or unresolved claims keep approval gated, matching the existing service.
- VoiceStudio narration generation/import/playback, plus a manual scene-plan creator/editor that
  binds every new immutable version to the exact approved script hash. It supports shot segmentation,
  per-shot visual/camera/lighting/environment fields, ordering, and project style continuity.
- Deterministic Flow prompt drafts from validated scene plans, prompt editing/export, and manual
  lifecycle recording. Draft text is user-reviewable and is not described as AI output. A new prompt
  version resets only its own status; old generation and approval events remain in history.
- Project media upload/registration, inspection, preview, search, shot mapping and review actions.
- PyCaps generation jobs, provenance display, editable word text/timing, and supported Remotion
  caption styling with reusable global presets. Caption edits are immutable versions bound to the
  source narration checksum; Remotion uses the latest version while retaining the original ASR
  artifact. Large word files are paginated at 50 rows per page.
- Versioned timeline shot ordering plus cut/fade transitions, consumed by the existing Remotion
  composition. Audio Studio also uploads and reviews music/SFX, then saves immutable mixes with
  project offset, source trim, volume, fade, mute and optional looping; Remotion consumes those
  tracks and render preflight revalidates their review state, checksums and ranges.
- Render preflight/jobs, validation, preview and download.
- Windows `start.bat` with a hidden readiness/browser-opening helper.

## Remaining work before the requested definition of done

- There is no bundled LLM, source-grounded research browser service, script or AI scene/prompt
  generation, or web-based fact research. Codex skills remain optional external authoring tools. The
  manual scene editor and prompt builder are deterministic starting points for user editing.
- Voice controls are limited to the configured VoiceStudio API. Voice catalog/preview, pronunciation
  dictionary, section regeneration, and pitch/emotion controls are unsupported.
- Scene plans can be created and versioned in the web app, but continuity entity collections,
  per-shot reference inheritance, and AI-assisted scene planning are not implemented.
- Reference uploads are project assets; reusable reference collections, project style inheritance,
  and shot-level style overrides are not implemented.
- Media has no dedicated tag/folder system, thumbnail worker, asset deletion, compare/replace UI, or
  bulk shot mapping. Asset history remains append-only.
- Captions support PyCaps ASR timing, in-browser word text/timing edits and the renderer's existing
  style fields. Multiple tracks, broad animation/style options, and forced alignment are not
  implemented.
- Timeline editing is sequence ordering with cut/fade transitions. A separate Audio Studio mix
  supports reviewed music/SFX tracks with fixed gain, start offset, source trim, fades, mute and
  optional looping. Multitrack video/caption/graphic tracks, arbitrary trimming/splitting/keyframes,
  undo/redo and a compositing preview are not implemented.
- Volume automation, ducking, loudness analysis, waveform editing and live multitrack audio preview
  are not implemented.
- Effects and graphics are limited to render-backed cut/fade behavior and caption styling.
- Render profile customization, thumbnail/metadata tooling, publishing integrations, reusable
  presets beyond caption styling, advanced settings/secret management, and multi-user security are
  not implemented.
- The current media render requires the existing local engine dependencies and approved project
  inputs. Technical QA does not establish subjective audio/visual quality.

## Verification

- Frontend: `npm run web:build` passed with TypeScript checking and a production Vite bundle.
- Python: `.venv\\Scripts\\python.exe -m compileall -q src tests` passed.
- Full regression: `.venv\\Scripts\\python.exe -m unittest discover -s tests -v` ran 103 tests; all
  passed. Starlette emitted a non-failing warning about the `httpx` TestClient integration.
- `git diff --check` passed; Git reported only configured LF-to-CRLF notices.
- GPS read-only integration: asserts the existing project UUID, nine scene shots, registered assets,
  narration and `remotion-final-002.mp4`; checks authoritative artifact bytes before and after API
  reads. Its legacy output is shown as rendered while the absent versioned QA report remains pending.
- Prompt version regression: old approved attempt remains in the event log while the new prompt
  version can be marked ready and submitted.
- Web API regression: a manually edited scene plan is saved and validated against its approved
  script, then the prompt builder creates a schema-valid package for every Flow shot.
- Script lifecycle regression: browser source entry, evidence-ID validation, a new checksum-bound
  fact-check version, immutable source draft preservation, explicit approval, and rejection of an
  unknown evidence source are covered by API tests.
- Audio mix API regression: approved music assets save immutable mix versions; resolved Remotion
  timing preserves track offset/source trim/fades, and unreviewed media cannot enter the render mix.
- Caption timing API regression: manual word corrections create a new checksum-bound artifact,
  preserve the ASR source bytes, reject overlapping timings, and are consumed by the synthetic render.
- Caption preset regression: validated global caption presets can be named, edited, listed and
  applied to any project. They are stored separately from production artifacts in local web state.
- Caption word editor pagination: timing files render 50 editable words per page to keep large ASR
  files responsive.
- Browser audio uploads preserve a sanitized source filename while using a unique temporary folder;
  uploads remain project-owned copies with inspection and review status.
- Remotion integration regression: the synthetic end-to-end render includes a reviewed, trimmed,
  looping music track; generated Remotion props and final FFprobe profile/duration validate.
- Browser check: local dashboard and GPS project page load; the existing output is playable and
  download controls are shown. Script Studio browser check loaded the existing fact-check report and
  showed `Autosaved` after the editor metadata schema fix. Audio Studio loaded the existing GPS
  narration and a valid 1:10 timeline mix state without writing project artifacts. Captions Studio
  loads the existing 160-word timing source in 50-row pages and exposes reusable style controls. The
  API health endpoint reported ready on `127.0.0.1:8766`.

## Resume guidance

Continue from the gaps above in `feature-mapping.md`; do not treat the numbered sidebar as proof that
every stage is complete. Preserve the CLI and project invariants. Update this file after each
substantial phase and record exact tests in `docs/PROJECT_STATE.md` and `docs/CHANGELOG.md`.
