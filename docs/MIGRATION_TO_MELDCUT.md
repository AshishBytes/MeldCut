# Migration Guide: AI Video Studio → MeldCut

All existing project manifests (`workspaces/projects/<slug>/`), assets, credentials, and `.venv` setups continue working without data migration.

| Area | Previous | MeldCut (Primary) | Compatibility |
|---|---|---|---|
| Python package | `ai_video_studio` | `meldcut` | Thin `ai_video_studio` shim forwards imports with `DeprecationWarning` |
| CLI command | `studio` | `meldcut` | `studio` alias remains registered (emits notice to `stderr`) |
| npm package | `ai-video-studio-remotion` | `meldcut-remotion` | `StudioVertical` composition ID preserved |
| Env vars | `AI_VIDEO_STUDIO_*` | `MELDCUT_*` | `MELDCUT_*` takes precedence; `AI_VIDEO_STUDIO_*` works as fallback |
| Theme storage | `studio-theme` | `meldcut-theme` | Reads `meldcut-theme` → `studio-theme` → `dark`; legacy key untouched |
| Health endpoint | `"application": "AI Video Studio"` | `"application": "MeldCut"` | `start.bat` detects an old `AI Video Studio` instance on `8766` and prompts restart |
| Vite dev proxy | `http://127.0.0.1:8765` | `http://127.0.0.1:8766` | Override with `MELDCUT_API_URL` |
| GitHub repo | `AshishBytes/ai-video-studio` | `AshishBytes/MeldCut` | Update local remote if needed: `git remote set-url origin https://github.com/AshishBytes/MeldCut.git` |
