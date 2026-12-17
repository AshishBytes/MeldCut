# Configuration

Configuration is kept outside Python source. The current implementation supports the settings
below; files may also contain forward-looking values that are not yet consumed by the runtime.

## Python and FFmpeg

The package requires Python 3.11 or newer and declares no third-party runtime packages. FFmpeg and
FFprobe must be installed separately for technical media inspection and rendering.

Executable resolution order:

1. `PATH` (`ffmpeg` and `ffprobe`).
2. `MELDCUT_FFMPEG` and `MELDCUT_FFPROBE` environment variables (`AI_VIDEO_STUDIO_*` fallback supported).
3. `config/media-tools.json` `ffmpeg_path` and `ffprobe_path` values.

PATH is checked first. If a tool is not on PATH, set an absolute path in PowerShell; the environment
value is checked before the JSON config value:

```powershell
$env:MELDCUT_FFMPEG = 'C:\Tools\ffmpeg\bin\ffmpeg.exe'
$env:MELDCUT_FFPROBE = 'C:\Tools\ffmpeg\bin\ffprobe.exe'
studio render status gps-explainer
```

The exact paths above are examples; set them to the executables installed on your computer. The
safe variable names are also listed in `.env.example`. The CLI does not load `.env` automatically.
If PATH has no executable and the selected explicit path does not exist, the CLI reports an error.

## Configuration files

| File | Current use |
|---|---|
| `config/media-tools.json` | FFmpeg/FFprobe paths and environment-variable names. |
| `config/audio-providers.json` | Enables the VoiceStudio local adapter and sets default model, voice, speed, guidance scale, retry count, and request text limit. |
| `config/reels-profile.json` | Documents the current 9:16, 1080x1920, 24 FPS, MP4/H.264/AAC profile. The render model currently uses these fixed defaults in code rather than dynamically reading this file. |
| `config/subtitles.json` | ASS caption layout, typography, highlighting, and timing constraints. |
| `config/flow-pricing.json` | Editable Flow estimates. Its price registry is intentionally empty pending verification. |
| `workspaces/.studio-web/presets.json` | Named reusable caption styles created in the local web app. These are separate from project artifacts and only use Remotion's supported caption fields. |

## VoiceStudio

Install and start the VoiceStudio desktop app. It serves the documented local API at
`http://127.0.0.1:3900/v1` by default. The CLI uses WAV output, validates it through FFprobe, and
records model, voice, speed, guidance scale, language, retry count, chunk count, and exact script
hash. Scripts longer than the API's 4096-character request limit are split at sentence/word
boundaries and WAV chunks are combined with a short pause.

Runtime defaults live in `config/audio-providers.json`; environment values override the defaults.
The CLI does not load `.env` automatically. In PowerShell, configure overrides in the current shell:

```powershell
$env:VOICESTUDIO_BASE_URL = 'http://127.0.0.1:3900/v1'
$env:VOICESTUDIO_VOICE = 'default'
$env:VOICESTUDIO_MODEL = 'omnivoice'
$env:VOICESTUDIO_SPEED = '1.0'
$env:VOICESTUDIO_GUIDANCE_SCALE = '2.0'
studio audio provider test gps-explainer --provider voicestudio_local_api
studio audio generate gps-explainer
```

Leave `VOICESTUDIO_API_KEY` blank for local loopback usage. A remote endpoint must use HTTPS and
provide `VOICESTUDIO_API_KEY` (or the VoiceStudio-compatible `OMNIVOICE_API_KEY`) through the
environment. Credentials are never stored in project artifacts or logged. The documented speech
endpoint supports speed and guidance scale but does not expose pitch. For all request fields see the
[VoiceStudio local API reference](https://dev.voicestudio.sh/docs/api-reference/audio).

Google Flow remains the manual browser workflow tracked by `studio flow`. Google's public Gemini
video API is a different product and is not enabled by these settings; see
[Google Flow](https://labs.google/fx/tools/flow) and the separate [Gemini video API](https://ai.google.dev/gemini-api/docs/video).

## Current fixed or unsupported settings

- New project validation currently enforces 9:16, 1080x1920, and 24 FPS.
- Video/audio output is MP4 with H.264/AAC; the render service uses yuv420p.
- Retry count, parallel generation limits, music/SFX levels, and audio ducking are not configurable
  because those production operations are not implemented.
- ASS appearance can be adjusted in `config/subtitles.json`; manual alignment remains required.
- Flow pricing entries are not authoritative unless each entry has a verified status and source.

After changing configuration, run the relevant CLI validation or tests. Never include a secret in a
committed `.env.example`; it contains only non-secret executable-path keys.
# Optional local integrations

PyCaps is not added to the main Studio dependencies because it supports Python 3.10–3.12 while the existing Studio environment may use another supported Python. Install it in the repository-local `.pycaps-venv` from `requirements-pycaps.txt`. Remotion versions are pinned and aligned in the root `package.json`; do not add `^` ranges or mix `remotion`/`@remotion/*` versions. Node/npm, FFmpeg and FFprobe must be available on PATH.
