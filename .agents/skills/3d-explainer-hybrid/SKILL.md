---
name: 3d-explainer-hybrid
description: Produce fast 1080x1920 vertical 3D explainer Reels using Blender GLB exports, Three.js WebGL inside project-local Remotion, VoiceStudio narration, and PyCaps captions.
---

# 3D Explainer Hybrid (Blender GLB + Three.js + Remotion)

## Purpose and responsibilities

Build fast, high-retention 3D explainer Reels/Shorts (~35–45s) by modeling hero 3D assets in Blender,
exporting `.glb` models, and animating/compositing them in Three.js inside the project's own
`workspaces/projects/<slug>/remotion/` workspace alongside VoiceStudio narration and PyCaps captions.
Never place project-specific Remotion scenes in the repository root.

## When to use

Use when the user selects `3d-explainer-hybrid` for science, engineering, tech, space, or product
explainer topics that benefit from 3D models, cutaways, force arrows, or orbital/diagram motion.

## Required inputs

- Topic or Trend Radar idea (`meldcut research radar --channel <id>`).
- Target `channel_id` (loads `ControllerBrain + PageBrain` via `meldcut brain context <id>`).
- VoiceStudio voice profile (default `"voice"`).

## Workflow

1. **Initialize & Research:** Create `workspaces/projects/<slug>/` with `meldcut init <slug>`. Save
   verified sources in `research/`, write a 4-beat Reel-length script (~95–115 words), bind
   `scripts/fact-check-001.json` to the draft SHA-256, and approve (`scripts/approved.json`).
2. **Voice & Captions:**
   - Generate narration with `meldcut audio generate <slug> --voice voice`.
   - Generate word-level timestamps with `meldcut captions generate <wav> captions/words.json --language en`.
3. **Blender → GLB:** Build clean multi-part 3D hero assets in Blender (`blender.exe -b --python ...`)
   and export `.glb` into `workspaces/projects/<slug>/models/`.
4. **Project-Local Remotion + Three.js:** Place the Three.js scene and Remotion entry inside
   `workspaces/projects/<slug>/remotion/`, load the `.glb` via `staticFile("models/<file>.glb")`,
   and render with `npx remotion render ... --public-dir="workspaces/projects/<slug>" --gl=angle`.
5. **Validate & QC:**
   - Run `meldcut remotion validate <output.mp4>` (`1080x1920`, `24 FPS`, `H.264/AAC`).
   - Run `meldcut qc check --channel <id> --title "<title>" --score <n> --media <output.mp4>`.
   - Enqueue in Autopilot (`qc_pending` by default; never publish without explicit approval).
