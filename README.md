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

## Deferred after Phase 0

AI planning, research, scene generation, Google Flow integration or browser automation, VoiceStudio
API integration, FFmpeg/Remotion rendering, ASS subtitle generation, budgets, quality checks, and a
dashboard are intentionally not implemented yet. Google Flow remains a manual prompt/download step;
no official API or browser automation is assumed.
