# Getting started

## Open the browser workspace

On Windows, install Python 3.11+ and Node.js/npm, then double-click `start.bat`. The script prepares
the web dependencies if needed, builds the frontend, starts a loopback-only server, and opens
`http://127.0.0.1:8766`. FFmpeg/FFprobe and running provider apps are still needed for the operations
that use them. The browser workspace is a local UI over the same project files; it does not replace
the CLI or automate Google Flow. See [web app implementation status](web-app/IMPLEMENTATION_STATUS.md)
for its supported scope and limitations.

## Share a test URL

The app is intentionally bound to localhost. To let a remote tester reach it, first run `start.bat`,
install either ngrok or `cloudflared`, ensure its command is on `PATH`, and run `share.bat`. The
script verifies that the local endpoint is AI Video Studio, then starts the first available tunnel
client and prints the temporary public URL. Keep the tunnel window open while your friend tests;
closing it revokes the URL.

The web app currently has no built-in user authentication. For ngrok, you can protect the tunnel
with temporary basic authentication without putting credentials in the repository:

```powershell
$env:AI_VIDEO_STUDIO_TUNNEL_USER = "friend"
$env:AI_VIDEO_STUDIO_TUNNEL_PASSWORD = "use-a-temporary-password"
.\share.bat
```

Without those variables, treat the URL as access to the local workspace: share it only with the
intended tester, avoid exposing sensitive projects, and stop the tunnel when testing is finished. A
production deployment should add authentication and a separate workspace before public sharing.

For a Cloudflare Quick Tunnel, set `AI_VIDEO_STUDIO_TUNNEL_ALLOWED_MAIL` to one or more comma-separated
email addresses. Cloudflare Quick Tunnels are temporary and do not support the app's Server-Sent Events,
so live job progress may require refreshing the page; ngrok is the better fit for the current app.

This guide takes a new project from a supplied science script through the implemented production
steps. The CLI organizes and validates artifacts. Codex skills write research, scripts, scene plans,
and Flow prompts. VoiceStudio can generate narration through its local API; Google Flow generation
and downloads remain manual in the Flow web app.

## 1. Install prerequisites

Install Python 3.11 or newer and FFmpeg with FFprobe. FFmpeg is a separate system application; the
project does not download it.

```powershell
python --version
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e .
studio --help
```

If PowerShell blocks environment activation, use the Python executable directly:

```powershell
.\.venv\Scripts\python.exe -m pip install -e .
```

Configure media executable paths only if FFmpeg is not on `PATH`. See
[Configuration](CONFIGURATION.md). `.env.example` is a safe reference file; the CLI does not
automatically load `.env` files.

## 2. Create a project and save the original

Project names are safe slugs containing letters, numbers, hyphens, and underscores. Use a new slug
for every video so existing material is never overwritten.

```powershell
studio init gps-explainer
```

The project is at `workspaces/projects/gps-explainer/`. Save the original script in
`input/original-script.md`; the CLI does not rewrite this file.

Example PowerShell command using a complete educational script:

```powershell
@'
Your phone can pinpoint your location almost anywhere on Earth, but how does that blue dot actually find you?

Orbiting Earth, GPS satellites broadcast radio signals containing their exact position and a precise timestamp from onboard atomic clocks. For GPS positioning, your phone only receives signals. It never sends anything back to GPS satellites.

Your phone calculates how long each signal took to arrive at the speed of light, determining its distance from each satellite through trilateration. One satellite places you on a sphere. Two narrow it to a circle. Three narrow it to two points.

But your phone's clock isn't as precise as the satellites' atomic clocks. A fourth satellite provides the extra measurement needed to calculate your 3D position and correct your phone's clock error. Tiny timing differences, transformed into your position on Earth.
'@ | Set-Content -Encoding utf8 .\workspaces\projects\gps-explainer\input\original-script.md
```

## 3. Choose whether to research

Research is optional. For this factual GPS example, ask Codex to use
`.agents/skills/researcher/SKILL.md`, provide the topic and saved script, and ask it to create
`research/research.json`, `research/sources.json`, and `research/notes.md`. Save any documents you
already have under `input/research/` first. Then run:

