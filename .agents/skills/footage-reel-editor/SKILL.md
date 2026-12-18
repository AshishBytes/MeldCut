---
name: footage-reel-editor
description: Turn raw talking-head recordings, streams, or VODs into polished 1080x1920 Reels with dead-air cuts, dynamic zooms, and safe-zone captions.
---

# Footage Reel Editor

## Purpose and responsibilities

Edit real camera/screen/stream recordings into tight vertical Reels using MeldCut's `clipper`, `editor`,
FFmpeg, PyCaps, and project-local Remotion overlays (`workspaces/projects/<slug>/remotion/`).

## When to use

Use when the user selects `footage-reel-editor` and provides raw video footage, talking-head takes,
or a stream/VOD URL or file.

## Required inputs

- Source video path or URL, plus target `channel_id`.
- Optional time range (`--start`, `--end`) or reference notes (`NOTES.txt`).

## Workflow

1. **Load Brain & Ingest:** Inspect `meldcut brain context <channel_id> --task clipper`. Ingest via
   `meldcut clipper ingest "<source>" --channel <id> --start <s> --end <e>` or create an editor
   session (`meldcut editor create "<title>" --channel <id>`).
2. **Cut & Frame:** Remove dead air/silences on natural pauses (never mid-word), apply 9:16 crop or
   facecam split-screen, add subtle punch-in zooms on emphasis beats, and normalize audio to `-14 LUFS`.
3. **Captions & Polish:** Generate PyCaps word-level timings (`meldcut captions generate`), keep
   captions inside safe vertical bounds without covering the speaker's face, and optionally add
   reviewed music/SFX.
4. **Render & QC:** Render final `1080x1920` / `24 FPS` MP4, run `meldcut qc check`, and leave in
   `qc_pending` unless explicitly approved for upload.
