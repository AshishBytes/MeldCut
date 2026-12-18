---
name: blender-cinematic-renders
description: Render pure Blender 5.3+ EEVEE/OptiX 1080x1920 vertical 3D shots with PBR/PolyHaven assets, atmosphere, and compositor bloom, then assemble in MeldCut.
---

# Blender Cinematic Renders

## Purpose and responsibilities

Produce photorealistic or stylized 3D vertical shots directly in Blender 5.3+ (using RTX GPU
acceleration, EEVEE or Cycles OptiX, PolyHaven/Sketchfab/PolyPizza assets, and Compositor Fog Glow),
then assemble with VoiceStudio narration and PyCaps captions inside `workspaces/projects/<slug>/`.

## When to use

Use when the user selects `blender-cinematic-renders` and wants native Blender lighting, shaders,
volumetrics, or physics simulations rather than fast Three.js WebGL rendering.

## Required inputs

- Topic, approved script (`scripts/approved.json`), and target `channel_id`.
- Shot duration budget and sample target (default 16–32 EEVEE samples on RTX 3050 to keep render
  times practical).

## Workflow

1. **Setup & Preview First:** Always render **1 preview JPEG frame** (`1080x1920`, `AgX` color
   management, `CompositorNodeGlare` Fog Glow, Depth of Field) and inspect it before launching a
   multi-frame animation render.
2. **Render Shots Locally:** Run `blender.exe -b --python <script.py>` into
   `workspaces/projects/<slug>/tmp/blender_frames/shot_<n>/` so long renders never hit MCP timeouts.
3. **Encode & Register:** Encode frame sequences to `1080x1920` `24 FPS` H.264 MP4s via FFmpeg,
   register and approve each shot via `AssetService`, and bind `scenes/scene-plan-001.json` to
   `scripts/approved.json` SHA-256.
4. **Assemble & QC:** Render with VoiceStudio audio + PyCaps captions via project-local Remotion or
   FFmpeg, validate (`1080x1920`, `24 FPS`, `H.264/AAC`), and run `meldcut qc check`.
