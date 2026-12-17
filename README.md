# AI Video Studio

**AI Video Studio** is a local-first Python + React/FastAPI workspace for **Live & VOD AI Clipping**, **Reference-Driven AI Video Editing**, **Scripted Vertical Production**, and **Multi-Channel / Multi-Platform Distribution** (**YouTube Shorts → Instagram Reels → X**).

## Key Capabilities

- **Live & VOD AI Clipper**: OBS WebSocket & 90s Replay Buffer integration, adaptive Shout / Chat-spike / Hotkey triggers, `yt-dlp` & local VOD ingest, pause-snapped cutting (`>= 0.25s`), configurable multimodal AI scoring/captions, `-14 LUFS` loudness normalization, and 9:16 split-screen FFmpeg rendering.
- **Reference-Driven AI Editor**: Workspaces with `raw_footage/`, `references/NOTES.txt`, `b_rolls/`, and `STYLE_RULES.md`, enforcing Storyboard Approval → Critic Gate (`>= 9.7/10`, `0` blockers) → Human Approval.
- **Multi-Channel & Multi-Platform Distribution**: Manage multiple channels (`config/channels.json`), choose AI providers per task (`config/ai-providers.json` across Gemini, Claude, OpenAI, Ollama), and syndicate to **YouTube Shorts (Private-first)**, **Instagram Reels**, and **X**.
- **Scripted Studio Pipeline**: Deterministic CLI (`studio`) and browser workspace for research, versioned script approval, VoiceStudio TTS, manual Google Flow lifecycle, PyCaps word timings, and Remotion 1080×1920 rendering.

## Browser workspace

Double-click [`start.bat`](start.bat) to prepare dependencies, build the React frontend, start the FastAPI server on loopback, and open [http://127.0.0.1:8766](http://127.0.0.1:8766).
Run `.\.venv\Scripts\studio.exe doctor` (or open **Channels & AI** in the UI) to verify Python, FFmpeg/FFprobe, NVIDIA GPU, PyCaps, Remotion, and `.env` API keys.

## Install

Requires Python 3.11 or newer and FFmpeg/FFprobe for media inspection and rendering. Install
FFmpeg separately using a trusted distribution, then install this project:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e .
studio --help
```

## Quick start

```powershell
studio init gps-explainer
studio status gps-explainer
```

Put the source material in `workspaces/projects/gps-explainer/input/`. Use the guides in `docs/` to
prepare and approve narration, generate or import a voiceover, plan scenes, submit Flow prompts
manually, register reviewed clips, render, and validate the final MP4.

```powershell
studio script list gps-explainer
studio audio generate gps-explainer
studio audio status gps-explainer
studio scenes validate gps-explainer
studio flow status gps-explainer
studio render execute gps-explainer
studio render validate gps-explainer
studio status gps-explainer
```

`studio audio generate` produces the voiceover in one command when VoiceStudio is running and
configured. `studio render execute` renders after approved clips and verified narration are
available. Google Flow clip generation still requires the Flow web app and manual confirmation; see
[known limits](docs/GETTING_STARTED.md#what-is-and-is-not-automated).

## Read next

- [Getting started](docs/GETTING_STARTED.md): beginner guide and worked science explainer.
- [End-to-end workflow](docs/WORKFLOW.md): stage inputs, commands, outputs, recovery, and success
  criteria.
- [Command reference](docs/COMMAND_REFERENCE.md): every implemented command.
- [Configuration](docs/CONFIGURATION.md): media tools and provider state.
- [Optional research](docs/RESEARCH_WORKFLOW.md): supplied sources, Codex research, and skip path.
- [Troubleshooting](docs/TROUBLESHOOTING.md): common failures and recovery.
- [Project structure](docs/PROJECT_STRUCTURE.md): workspace paths and artifact lifecycle.
- [Current project state](docs/PROJECT_STATE.md): progress and session handoff.
- [Architecture decisions](docs/DECISIONS.md) and [changelog](docs/CHANGELOG.md).

## Development checks

```powershell
python -m unittest discover -s tests -v
python -m compileall -q src tests
```

See [AGENTS.md](AGENTS.md) for session-start context recovery and permanent repository rules.
