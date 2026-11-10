# Web feature mapping

This mapping distinguishes existing engine support from the web surface. “Available” means a
concrete operation is backed by an existing service or by a validated web artifact. It does not
imply AI generation or an external provider that the repository does not implement.

| Area | Existing foundation | Web implementation / honest boundary |
|---|---|---|
| Dashboard | `ProjectStatusService`, workflow snapshots | Project status, recent outputs, stage readiness, job overview; legacy validated outputs are recognized without rewriting manifests or snapshots |
| Projects | `ProjectService`, manifest, project folders | Create, rename, archive, setup-copy, search, import/export, backup, inspect history; shows `rendered · QA open` when an existing output passes profile checks but has no run-bound QA report |
| Research Studio | Research package/source validation and Codex skill | View/import source-grounded artifacts and notes; add citation references from the browser; no bundled web research engine |
| Script Studio | Versioned drafts, estimates, fact-check binding, immutable approval | Autosave working buffer, create version, inspect versions, enter claim-by-claim manual fact checks against registered source IDs, create a new hash-bound review version, validate/approve |
| Voice Studio | VoiceStudio local API, audio manifest and checksum binding | Provider status, generate/import, playback, inspect; no unsupported pitch/emotion controls |
| Scene Planner | Hash-bound plan and continuity validation | Create/edit versioned shot segments and visual directions against the approved script; deterministic manual editor, no AI scene generation |
| Visual Reference Studio | Reference asset folder and asset registration | Upload, tag, inspect references; per-shot inheritance editor is not in the existing schema |
| Flow Prompt Studio | Versioned schema, status transitions and manual evidence | Build editable prompt drafts from a validated plan; inspect/export/copy prompts and record manual submission, generation, download and review |
| Media Library | Asset manifest, hashing and FFprobe | Upload/register, search, metadata, preview, mapping, review history |
| Asset Manager | Append-only assets and review events | Filter, inspect, register and review; no silent replace/delete of registered records |
| Review Studio | Flow state machine and linked asset review | Video and audio preview with explicit approve/reject notes after technical validation |
| Captions Studio | PyCaps JSON and subtitle alignment/ASS services | Generate PyCaps job, edit word text/timing into immutable narration-checksum-bound versions, inspect ASR/manual-review provenance, edit supported Remotion style, export existing subtitle artifacts |
| Timeline Editor | Scene plan and Remotion scene sequence | Versioned shot ordering and cut/fade choices consumed by Remotion; no arbitrary keyframes or overlay tracks yet |
| Audio Studio | Verified narration, VoiceStudio, asset review and Remotion | Generate/import/play/inspect narration; versioned reviewed music/SFX mixes support offset, trim, gain, fades, mute and loop. Ducking, loudness analysis and destructive editing remain unsupported |
| Effects and Transitions | Remotion supports cuts/fades and caption styling | Cut/fade controls are render-backed; arbitrary effects/graphics are not exposed |
| Render Studio | Remotion render/validate, FFmpeg fallback | Preflight, persistent render job, progress/logs, output preview/download; current render profile remains fixed |
| Export Studio | Project outputs and validated render metadata | Preview/download, backup/export package; platform publishing is not implemented |
| Templates and Presets | Shared config files and project manifests | Vertical project template; global validated caption styles can be named, listed, updated and applied across projects; render/provider presets are not implemented |
| Job Manager | Audio generation logs and render manifests | SQLite-backed jobs, history, errors, polling/SSE and restart recovery |
| Settings | `config/` and environment-backed providers | Read provider/tool status and supported defaults; secrets never returned to browser |

## Existing GPS project

`how-does-gps-work` is opened in place. Its manifest UUID, approved script, narration, scene plan,
continuity data, Flow prompts, registered clips and review events, caption JSON, and existing output
files are read from their current paths. Opening the project does not rebuild or overwrite those
artifacts.