```powershell
studio research validate gps-explainer
```

If you already have a complete, sourced script, skip research and continue. The fact-check stage
still reviews factual claims before approval. Research skill output is source-grounded; it must not
invent links or citations. See [Research workflow](RESEARCH_WORKFLOW.md).

## 4. Prepare and approve narration

Ask Codex to use `.agents/skills/script-writer/SKILL.md` with
`workspaces/projects/gps-explainer/input/original-script.md` and any research. Ask it to preserve
meaning, improve spoken clarity, and create the next versioned pair under `scripts/`. It must not
overwrite the original or approve its own draft.

For a new project, the first draft is `001`:

```powershell
studio script list gps-explainer
studio script validate gps-explainer 001
studio script estimate gps-explainer 001
```

Ask Codex to use `.agents/skills/fact-checker/SKILL.md` for that exact draft. Then validate and
explicitly approve it:

```powershell
studio fact-check validate gps-explainer 001
studio script approve gps-explainer 001
```

Approval requires a matching fact-check and creates `scripts/approved.json`. A later correction must
be a new draft version, followed by a new fact-check and explicit approval. Duration is an estimate
until actual audio is generated or imported.

## 5. Generate or import the voiceover

Start the VoiceStudio desktop app. Its local API defaults to `http://127.0.0.1:3900/v1`. Check it,
then generate WAV audio from the exact approved narration:

```powershell
studio audio provider test gps-explainer --provider voicestudio_local_api
studio audio generate gps-explainer
studio audio status gps-explainer
studio audio validate gps-explainer
```

Voice and model defaults come from `config/audio-providers.json`; override them for a run with
`--voice`, `--model`, `--speed`, `--guidance-scale`, `--language`, or `--retries`. The provider
supports speed and guidance scale but has no documented pitch parameter. `--force` creates a new generation; a matching verified result is reused
by default. Each output binds to the exact approved script checksum and is preserved under
`assets/audio/` with provider settings in `audio/manifest.json`. FFprobe is required to verify
duration, codec, sample rate, and channels. If speech was made elsewhere, import it instead:

```powershell
studio audio import gps-explainer .\path\to\voiceover.wav
```

Analysis and word alignment remain pending without a verified local engine. VoiceStudio generation
does not create pronunciation guides or claim semantic speech alignment. An optional MFA boundary
is available when MFA and its models are installed separately; it does not install dependencies or
download models:

```powershell
studio subtitles aligner status
studio subtitles aligner prepare gps-explainer <audio-id> approved
studio subtitles aligner run gps-explainer <audio-id> approved --dictionary C:\models\english.dict --acoustic-model C:\models\english.zip
studio subtitles aligner convert gps-explainer <audio-id> C:\path\to\narration.TextGrid --destination tmp/mfa/alignment-input.json
studio subtitles import-alignment gps-explainer <audio-id> .\workspaces\projects\gps-explainer\tmp\mfa\alignment-input.json
```

