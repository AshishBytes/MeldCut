# Production workflow

This guide describes the implemented lifecycle. The project manifest and stage artifacts remain the
source of truth. `studio status <project>` derives a current-stage view and writes the latest
snapshot to `reports/workflow-state.json`.

## 1. Initialize a project

**Purpose:** Create isolated folders and a `project.json` manifest.  
**Input:** A new slug.  
**Command:**

```powershell
studio init gps-explainer
studio validate gps-explainer
```

**Output:** `workspaces/projects/gps-explainer/`, including `input/`, `input/research/`,
`scripts/`, `scenes/`, `audio/`, `assets/`, `outputs/`, `tmp/`, `logs/`, and `reports/`.  
**Success:** `studio validate` accepts the manifest and required folders.  
**Failure/recovery:** Correct an invalid slug. Initialization refuses to reuse an existing folder;
choose a new project slug or inspect the existing project.

## 2. Add the original script and optional research

**Purpose:** Preserve the source material and optionally prepare evidence.  
**Input:** Script, rough notes, outline, topic, documents, URLs, or both.  
**Commands:** Save the original as `input/original-script.md`; optional source files go in
`input/research/`. Ask Codex to use `.agents/skills/researcher/SKILL.md` if you want it to perform
research. Validate its package:

```powershell
studio research status gps-explainer
studio research validate gps-explainer
```

If research is skipped, do not create empty research artifacts.  
**Output:** Optional `research/research.json`, `research/sources.json`, and `research/notes.md`.  
**Success:** Each factual research claim links to sources or states uncertainty.  
**Failure/recovery:** Fix incomplete or malformed source/research artifacts and validate again. Keep
source files and agent-generated research outputs distinct. Research is never required when a
finished script needs no research step.

## 3. Prepare, fact-check, and approve narration

**Purpose:** Create speech-friendly, source-grounded narration while retaining the original.  
**Input:** Original script and optional research.  
**Process:** Ask Codex to use `.agents/skills/script-writer/SKILL.md`. It writes the next unused
`scripts/draft-###.json` and `.md`. Ask it to use `.agents/skills/fact-checker/SKILL.md` for the
matching version. The fact-check JSON must bind to the exact draft bytes.

```powershell
studio script list gps-explainer
studio script validate gps-explainer 001
studio script estimate gps-explainer 001
studio fact-check status gps-explainer 001
studio fact-check validate gps-explainer 001
studio script approve gps-explainer 001
```

**Output:** Immutable `scripts/approved.json`, with the source draft and fact-check retained.  
**Success:** The fact-check is complete and current, and the script is explicitly approved.  
**Failure/recovery:** Revise in a new draft version, fact-check that exact version, and approve it
only after review. Never edit an older approved artifact in place. Use `studio status` to see the
current action.

The current script schema contains narration and duration estimates but no structured pronunciation
guide or stored voice configuration. Keep such production notes in `scripts/pronunciation.md` or a
separate production note; the CLI does not validate that auxiliary file.

## 4. Generate voice with VoiceStudio or import it

**Purpose:** Synthesize or import narration, bind it to the approved script, and verify its audio
streams before planning scene timing.  
**Input:** Current `scripts/approved.json`; VoiceStudio desktop app running locally, or an existing
WAV, MP3, M4A, or other accepted audio file.  
**Process:** Start VoiceStudio and run the health check and generation command:

```powershell
studio audio provider test gps-explainer --provider voicestudio_local_api
studio audio generate gps-explainer
studio audio status gps-explainer
studio audio validate gps-explainer
```

For externally generated narration, import it instead:

```powershell
studio audio import gps-explainer .\path\to\voiceover.wav
```

Use `--voice`, `--model`, `--speed`, `--guidance-scale`, `--language`, `--retries`, and `--force` to configure a run.
VoiceStudio's documented request limit is 4096 input characters; longer scripts are divided at
sentence or word boundaries and WAV chunks are combined with a short pause. A matching verified
generation is reused unless `--force` is supplied.  
**Output:** A unique registered copy under `assets/audio/`, `audio/manifest.json`,
`audio/generation-log.json`, source provenance, exact approved-script hash, provider settings, and
FFprobe metadata.  
**Success:** Audio file exists, its checksum matches, and FFprobe reports an audio stream and positive
duration.  
**Failure/recovery:** Failed requests and interrupted jobs are recorded without credentials or
narration text. Correct the VoiceStudio/API or FFprobe issue, then rerun; successful matching audio
is skipped, while `--force` deliberately creates another immutable output. Unverified audio remains
visible in the project but cannot be used for a verified render. Pitch is not a documented setting
on the selected VoiceStudio speech endpoint.

