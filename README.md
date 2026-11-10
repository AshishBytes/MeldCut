# AI Video Studio

AI Video Studio is a CLI-first Python workspace for producing vertical short-form videos. It keeps
project files, research, versioned narration, scene plans, manually generated clips, generated or imported audio,
FFmpeg renders, subtitles, and quality reports organized under one project manifest.

The Python CLI validates and orchestrates deterministic file operations. Codex skills perform
optional research, narration writing, fact checking, scene planning, and prompt writing. Approved
narration can be generated through the VoiceStudio desktop app's documented local API. Google Flow
prompt submission and generation remain manual because Flow has no supported public generation API
for this CLI.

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
