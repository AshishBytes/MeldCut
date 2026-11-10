# Web application implementation roadmap

## Principles

- Preserve current manifests and production invariants.
- Keep web orchestration in services and adapters; never invoke the CLI as an API.
- Every active control must write validated data or start a real provider/job operation.
- Keep unsupported capabilities visible as limits, not simulated controls.
- Update `IMPLEMENTATION_STATUS.md` as each phase lands.

## Phases

1. **Architecture and backend foundation:** FastAPI app, project-scoped APIs, upload/path guards,
   SQLite job persistence, SSE, app start command and architecture documents.
2. **Frontend shell and project management:** Vite React app, navigation, project dashboard,
   lifecycle operations, project archive/import/export, and existing GPS project loading.
3. **Research and script:** artifact inspection, browser autosave, versioned script creation,
   fact-check import/validation and approval.
4. **Voice and scene planning:** VoiceStudio operations as jobs, audio preview, scene and continuity
   inspection, plus a validated browser editor for script-bound scene-plan versions.
5. **Flow prompts and assets:** deterministic editable prompt drafts, prompt editor/export, manual
   lifecycle evidence, safe upload, registration, media library and append-only review.
6. **Captions and review:** PyCaps job, provenance display, immutable word timing/text correction,
   validated caption style controls, clip/audio review, subtitle inspection/export.
7. **Timeline and audio:** validated versioned shot order/cut/fade overlay consumed by Remotion;
   versioned music/SFX tracks consumed by Remotion after asset review; expose supported narration
   operations and keep full multitrack visual editing as a separate remaining phase.
8. **Rendering and export:** preflight, persistent Remotion/FFmpeg jobs, validation, preview,
   download and backup/export.
9. **Presets and customization:** versioned supported settings and templates, with global/project
   defaults only for controls backed by runtime behavior.
10. **Integration and verification:** GPS project check, full tests, browser build, regression
    review, project state, changelog and user handoff.

## Sequence notes

The first implementation prioritizes a complete usable spine through project selection, existing
artifact inspection, media registration/review, narration, captions, timeline sequencing, and
render/export. AI-assisted research/script/scene generation remains a provider/skill boundary until
a real provider is configured. The roadmap does not authorize inventing output profiles, Flow API
calls, ASR/forced alignment, or unsupported audio/effects processing.
