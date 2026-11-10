# Command reference

All commands use the installed `studio` entry point. Unless noted, project commands accept
`--root <path>` (default: `workspaces/projects`). Pass the project slug, such as `gps-explainer`.
Run `studio <group> --help` for the parser's current help.

## Project

```text
studio --help
studio version
studio init <project-slug> [--root <path>]
studio validate <project> [--root <path>]
studio status <project> [--root <path>]
```

`status` derives the latest stage information from manifests/artifacts and saves
`reports/workflow-state.json`. It reports incomplete stages and known errors; manual generation is
not inferred.

## Research, scripts, and fact checks

The Codex skills create research/script/fact-check artifacts. The CLI validates, lists, shows,
estimates, and approves them.

```text
studio research status <project> [--root <path>]
studio research validate <project> [--root <path>]
studio script list <project> [--root <path>]
studio script show <project> <version> [--root <path>]
studio script validate <project> <version> [--root <path>]
studio script estimate <project> <version> [--root <path>]
studio script approve <project> <version> [--root <path>]
studio fact-check status <project> <version> [--root <path>]
studio fact-check validate <project> <version> [--root <path>]
```

The CLI does not call an LLM. Approved narration can be synthesized with the configured local
VoiceStudio API.

## Scenes and Flow

```text
studio scenes status <project> [--root <path>]
studio scenes validate <project> [--root <path>]
studio scenes show <project> [--root <path>]
studio flow prompts <project> [--root <path>]
studio flow validate <project> [--root <path>]
studio flow status <project> [--root <path>]
studio flow record <project> <shot-id> [--model <label>] [--resolution <label>]
    [--duration <seconds>] [--account-alias <name>] [--downloaded-filename <name>]
    [--charge <credits>] [--notes <text>] [--root <path>]
studio flow transition <project> <shot-id> --status <state>
    [--downloaded-filename <name>] [--action-source <label>] [--notes <text>] [--root <path>]
studio flow review <project> <shot-id> --status <review-state> [--notes <text>] [--root <path>]
```

`ready_for_flow`, `generated`, `downloaded`, `retry_pending`, and `failed` are transition states.
Review states are `reviewing`, `approved`, and `rejected`. Flow submit, generation, and download
events require manual confirmation. `flow review --status approved`
requires that the matching attempt's clip is registered and technically valid; the approval is also
recorded as an append-only asset-manifest review event.

## Assets and budget

```text
studio assets status <project> [--root <path>]
studio assets scan <project> [--root <path>]
studio assets validate <project> [--root <path>]
studio assets list <project> [--root <path>]
studio assets report <project> [--root <path>]
studio assets show <project> <asset-id> [--root <path>]
studio assets register <project> <shot-id> <file> [--asset-type <type>]
    [--asset-source <source>] [--scene-id <id>] [--attempt-id <id>]
    [--prompt-id <id>] [--prompt-version <version>] [--notes <text>] [--root <path>]
studio budget pricing [--path <json-file>]
studio budget estimate <project> [--timing-basis estimated_script|actual_audio]
    [--audio-id <id>] [--audio-sha256 <hash>] [--root <path>]
studio budget show <project> [--root <path>]
studio budget report <project> [--root <path>]
studio budget set-balance <account> --category <category> --balance <number>
    [--balance-date <date>] [--expiry-date <date>] [--notes <text>]
studio budget record-charge <project> <shot-id> --actual-credits <number>
    [--attempt-id <id>] [--account-alias <name>] [--source <label>]
    [--is-retry] [--notes <text>] [--root <path>]
```

Asset files are copied into project-owned type-specific folders and receive unique names. The
append-only manifest tracks hashes, inspection, and review events. Budget estimates remain
provisional until pricing entries are verified; balances and charges are manual.

## Audio

```text
studio audio status <project> [--root <path>]
studio audio generate <project> [--voice <id>] [--model <id>] [--speed <0.25..4>]
    [--guidance-scale <number>] [--language <code>] [--retries <count>] [--force] [--root <path>]
studio audio import <project> <audio-file> [--script-version <version>] [--root <path>]
studio audio inspect <project> <audio-id> [--root <path>]
studio audio analyze <project> <audio-id> [--root <path>]
studio audio show <project> <audio-id> [--root <path>]
studio audio timeline <project> <audio-id> [--root <path>]
studio audio align <project> <audio-id> <script-version> [--root <path>]
studio audio validate <project> [--root <path>]
studio audio provider status <project> [--provider <name>] [--root <path>]
studio audio provider test <project> [--provider <name>] [--root <path>]
```