## 5. Plan scenes

**Purpose:** Break approved narration into ordered narrative sections and shots.  
**Input:** Current `scripts/approved.json`, optional validated research, selected style, and profile.  
**Process:** Ask Codex to use `.agents/skills/reels-planner/SKILL.md`; save a new scene plan,
continuity registry, and timeline estimate.  
**Commands:**

```powershell
studio scenes status gps-explainer
studio scenes validate gps-explainer
studio scenes show gps-explainer
```

**Success:** The plan binds to the approved script SHA-256; shot order is continuous and narration
coverage matches exactly.  
**Failure/recovery:** Fix the generated artifacts or create a new scene-plan version. A changed
approved script invalidates plans that bind to the old hash.

Current plans use estimated-script timing. The renderer can proportionally map durations to verified
audio length. This adjusts total length but does not create semantic sentence or word timestamps.

## 6. Prepare visual prompts

**Purpose:** Produce one structured prompt per shot that uses generated video.  
**Input:** Validated scene plan and continuity registry.  
**Process:** Ask Codex to use `.agents/skills/flow-prompt-generator/SKILL.md`.  
**Commands:**

```powershell
studio flow prompts gps-explainer
studio flow validate gps-explainer
studio flow status gps-explainer
```

**Output:** Versioned `flow/prompts-###.json` and `.md`.  
**Success:** Exactly one prompt exists for each `flow_generated` shot and none for other shot types.
  
**Failure/recovery:** Fix the package or create the next version. Do not label a prompt generated or
downloaded; those are lifecycle events that require manual confirmation.

## 7. Generate, download, register, and review clips

