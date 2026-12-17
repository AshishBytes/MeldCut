# MeldCut

**Capture. Create. Publish.**

Local-first AI video creation, intelligent clipping, reference-driven editing, and multi-platform publishing.

## Meld by AshishBytes

[Explore the product family and roadmap](https://github.com/AshishBytes/Meld)

MeldCut is the video editor in the Meld family. Its companion [MeldHop](https://github.com/AshishBytes/MeldHop) transfers files between Android and Windows over a local network.

To edit a phone recording, send it to your PC with MeldHop, open the saved folder from the Windows inbox, then select the video in MeldCut. You can also start with any local recording. Neither application requires the other.

## Architecture

```mermaid
flowchart LR
  In["Live OBS / VODs / Raw Footage / Scripts"] --> Core["MeldCut Python Core (meldcut)"]
  Core --> Clip["AI Clipper (Triggers + Whisper + -14 LUFS)"]
  Core --> Edit["AI Editor (NOTES.txt + STYLE_RULES + 9.7+ Critic)"]
  Core --> Pipe["Scripted Pipeline (VoiceStudio + Remotion StudioVertical)"]
  Clip --> UI["React + FastAPI Workspace (127.0.0.1:8766)"]
  Edit --> UI
  Pipe --> UI
  UI --> Dist["Multi-Platform Distribution (YT Shorts Private -> IG Reels -> X)"]
```

## Windows Quick Start

1. Ensure **Python 3.11+**, **Node.js/npm**, and **FFmpeg/FFprobe** are installed.
2. Clone and set up the environment:
   ```powershell
   git clone https://github.com/AshishBytes/MeldCut.git
   cd MeldCut
   python -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -e ".[web,web-test]"
   copy .env.example .env
   copy config\channels.example.json config\channels.json
   npm ci
   ```
3. Run `.\.venv\Scripts\meldcut.exe doctor` to verify tools and keys, then double-click `start.bat` to open **MeldCut** at `http://127.0.0.1:8766`.

## CLI & Development

```powershell
# Primary CLI (legacy `studio` alias remains supported)
meldcut doctor
meldcut clipper ingest C:\streams\vod.mp4 --channel default --start 0 --end 52
meldcut editor create "Episode 1" --channel default
meldcut publish readiness

# Development & verification
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m compileall -q src tests
npm run web:build
```

## Environment & Migration

- Primary env prefix is **`MELDCUT_*`** (`MELDCUT_PROJECTS`, `MELDCUT_FFMPEG`, `MELDCUT_FFPROBE`, `MELDCUT_TUNNEL_USER`, `MELDCUT_TUNNEL_PASSWORD`, `MELDCUT_TUNNEL_ALLOWED_MAIL`).
- Legacy `AI_VIDEO_STUDIO_*` variables, `studio` CLI alias, `ai_video_studio` Python shim, and `studio-theme` localStorage key remain supported as fallbacks. See [Migration Guide](docs/MIGRATION_TO_MELDCUT.md) and [Branding](docs/BRANDING.md).

## Limitations

- Google Flow prompt submission and clip downloads remain manual (no public Flow generation API).
- YouTube uploads default to **PRIVATE** first; Instagram Reels and X adapters validate credentials and require your HTTPS staging bridge / OAuth 1.0a upload tokens for live posting.
- Automated QA validates technical streams and duration; subjective audiovisual review remains a human check.