`audio provider test` performs a read-only VoiceStudio health check. `audio generate` uses the exact
approved script and writes a new immutable WAV asset under `assets/audio/`. Matching verified
outputs are reused; `--force` creates another output. Failed/interrupted requests are recorded in
`audio/generation-log.json`. FFprobe must confirm an audio stream and positive duration before the
command returns success. Manual import remains available. VoiceStudio pitch control is not exposed
by the documented endpoint. Google Flow clip generation is a manual web workflow; there is no
`generate-clips` command because no public Flow API contract is available to this CLI.

## Subtitles

```text
studio subtitles status <project> [--root <path>]
studio subtitles transcript <project> <audio-id> [--root <path>]
studio subtitles align <project> <audio-id> <script-version> [--root <path>]
studio subtitles aligner status
studio subtitles aligner prepare <project> <audio-id> <script-version> [--root <path>]
studio subtitles aligner run <project> <audio-id> <script-version>
    --dictionary <local-dictionary> --acoustic-model <local-acoustic-model>
    [--workers <count>] [--root <path>]
studio subtitles aligner convert <project> <audio-id> <textgrid>
    [--script-version <version>] [--destination <project-relative-path>] [--root <path>]
studio subtitles import-alignment <project> <audio-id> <file> [--root <path>]
studio subtitles validate <project> [--root <path>]
studio subtitles generate <project> [--alignment-id <id>] [--root <path>]
studio subtitles show <project> [--root <path>]
studio subtitles approve <project> [--subtitle-id <id>] [--root <path>]
studio subtitles export-ass <project> [--subtitle-id <id>]
    [--destination <project-relative-path>] [--root <path>]
```

`aligner status` detects an independently installed MFA executable. `prepare` creates a unique
project-local corpus containing a copy of the verified WAV and the exact approved transcript.
`run` invokes a locally installed MFA legacy-model command with caller-supplied dictionary and
acoustic-model files; it never installs MFA or downloads models. `convert` parses MFA long or short
Praat TextGrid word tiers and writes a new checksum-bound JSON input. Import it separately with
`import-alignment`; the import refuses stale checksums, mismatches, invalid intervals, overlaps,
unexpected words, and incomplete sentence coverage. The converted artifact remains
`manually_aligned` until a human reviews it, with word/sentence provenance `engine_verified`.
Automatic transcript/alignment remains unavailable when MFA is absent. Export creates a
checksum-verified copy inside the project and refuses overwrites.

## Rendering and QA

```text
studio render status <project> [--root <path>]
studio render inspect <project> [--asset-id <id>] [--root <path>]
studio render timeline <project> [--audio-id <id>] [--root <path>]
studio render prepare <project> [--audio-id <id>] [--root <path>]
studio render execute <project> [--audio-id <id>] [--subtitles] [--root <path>]
studio render validate <project> [--root <path>]
studio render report <project> [--root <path>]
studio render cancel <project> <render-id> [--root <path>]
studio qa status <project> [--root <path>]
studio qa inspect <project> <render-id> [--root <path>]
studio qa frames <project> <render-id> [--root <path>]
studio qa validate <project> <render-id> [--root <path>]
studio qa report <project> <render-id> [--root <path>]
```

`studio render execute` is the single final assembly command. It prepares normalized clips, arranges
them in shot order, maps narration audio, and validates the output. `studio render prepare` is an
optional inspection/preparation operation; executing also prepares its own unique clip derivatives.
Render outputs are unique; source media is retained. Background music and sound effects are not
currently mixed.

## Tests and checks

```powershell
python -m unittest discover -s tests -v
python -m compileall -q src tests
```
# Optional PyCaps and Remotion commands

Use the Studio `.venv` for the CLI. Activate the dedicated PyCaps environment only when using PyCaps directly:

```powershell
.\.pycaps-venv\Scripts\Activate.ps1
pycaps --help
```

```powershell
studio captions status
studio captions generate .\path\to\narration.wav .\workspaces\projects\<slug>\captions\words.json --model tiny --language en
studio remotion status
studio remotion preview
studio remotion render <project> [--captions captions/words.json] [--destination outputs/remotion.mp4]
studio remotion validate .\workspaces\projects\<slug>\outputs\remotion.mp4
```

`remotion render` consumes the project manifest directly: it selects the validated scene plan,
approved registered clips in shot order, verified narration, and the latest PyCaps JSON when
`--captions` is omitted. Caption JSON must contain `provider: pycaps` and a matching
`audio_sha256`. The render uses exact word times, verified narration duration, 1080x1920/24,
source-aspect-ratio cover fitting, muted source audio, cut/fade transitions, readable line
wrapping, and active-word highlighting. It validates H.264/AAC streams and duration with FFprobe.
Existing `studio render execute` remains the FFmpeg fallback.
