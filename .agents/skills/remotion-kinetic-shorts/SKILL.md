---
name: remotion-kinetic-shorts
description: Turn text, data, stats, or changelogs into 1080x1920 kinetic typography vertical Reels inside a project's workspace Remotion directory.
---

# Remotion Kinetic Shorts

## Purpose and responsibilities

Convert scripts, data points, comparisons, or release notes into crisp 1080x1920 vertical motion-graphics
Reels using React/Remotion components stored strictly inside `workspaces/projects/<slug>/remotion/`.
Never commit or place project Remotion files in the repository root.

## When to use

Use when the user selects `remotion-kinetic-shorts` for listicles, news breakdowns, coding/AI
changelogs, stats comparisons, or quote/data-driven Reels that don't require 3D models or live footage.

## Required inputs

- Approved script (`scripts/approved.json`) or structured bullet/data items.
- Target `channel_id` and `Brain` context (`meldcut brain context <id>`).

## Workflow

1. **Initialize & Approve:** Create `workspaces/projects/<slug>/`, save sources, approve `scripts/approved.json`.
2. **Audio & Word Timings:** Generate VoiceStudio narration (`meldcut audio generate <slug> --voice voice`)
   or import audio, then run `meldcut captions generate <wav> captions/words.json --language en`.
3. **Project-Local Motion Composition:** Create `workspaces/projects/<slug>/remotion/` scenes driven
   by `words.json` timestamps (animated cards, kinetic word pops, progress bars, safe-zone margins
   keeping top 15% and bottom 20% clear of platform UI overlays).
4. **Render, Validate & QC:** Render to `workspaces/projects/<slug>/outputs/<name>.mp4` at
   `1080x1920` / `24 FPS`, validate with `meldcut remotion validate`, and run `meldcut qc check`.
