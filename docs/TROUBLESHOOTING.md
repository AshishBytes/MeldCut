# Troubleshooting

Start with the project's current derived status:

```powershell
studio status gps-explainer
```

The JSON shows each stage's state, last known timestamp, output paths, and known error. Detailed
subsystem commands are in [Command reference](COMMAND_REFERENCE.md).

## `studio` is not recognized

Activate the environment and install the package from the repository root:

```powershell
.\.venv\Scripts\Activate.ps1
python -m pip install -e .
studio --help
```

Or run `python -m meldcut.cli.main --help` with the project installed in that Python.

## FFmpeg or FFprobe is not found

Install both tools and make them available on `PATH`, or set
`MELDCUT_FFMPEG`/`MELDCUT_FFPROBE` (or legacy `AI_VIDEO_STUDIO_*`). See [Configuration](CONFIGURATION.md). An
explicit path must point to an existing executable. If FFprobe is absent, media metadata remains
unverified and render/asset validation may stop; do not enter guessed duration or codec values.

## Project initialization says it already exists

`studio init` never overwrites an existing workspace. Inspect it with:

```powershell
studio validate gps-explainer
studio status gps-explainer
```

Use a new slug for a different video. Do not delete its assets as a shortcut.

## Script approval is blocked

Approval requires a versioned draft, a fact-check report for the exact JSON bytes, and resolved or
reviewed unsupported claims. Check:

```powershell
studio script list gps-explainer
studio fact-check status gps-explainer 001
studio fact-check validate gps-explainer 001
```

If you changed a draft after fact checking, create a new draft version and a matching new
fact-check. Never edit `scripts/approved.json` manually.

## Scene plan is missing or stale

The plan must bind to the exact current `scripts/approved.json` checksum and keep narration coverage,
shot order, continuity, and timeline valid. Re-run:

```powershell
studio script show gps-explainer 001
studio scenes status gps-explainer
studio scenes validate gps-explainer
```

If the approved script changed, ask Codex to create a new plan version. Do not edit old plan versions
in place.

## A clip cannot transition to downloaded or approved

The CLI requires manual evidence for each lifecycle transition. `downloaded` requires
`--downloaded-filename`. Before `approved`, the clip for the matching generation-attempt ID must be
registered, readable, technically validated, checksum-current, and reviewed. Check:

```powershell
studio flow status gps-explainer
studio assets list gps-explainer
studio assets validate gps-explainer
```

Register the file against the exact attempt ID printed by `studio flow record`. If a clip was
rejected, use `retry_pending` then `ready_for_flow` before recording another attempt. No CLI command
submits prompts to Flow automatically.

## Render says an approved clip is missing

Confirm one approved asset for every `flow_generated` shot and that the approval event is linked to
the correct generation attempt:

```powershell
studio scenes show gps-explainer
studio assets report gps-explainer
studio flow status gps-explainer
studio render timeline gps-explainer
```

`studio flow review ... --status approved` creates an append-only asset-manifest review event after
checking the matching registered asset. If older projects manually edited an asset record, inspect
the manifest and use the actual review workflow; do not create a success event without a human
review.

## Audio is invalid, missing, or stale

Verify the source file is nonzero, supported, and tied to the current approved script:

```powershell
$audioManifest = Get-Content .\workspaces\projects\gps-explainer\audio\manifest.json -Raw | ConvertFrom-Json
$audioId = $audioManifest.artifacts[-1].audio_id
studio audio status gps-explainer
studio audio inspect gps-explainer $audioId
studio audio validate gps-explainer
```

Run FFprobe against the source if metadata is missing. Reimport a corrected file as a new audio
artifact. If the approved script changed, the old audio binding is stale; regenerate/import audio
for the new approved script.

## VoiceStudio is unavailable or TTS generation failed

Start the VoiceStudio desktop app and confirm its local API responds:

```powershell
studio audio provider test gps-explainer --provider voicestudio_local_api
```

The default endpoint is `http://127.0.0.1:3900/v1`. For a custom endpoint, set
`VOICESTUDIO_BASE_URL`. Remote endpoints require HTTPS and `VOICESTUDIO_API_KEY` (or
`OMNIVOICE_API_KEY`) in the environment. Do not put the key in the project or logs. Check
`studio audio status gps-explainer` for failed/interrupted jobs and read the redacted error. Rerunning
retries safely; matching verified outputs are reused. Use `--force` only to intentionally create a
new output. Scripts longer than the VoiceStudio input limit are split into WAV chunks; incompatible
or non-PCM WAV responses fail rather than being concatenated unsafely. If FFprobe is missing, the
generated file is preserved as unverified and cannot be rendered until validation succeeds.

Google Flow remains manual. Submit prompts in the Flow web app, download each clip, and record only
confirmed lifecycle states with `studio flow`.

## FFmpeg render fails

Read the recorded failure and validate inputs:

```powershell
studio render report gps-explainer
studio render inspect gps-explainer
studio assets validate gps-explainer
studio audio validate gps-explainer
```

Common causes are missing FFmpeg, a stale checksum, unapproved or invalid video, absent verified
narration, unsupported asset-source types, invalid subtitle fonts, or an FFmpeg filter/codec error.
Correct the source issue and run `studio render execute gps-explainer` again. A new render gets a
new unique output; earlier outputs are retained.

## Subtitle alignment is rejected or unavailable

Automatic speech recognition and forced alignment are not installed. The supplied alignment must
match the exact current audio/script hashes and must have valid word text and in-range timestamps.
Use `studio subtitles status gps-explainer`, recreate the manual alignment from the current files,
and import it again. Scene timing estimates cannot substitute for word timestamps.

## Automated QA fails

Read each individual check and metadata in the QA report. The tool verifies technical stream/profile
properties and audio signal; it cannot certify that scenes are relevant, subtitles are legible, or
visual transitions are good. Fix the asset/render and create a new render/QA run. Watch the complete
output and sampled frames before delivery.

## A project was interrupted

Run `studio status <project>` to identify the first incomplete stage. Existing valid scripts, clips,
audio, renders, and reports stay in place. Re-run the relevant deterministic validation. Resume
manual provider tasks at the last manually confirmed state; do not mark an interrupted job complete
without checking its output file.
# PyCaps and Remotion

On Windows PowerShell, use `py -3.12 -m venv .pycaps-venv`, then `\.pycaps-venv\Scripts\Activate.ps1` and `pip install -r requirements-pycaps.txt`. If PowerShell blocks activation, invoke `\.pycaps-venv\Scripts\python.exe` and `\.pycaps-venv\Scripts\pycaps.exe` directly. Run `playwright install chromium` if PyCaps CSS rendering reports a missing browser. PyCaps may download a Whisper model on first transcription.

For Remotion, run `npm install --save-exact` from the repository root. `studio remotion status` checks the local CLI, `studio remotion preview` starts the Studio at `http://localhost:3000`, and `studio remotion validate <file>` uses FFprobe. If rendering fails, check Node/npm, `node_modules`, and FFmpeg/FFprobe PATH entries. Existing FFmpeg rendering remains available through `studio render execute`.
