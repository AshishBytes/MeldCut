# Web application architecture

## Goal and boundaries

The web application is a local browser interface over AI Video Studio's existing Python services.
It does not replace the project manifest, artifact schemas, review events, CLI, VoiceStudio adapter,
PyCaps adapter, Remotion composition, or FFmpeg pipeline. Browser actions call Python services
directly; they do not invoke `studio` through a subprocess.

The app binds to loopback by default. Google Flow generation/download remains manual. Research and
creative writing do not call an LLM unless a separately configured provider is added. A successful
technical render is not represented as subjective audiovisual approval.

## Components

- **Frontend:** React, TypeScript, and Vite. A desktop-first workspace shell provides persistent
  navigation, project context, production-stage views, media previews, and job status.
- **API:** FastAPI routes validate requests and call existing project, Phase 1, Phase 2, asset,
  audio, caption, render, and QA services. Filesystem access resolves a validated project below the
  configured workspace root; uploads are streamed through a size-limited temporary file before a
  service registers a project-owned copy.
- **Jobs:** SQLite stores job identity, operation, project slug, lifecycle state, progress, messages,
  result, and timestamps. A bounded in-process executor performs synchronous local jobs; startup
  recovery marks interrupted jobs as interrupted instead of losing their history. SSE streams
  updates and the REST job list remains available after a browser refresh.
- **Storage:** Existing `workspaces/projects/<slug>/` artifacts remain authoritative. SQLite holds
  web job state; named reusable caption presets live in `workspaces/.studio-web/presets.json` and
  UI state does not rewrite production artifacts. Script editor autosave is a separate working
  buffer; saving a script creates a new validated versioned artifact.
- **Rendering:** Existing Remotion and FFmpeg services remain responsible for composition and
  validation. The web layer exposes only capabilities supported by these engines.

## Data flow

```mermaid
flowchart LR
  Browser[React + TypeScript] -->|HTTP / SSE| API[FastAPI]
  API --> Services[Existing Python services]
  API --> Jobs[(SQLite job store)]
  Services --> ProjectFiles[Project manifests and artifacts]
  Services --> Media[Local media files]
  Jobs --> SSE[Job event stream]
  SSE --> Browser
  Services --> Providers[VoiceStudio / PyCaps / Remotion / FFmpeg]
```

## Integrity and safety rules

1. Project identifiers and existing project-relative artifact paths are preserved when projects
   are opened. The web app never regenerates imported project artifacts on load.
2. Drafts, approvals, prompts, assets, captions, and renders are versioned or append-only where the
   existing workflow requires it. Approval calls the existing validator before writing.
3. Project selection is slug-based and every resolved path is checked beneath the workspace root.
   Uploads have extension and size checks and are registered through `AssetService`.
4. Remote binding is not supported by the startup command. API credentials remain backend-only.
5. Long operations have durable job IDs and do not run on the request thread.
6. The timeline editor writes a versioned project timeline overlay, validates shot coverage, and
   applies only the supported cut/fade transitions when Remotion renders.

## Local operation

`start.bat` prepares the local Python and frontend dependencies when needed, builds the browser
assets, starts Uvicorn on `127.0.0.1:8766`, and opens that URL. The FastAPI app serves the built
frontend and `/api/*` routes from one origin. If the frontend is running in Vite development mode,
its proxy forwards `/api` to the same backend port. Port 8765 is avoided because the workspace's
local media fixture uses it.

## Extension points

New providers belong in explicit adapters, not in route handlers. Stage views should consume typed
API payloads and expose only operations implemented by a service or a validated web-specific
artifact. New render controls must be translated to the actual Remotion or FFmpeg composition and
covered by preflight validation before appearing as active controls.
