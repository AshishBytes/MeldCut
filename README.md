<div align="center">

<img src="web/public/branding/icon-192.png" alt="" width="80">

# MeldCut

**Turn a recording or script into a captioned vertical video.**

[Windows quick start](#windows-quick-start) · [Production workflow](docs/WORKFLOW.md) · [CLI reference](docs/COMMAND_REFERENCE.md) · [Meld](https://github.com/AshishBytes/Meld)

</div>

MeldCut combines a local React editor with a Python command line. Start with a recording to cut a highlight, or build a video scene by scene from a script. Keep the project files on your machine and review the result before publishing.

| Starting point | First step |
| --- | --- |
| A stream or long recording | Import a time range with the clipper and review the selected footage. |
| A rough cut | Create an editor project, add reference material and revise the cuts and captions. |
| A script | Approve a draft, add narration and clips, then render with Remotion or use the FFmpeg fallback. |

## Windows Quick Start

Install Git, Python 3.11 or newer, Node.js with npm, and FFmpeg with FFprobe. Open PowerShell and run the following for a fresh checkout.

```powershell
git clone https://github.com/AshishBytes/MeldCut.git
cd MeldCut
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[web]"
if (!(Test-Path .env)) { Copy-Item .env.example .env }
if (!(Test-Path config\channels.json)) { Copy-Item config\channels.example.json config\channels.json }
npm ci
.\.venv\Scripts\meldcut.exe doctor
.\start.bat
```

Open [the local editor](http://127.0.0.1:8766) once the server is ready. On later visits, double-click **start.bat**. Check the doctor output for missing tools or provider settings if a feature is unavailable.

## Try the CLI

From the repository root, create and validate a project without sending media to a provider.

```powershell
$cli = ".\.venv\Scripts\meldcut.exe"
& $cli init first-short
& $cli validate first-short
& $cli status first-short
```

Look for `workspaces/projects/first-short/project.json`. Put originals in the project’s `input/` folder. Use a new name for each project. Run `status` again as you work to see the next steps.

For a recording, replace the example path with your own video. The first command selects the opening 52 seconds. The editor command creates a separate project.

```powershell
& $cli clipper ingest "C:\streams\vod.mp4" --channel default --start 0 --end 52
& $cli editor create "Episode 1" --channel default
& $cli publish readiness
```

## Media and publishing

- **Phone footage** — Send the file to Windows with [MeldHop](https://github.com/AshishBytes/MeldHop) or use any local recording.
- **Online services** — Review provider settings before using online AI or publishing. Google Flow submission and downloads are manual.
- **Publishing** — YouTube uploads default to private. Instagram Reels needs an HTTPS staging bridge. X needs upload credentials. Check the destination and visibility before posting.
- **Quality checks** — Technical validation checks streams and duration. Watch the export with sound to catch timing, caption and editing mistakes.

## Development

```powershell
.\.venv\Scripts\python.exe -m pip install -e ".[web,web-test]"
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m compileall -q src tests
npm run web:build
```

## Environment & Migration

Use `MELDCUT_PROJECTS`, `MELDCUT_FFMPEG` and `MELDCUT_FFPROBE` to override local paths. Tunnel settings use `MELDCUT_TUNNEL_USER`, `MELDCUT_TUNNEL_PASSWORD` and `MELDCUT_TUNNEL_ALLOWED_MAIL`. Keep credentials out of version control.

Existing installations can still use `AI_VIDEO_STUDIO_*`, the `studio` CLI alias, the `ai_video_studio` Python shim and the `studio-theme` storage key. See the [migration guide](docs/MIGRATION_TO_MELDCUT.md) and [branding guide](docs/BRANDING.md).