**Purpose:** Attach real video files to planned shots and ensure the renderer has safe, verified
inputs.  
**Input:** A valid prompt package and manual Flow session.  
**Process and commands:** For each shot, mark it ready, submit the prompt manually, then record that
submission. After the actual generation and download, record those confirmed states, register the
download against that attempt, and explicitly review it. The complete `shot-001` example is in
[Getting started](GETTING_STARTED.md#7-generate-clips-and-register-them).

```powershell
studio flow transition gps-explainer shot-001 --status ready_for_flow
$recordText = studio flow record gps-explainer shot-001 --model "Google Flow"
$attemptId = ($recordText -split ': ', 2)[1]
studio flow transition gps-explainer shot-001 --status generated --notes "Generation completed and confirmed in Flow."
studio flow transition gps-explainer shot-001 --status downloaded --downloaded-filename shot-001.mp4 --notes "Downloaded clip confirmed."
studio assets register gps-explainer shot-001 .\workspaces\projects\gps-explainer\input\clips\shot-001.mp4 --attempt-id $attemptId
studio flow review gps-explainer shot-001 --status reviewing --notes "Reviewing registered clip."
studio flow review gps-explainer shot-001 --status approved --notes "Visual review passed."
```

Run the block only after submitting the prompt manually in Flow and downloading the file to the
shown path. It records each actual state and links the copied asset to the recorded attempt ID.

**Output:** Immutable registered copy under `assets/generated/<shot-id>/`, asset checksum, FFprobe
inspection, Flow generation log, and append-only review events.  
**Success:** Each required generated shot has exactly one readable, checksum-current, technically
valid, manually approved asset associated with the correct generation attempt.  
**Failure/recovery:** Missing, invalid, or stale files cannot be approved. Fix/download the file,
register it against the right attempt, and review again. A rejected/failed attempt needs an explicit
retry transition. The CLI deliberately has no `generate-clips` command because Google Flow's
documented interface is the web app and no public generation API contract is available to this CLI.
Each scene is submitted manually. Google's Gemini video API is a separate provider and has not been
substituted for Flow.

## 8. Render once all prerequisites are ready

**Purpose:** Normalize clips, sequence them, add narration, write a unique MP4, and validate its
technical profile.  
**Input:** Current scene plan, one approved valid video per required shot, current verified narration,
and working FFmpeg/FFprobe.  
**Command:**

```powershell
studio render execute gps-explainer
```

Use `--audio-id` to select a specific imported artifact or omit it to select the latest. Add
`--subtitles` only when a current ASS artifact has been explicitly approved for that audio.

**Output:** Normalized derivatives are registered under `assets/generated/`; successfully copied
temporary preparation MP4s are removed from `tmp/`; final files are unique under `outputs/`; the
render manifest is under `renders/`.  
**Success:** Manifest status is `complete`, output exists and matches its checksum, and FFprobe
confirms the configured fixed profile.  
**Failure/recovery:** The command fails clearly for missing clips/audio, unsupported visual sources,
FFmpeg errors, or invalid output. Check `studio status`, `studio render report`, and the failed
manifest, fix prerequisites, and execute again. Earlier source assets and outputs are preserved.

Background music and sound effects are not currently mixed by the renderer.

## 8a. PyCaps captions and Remotion composition

After verified narration exists, generate word timing data with `studio captions generate`. This calls the pinned official PyCaps installation in `.pycaps-venv`; it does not burn captions into an intermediate video. Remotion owns the composition, animations, graphics, narration and caption presentation:

```powershell
studio captions generate .\workspaces\projects\<slug>\assets\audio\<audio>.wav .\workspaces\projects\<slug>\captions\words.json --model tiny
studio remotion preview
studio remotion render <slug>
studio remotion validate .\workspaces\projects\<slug>\outputs\remotion.mp4
```

The render command resolves the approved scene plan, approved registered Flow clips in shot order,
the latest verified narration artifact, and the latest PyCaps JSON from the project. It serves the
project directory without copying media, mutes source clip audio, preserves source aspect ratio,
and renders the fixed 1080x1920/24 H.264/AAC profile. Caption JSON must contain `provider: pycaps`
and an `audio_sha256` matching the narration; word times are passed through unchanged. Optional
styling is configured in `remotion/caption-style.json`, including position, colors, word grouping,
line wrapping, highlighting, padding, and radius. Technical validation does not replace human
review of caption visibility, semantic sync, transitions, black frames, or audio quality. The
FFmpeg render path remains the fallback; Google Flow remains manual.

## 9. Subtitles and audio

**Purpose:** Burn in subtitles only when exact timestamps are available.  
**Input:** Manually verified alignment JSON with current audio/script SHA-256 values, words,
sentences, and timestamp provenance.  
**Commands:**

```powershell
$audioManifest = Get-Content .\workspaces\projects\gps-explainer\audio\manifest.json -Raw | ConvertFrom-Json
$audioId = $audioManifest.artifacts[-1].audio_id
studio subtitles import-alignment gps-explainer $audioId .\alignment.json
studio subtitles generate gps-explainer
studio subtitles validate gps-explainer
studio subtitles approve gps-explainer
studio render execute gps-explainer --subtitles
```

`alignment.json` is an input file you prepare; see `schemas/alignment.schema.json` and
`studio subtitles status`/`show`. Subtitles cannot be inferred safely from scene estimates.  
**Failure/recovery:** A changed script/audio checksum, overlaps, out-of-range time, or incorrect word
text rejects stale alignment. Rebuild alignment against the exact current files and rerun this
stage. OCR, glyph correctness, and semantic sync remain manual.

## 10. Validate and deliver

**Purpose:** Check technical output and retain a final report.  
**Commands:** Get the latest render ID from its JSON manifest, then run:

```powershell
$render = Get-ChildItem .\workspaces\projects\gps-explainer\renders\render-*.json |
    Sort-Object LastWriteTime -Descending | Select-Object -First 1 | Get-Content -Raw | ConvertFrom-Json
studio render validate gps-explainer
studio qa inspect gps-explainer $render.render_id
studio qa validate gps-explainer $render.render_id
studio qa frames gps-explainer $render.render_id
studio qa report gps-explainer $render.render_id
studio status gps-explainer
```

**Output:** `qa/<qa-run-id>/` frame captures, `qa/qa-<run-id>.json`, and `reports/qa-<run-id>.md`.
The final MP4 is at the path in the render manifest.  
**Success:** Automated checks pass and a person watches/listens to the frames/full video and records
subjective review.  
**Failure/recovery:** Read individual checks and warnings; fix the render or source assets, create a
new render, and QA that render. A technical pass does not certify visual quality.

## Resume and regenerate

Run `studio status <project>` at any point. It reconstructs current progress from manifests and
artifacts and writes `reports/workflow-state.json`; it does not duplicate media or claim external
work. Rerun validation commands safely. Create new script, scene, prompt, audio, render, and QA
versions/runs instead of overwriting earlier successful outputs. Flow retries require explicit
`retry_pending` and `ready_for_flow` transitions. There is no general `--force` option; changing an
approved artifact intentionally invalidates downstream hash-bound artifacts.