The converted input preserves the approved script tokens and checksums, but remains subject to
human review, especially for technical terms and suspicious intervals. See the official
[VoiceStudio local API quickstart](https://voicestudio.sh/docs/quickstart) and
[audio API reference](https://dev.voicestudio.sh/docs/api-reference/audio) for the supported
request fields and local app requirements.

## 6. Plan scenes and write visual prompts

Ask Codex to use `.agents/skills/reels-planner/SKILL.md` with the approved script, research (if
available), and project profile. It creates versioned `scenes/scene-plan-###.json`,
`scenes/continuity.json`, and `scenes/timeline-estimate.json`. Validate the plan:

```powershell
studio scenes validate gps-explainer
studio scenes show gps-explainer
```

Then ask Codex to use `.agents/skills/flow-prompt-generator/SKILL.md` with the validated plan. It
creates a versioned prompt package. Validate it:

```powershell
studio flow validate gps-explainer
studio flow prompts gps-explainer
```

Scene timing begins as an estimate. The render timeline can scale it to verified voiceover duration;
that proportional scaling is not sentence or word alignment.

## 7. Generate clips and register them

Google Flow's supported workflow in this repository is the [Flow web app](https://labs.google/fx/tools/flow);
no public clip-generation API is documented for this CLI. Submit each prompt in Flow and download
each result manually. Google's [Gemini video API](https://ai.google.dev/gemini-api/docs/video) is a
separate product. There is no `generate-clips` command. Create an incoming folder and use one stable
filename per shot:

```powershell
New-Item -ItemType Directory -Force .\workspaces\projects\gps-explainer\input\clips | Out-Null
```

For each shot, mark it ready, submit it in Flow, record the manual submission, and only then record
confirmed generation/download. For `shot-001`:

```powershell
studio flow transition gps-explainer shot-001 --status ready_for_flow
```

After you submit the prompt in Flow, record the attempt and retain its printed ID:

```powershell
$recordText = studio flow record gps-explainer shot-001 --model "Google Flow"
$attemptId = ($recordText -split ': ', 2)[1]
studio flow transition gps-explainer shot-001 --status generated --notes "Generation completed and confirmed in Flow."
studio flow transition gps-explainer shot-001 --status downloaded --downloaded-filename shot-001.mp4 --notes "Downloaded clip confirmed."
studio assets register gps-explainer shot-001 .\workspaces\projects\gps-explainer\input\clips\shot-001.mp4 --attempt-id $attemptId
studio flow review gps-explainer shot-001 --status reviewing --notes "Reviewing registered clip."
studio flow review gps-explainer shot-001 --status approved --notes "Visual review passed."
```

Repeat for each `shot_id` shown by `studio scenes show gps-explainer`. Asset approval is recorded as
an append-only review event. Do not mark a shot downloaded or approved before the matching manual
action and registered, technically validated file exist.

## 8. Render the finished video

Check readiness, then execute the render. `studio render execute` prepares normalized clips,
concatenates them in scene order, adds the latest verified narration, writes a unique MP4, and
validates its technical profile. This is one command after the prerequisites above are complete.

```powershell
studio status gps-explainer
studio render execute gps-explainer
studio render validate gps-explainer
studio render report gps-explainer
```

The output is recorded in a unique `renders/render-<id>.json` manifest and saved as
`outputs/render-<id>.mp4`. Source Flow clips and the imported voiceover remain preserved. The CLI
FFmpeg path renders narration only. The browser Remotion path also supports reviewed, versioned
music/SFX mixes in Audio Studio with track offset, source trim, volume, fades, mute and looping.

## 9. Add subtitles and run final QA

Subtitles require manually verified timing data bound to the exact approved script and audio. If you
have valid word/sentence timestamps, use the checksum-bound workflow in
[WORKFLOW.md](WORKFLOW.md#subtitles-and-audio). Automatic transcription/alignment is not installed.
To render with subtitles, an ASS artifact must be generated, reviewed, and approved first; then use
`studio render execute gps-explainer --subtitles`.

Get the latest render ID and validate/report it:

```powershell
$render = Get-ChildItem .\workspaces\projects\gps-explainer\renders\render-*.json |
    Sort-Object LastWriteTime -Descending | Select-Object -First 1 | Get-Content -Raw | ConvertFrom-Json
studio qa inspect gps-explainer $render.render_id
studio qa validate gps-explainer $render.render_id
studio qa frames gps-explainer $render.render_id
studio qa report gps-explainer $render.render_id
```

Automated QA checks technical media properties and audio signal. Watch/listen to the video to
review visuals, black frames, transitions, subtitle legibility, semantic synchronization, and
overall quality. Check current progress at any time:

```powershell
studio status gps-explainer
```

## What is and is not automated

The current system supports one-command narration generation through the VoiceStudio local API and
one-command rendering after prerequisites are ready. It does not automate Google Flow prompt
submission, generation, or downloads. Google publishes a separate Gemini video API, but that is not
the Google Flow web app and is not substituted here. `studio status` makes incomplete stages
visible; it does not mark a manual task complete.
