# AI Video Studio

AI Video Studio is a modular, CLI-first foundation for producing Instagram Reels and YouTube Shorts.
Phase 0 provides project scaffolding, typed manifests, deterministic validation, and a portable CLI.

## Setup

Python 3.11 or newer is required.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e .
```

On WSL2/Linux, activate with `source .venv/bin/activate` instead.

## Usage

```text
studio --help
studio version
studio init my-first-reel
studio validate my-first-reel
```

Projects are created under `workspaces/projects/` by default. Each project has a central
`project.json` manifest and separate directories for assets, scenes, audio, subtitles, outputs,
temporary files, and logs. Manifest paths are intended to remain relative to the project directory.

Run tests with:

```text
python -m unittest discover -s tests
```

## Architecture

- `src/ai_video_studio/cli`: command-line parsing and exit behavior.
- `src/ai_video_studio/projects`: typed manifest models and project lifecycle operations.
- `src/ai_video_studio/core`: shared infrastructure such as logging.
- `schemas/`: machine-readable manifest schema.
- `config/`: platform and provider configuration, separate from Python source.
- `workspaces/projects/`: user project workspaces.

Phase 0 defaults are 9:16, 1080x1920, 24 FPS, MP4/H.264/AAC, manual narration, and adaptive
duration. Configuration JSON is loaded with readable missing-file, malformed-JSON, and wrong-shape
errors by `ai_video_studio.core.config.load_json_config`.

## Phase 1 artifact workflow

The CLI validates and manages artifacts; it does not invoke Codex or an LLM API. Use the reusable
skills in `.agents/skills/` to perform research, script writing, and fact checking, then save their
outputs into the project workspace.

```text
studio research status my-first-reel
studio research validate my-first-reel
studio script list my-first-reel
studio script show my-first-reel 001
studio script validate my-first-reel 001
studio script estimate my-first-reel 001
studio script approve my-first-reel 001
studio fact-check status my-first-reel 001
studio fact-check validate my-first-reel 001
```

Research files live under `research/`; immutable script versions and fact-check reports live under
`scripts/`. Approval requires an `awaiting_approval` script, a matching completed fact-check, and
no unsupported or contradicted claims. It creates `scripts/approved.json` without modifying the
earlier draft.

## Phase 2 scene and Flow workflow

Phase 2 keeps AI planning separate from deterministic validation. Use Codex with the
`reels-planner` and `flow-prompt-generator` skills to create versioned scene and prompt artifacts.
The CLI validates and tracks them; it does not automate Google Flow.

```text
studio scenes status <project>
studio scenes validate <project>
studio scenes show <project>
studio flow prompts <project>
studio flow validate <project>
studio flow status <project>
studio flow record <project> <shot_id> --model <manual-label>
studio flow review <project> <shot_id> --status approved --notes "Human review"
studio flow transition <project> <shot_id> --status generated --notes "Manual result confirmed"
```

Scene plans are bound to `scripts/approved.json` and its SHA-256 content hash. Flow generation
records represent only manually confirmed submissions; no command claims that Google Flow generated
or downloaded a clip automatically.

## Deferred beyond Phase 2

Google Flow browser automation or API integration, VoiceStudio, actual audio timing, FFmpeg/Remotion
rendering, ASS subtitles, budgets, quality checks, final export, and a dashboard remain deferred.
Google Flow remains a manual prompt/download step; no official API or browser automation is assumed.

## Phase 3 assets and budgets

Register a manually downloaded clip without overwriting the original:

```text
studio assets register <project> <shot-id> <file> --attempt-id <generation-record-id>
studio assets validate <project>
studio assets report <project>
```

Asset copies use unique names under `assets/generated/<shot-id>/`; the append-only manifest records
checksums and inspection results. FFprobe is used when installed. Without FFprobe, technical media
metadata remains explicitly unverified. Registration does not mark a Flow shot downloaded or
approved; approval requires a validated asset linked to the generation attempt.

Pricing is editable in `config/flow-pricing.json`. It is intentionally empty until a source-dated
entry is verified against the current Flow interface and [official Flow credit documentation](https://support.google.com/flow/answer/16526234).
The budget service supports multiple pricing models, provisional estimated-script budgets, manual
balances, and manually entered actual charges:

```text
studio budget pricing
studio budget estimate <project>
studio budget record-charge <project> <shot-id> --actual-credits N --attempt-id ID
studio budget set-balance <account> --category daily_free --balance 50
```

## Phase 4 audio ingestion

Import narration only after an approved script exists:

```text
studio audio import <project> <audio-file>
studio audio status <project>
studio audio inspect <project> <audio-id>
studio audio validate <project>
studio audio analyze <project> <audio-id>
studio audio align <project> <audio-id> <script-version>
studio audio timeline <project> <audio-id>
studio audio provider status <project>
```

Manual audio is copied into `assets/audio/` and registered in both the asset manifest and the
audio manifest. FFprobe is used when available; without it, metadata is explicitly unverified.
No speech recognition or forced-alignment engine is bundled. The VoiceStudio provider remains an
explicitly unsupported adapter until a verified local API contract is supplied.

## Phase 5A media preparation and rendering

FFmpeg and FFprobe are discovered from `PATH`, `AI_VIDEO_STUDIO_FFMPEG`/
`AI_VIDEO_STUDIO_FFPROBE`, or `config/media-tools.json`. They are never downloaded automatically.

```text
studio render status <project>
studio render inspect <project> [--asset-id <id>]
studio render timeline <project> [--audio-id <id>]
studio render prepare <project> [--audio-id <id>]
studio render execute <project> --audio-id <id>
studio render validate <project>
studio render report <project>
```

Phase 5A creates normalized, narration-only intermediate MP4 files and unique render outputs. Source
Flow assets remain immutable. Rendering requires approved, checksum-valid video assets and a
technically valid Phase 4 narration artifact. Motion-graphic entries remain explicit placeholders;
execution stops until a later rendering phase supplies them.

## Phase 5B subtitles

ASS is the authoritative subtitle artifact. Automatic transcription and forced alignment are not
installed or claimed. Supply explicitly verified manual timestamps bound to the current approved
script and imported audio:

```powershell
studio subtitles import-alignment my-first-reel <audio-id> .\alignment.json
studio subtitles generate my-first-reel
studio subtitles validate my-first-reel
studio subtitles approve my-first-reel
studio render execute my-first-reel --audio-id <audio-id> --subtitles
```

The alignment JSON requires exact `audio_sha256` and `script_sha256` values, explicit words and
sentences, and `timestamp_provenance`. Stale checksums, overlaps, out-of-bounds timestamps, and
word text that differs from the approved narration are rejected. Each ASS file is unique and
checksum-bound to its audio, alignment, script, and configuration. Without `--subtitles`, Phase
5A rendering is unchanged.

## Phase 5C final QA

After a completed render, run read-only quality assurance:

```powershell
studio qa inspect <project> <render-id>
studio qa validate <project> <render-id>
studio qa frames <project> <render-id>
studio qa report <project> <render-id>
```

Frames are stored under `qa/<qa-run-id>/`; reports are written under `reports/` and distinguish
automated media checks from required manual review. Automated checks cover MP4/H.264/1080x1920/
24fps/yuv420p, AAC audio, duration consistency, audio signal, output checksum, and subtitle
provenance. Subtitle visibility, safe-area placement, glyph correctness, semantic synchronization,
transitions, and black frames remain manual checklist items.

Export an approved ASS artifact without changing the authoritative source:

```powershell
studio subtitles export-ass <project> --subtitle-id <id>
studio subtitles export-ass <project> --subtitle-id <id> --destination exports/review/subtitles.ass
```
