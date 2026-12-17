# AI Video Studio

**Turn live streams, VODs, raw footage, and scripts into vertical short-form videos—clipped, edited, loudness-normalized, and distributed from your own machine.**

![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)
![React](https://img.shields.io/badge/Frontend-React%20%2B%20Vite-61DAFB?logo=react&logoColor=black)
![FastAPI](https://img.shields.io/badge/Backend-FastAPI-009688?logo=fastapi&logoColor=white)
![Remotion](https://img.shields.io/badge/Renderer-Remotion%204.0-0B84F3)
![FFmpeg](https://img.shields.io/badge/Media-FFmpeg%20%2F%20FFprobe-007808?logo=ffmpeg&logoColor=white)
![License](https://img.shields.io/badge/License-Add%20LICENSE-lightgrey)

AI Video Studio combines a deterministic Python CLI (`studio`) and a local React + FastAPI workspace (`127.0.0.1:8766`) so creators stay in control of their media, API keys, and upload gates—without locking into a single cloud SaaS or LLM.

---

## Key Features

- **Live & VOD AI Clipper (`src/ai_video_studio/clipper/`)**
  - Connects to **OBS WebSocket** (90s Replay Buffer auto-restart) with adaptive **Shout** (`+13 dB` rolling baseline), **Chat Spike / Hype-Word**, and **Hotkey** triggers merged on a 40s cooldown.
  - Ingests local recordings, browser-uploaded MP4/MKV/MOV files, or stream URLs (`yt-dlp`), snaps cuts to `>= 0.25s` inter-word pauses, masks profanity, and renders **1080×1920 split-screen or full-frame** clips at **-14 LUFS**.
- **Reference-Driven AI Editor (`src/ai_video_studio/editor/`)**
  - Organizes sessions around `raw_footage/`, timestamped `references/NOTES.txt`, `b_rolls/`, and per-channel `STYLE_RULES.md`.
  - Enforces a two-step quality gate: **Storyboard Approval → Critic Review (`>= 9.7/10` with `0` blockers) → Human Approval**.
- **Configurable AI Brain (`config/ai-providers.json`)**
  - Route `understand_audio`, `score_virality`, `plan_edit`, and `critic_review` independently across **Gemini**, **Claude**, **OpenAI**, or local **Ollama**—with secrets kept strictly in `.env`.
- **Multi-Channel & Multi-Platform Distribution (`src/ai_video_studio/publishing/`)**
  - Manage per-channel handles, caption languages, facecam crops, and score thresholds (`config/channels.json`).
  - Syndicate approved videos to **YouTube Shorts (Private-first with 7-day `invalid_grant` OAuth alerts)**, **Instagram Reels**, and **X**.
- **Scripted Studio Pipeline & Diagnostics**
  - Includes `studio doctor` environment checks (Python, FFmpeg/FFprobe, NVIDIA GPU, PyCaps/`faster-whisper`, Remotion, AI keys, disk space) plus versioned research, script approval, VoiceStudio TTS, PyCaps word timings, and Remotion rendering.

---

## Quick Start

### Prerequisites

- **Python 3.11+**
- **Node.js & npm** (for the React workspace and Remotion)
- **FFmpeg & FFprobe** on `PATH` (or configured via `AI_VIDEO_STUDIO_FFMPEG` / `AI_VIDEO_STUDIO_FFPROBE`)
- *(Optional)* NVIDIA GPU (`nvidia-smi`) for faster `faster-whisper` transcription, `yt-dlp` for URL ingest, and OBS Studio 28+ for live replay clipping

### Installation

```powershell
git clone https://github.com/AshishBytes/ai-video-studio.git
cd ai-video-studio

python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[web]"

copy .env.example .env
copy config\channels.example.json config\channels.json
npm install
```

### Basic Usage

**1. Verify your environment:**
```powershell
studio doctor
```

**2. Launch the all-in-one browser workspace (Windows):**
```powershell
.\start.bat
```
This builds the React UI (`web/dist/`) and opens [http://127.0.0.1:8766](http://127.0.0.1:8766) with **Home**, **AI Clipper**, **AI Editor**, **Distribute**, **Channels & AI**, and **Studio Projects**.

**3. Or run workflows from the CLI:**
```powershell
# Ingest and render a 9:16 clip from a local VOD
studio clipper ingest C:\streams\vod.mp4 --channel default --start 120 --end 172
studio clipper list
studio clipper render <clip_id>

# Create a reference-driven AI edit workspace
studio editor create "Episode 1 Breakdown" --channel default

# Check platform upload readiness across configured channels
studio publish readiness
```

---

## Project Architecture

```text
ai-video-studio/
├── config/                     # Provider routing, clipper triggers, channel & media profiles
│   ├── ai-providers.json       # Per-task LLM routing (Gemini / Claude / OpenAI / Ollama)
│   ├── channels.example.json   # Template for multi-channel handles & upload policies
│   └── clipper.json            # Replay buffer, shout/chat thresholds, look presets
├── src/ai_video_studio/
│   ├── cli/                    # `studio` CLI entry point (doctor, clipper, editor, publish, ...)
│   ├── core/                   # Environment diagnostics (`doctor.py`), config loader, logging
│   ├── providers/              # Configurable AI provider registry & task router
│   ├── channels/               # Multi-channel profile registry & atomic persistence
│   ├── clipper/                # OBS WebSocket, triggers, pause-snapping, analyzer, 9:16 renderer
│   ├── editor/                 # Reference notes parser, STYLE_RULES.md, 9.7+ critic gate
│   ├── publishing/             # YouTube Shorts (Private-first), Instagram Reels, X adapters
│   ├── integrations/           # Remotion & PyCaps orchestration
│   ├── web/                    # FastAPI server, SQLite job queue, REST/SSE endpoints
│   └── phase1..5c / assets / budget / projects
│                               # Deterministic scripted video pipeline & FFmpeg toolchain
├── web/                        # React + TypeScript + Vite UI (`ClipperPage`, `AIEditorPage`, ...)
├── remotion/                   # Remotion 4.0.542 vertical video compositions
├── schemas/                    # JSON contracts for artifacts and manifests
├── docs/                       # Architecture, workflow, and command guides
└── tests/                      # Unit & FastAPI integration test suite
```

---

## Documentation

- [Getting started](docs/GETTING_STARTED.md) · [End-to-end workflow](docs/WORKFLOW.md) · [Command reference](docs/COMMAND_REFERENCE.md)
- [Configuration](docs/CONFIGURATION.md) · [Troubleshooting](docs/TROUBLESHOOTING.md) · [Project state](docs/PROJECT_STATE.md)
- [Architecture decisions](docs/DECISIONS.md) · [Changelog](docs/CHANGELOG.md) · [Agent instructions](AGENTS.md)

---

## Contributing & License

Contributions are welcome! Before opening a pull request:

1. Create a feature branch from `master`.
2. Run Python verification and the frontend build:
   ```powershell
   .\.venv\Scripts\python.exe -m unittest discover -s tests -v
   .\.venv\Scripts\python.exe -m compileall -q src tests
   npm run web:build
   ```
3. Never commit `.env`, OAuth tokens (`*_client.json`, `*_token.json`), personal `config/channels.json`, or `workspaces/` media.

**License:** No `LICENSE` file is currently committed in the repository root. Add a `LICENSE` file (for example, MIT or Apache-2.0) before public release.
