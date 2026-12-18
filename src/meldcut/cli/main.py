"""Entry point for the ``studio`` command."""

from __future__ import annotations

import argparse
import json
import logging
import shutil
import subprocess
import sys
from pathlib import Path

from meldcut import __version__
from meldcut.clipper.service import ClipperService
from meldcut.core.doctor import format_doctor_report, run_doctor
from meldcut.editor.service import EditorService
from meldcut.publishing.service import DistributionService
from meldcut.core.logging import configure_logging
from meldcut.projects.service import ProjectError, ProjectService
from meldcut.projects.status import ProjectStatusService
from meldcut.phase1.services import FactCheckService, ResearchService, ScriptService
from meldcut.phase2.services import FlowPromptService, ScenePlanService
from meldcut.assets.service import AssetService
from meldcut.budget.service import BudgetService
from meldcut.phase4.service import AudioService
from meldcut.phase5a.service import RenderService
from meldcut.phase5b.service import SubtitleService
from meldcut.phase5b.mfa import MFAService
from meldcut.phase5c.service import QualityAssuranceService
from meldcut.integrations.remotion import (
    generate_captions, pycaps_status, remotion_status, render as remotion_render,
    validate_output as validate_remotion_output,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="meldcut",
        description="CLI-first MeldCut workspace for intelligent clipping, editing, and vertical video publishing.",
    )
    parser.add_argument("--verbose", action="store_true", help="enable debug logging")
    subparsers = parser.add_subparsers(dest="command")

    subparsers.add_parser("version", help="show the installed Studio version")

    doctor_parser = subparsers.add_parser("doctor", help="check local tools, GPU, AI providers, and disk space")
    doctor_parser.add_argument("--json", action="store_true", help="output machine-readable JSON")

    clipper_parser = subparsers.add_parser("clipper", help="live & VOD AI clipper")
    clipper_sub = clipper_parser.add_subparsers(dest="clipper_command", required=True)
    clipper_sub.add_parser("status", help="show clipper status")
    clipper_sub.add_parser("list", help="list captured clips")
    p_ingest = clipper_sub.add_parser("ingest", help="ingest a local VOD file or stream URL")
    p_ingest.add_argument("source", help="file path or URL")
    p_ingest.add_argument("--channel", default="default")
    p_ingest.add_argument("--url", action="store_true", help="treat source as a URL for yt-dlp")
    p_ingest.add_argument("--start", type=float, default=0.0)
    p_ingest.add_argument("--end", type=float, default=52.0)
    p_render_clip = clipper_sub.add_parser("render", help="render a 9:16 clip")
    p_render_clip.add_argument("clip_id")

    editor_parser = subparsers.add_parser("editor", help="reference-driven AI video editor")
    editor_sub = editor_parser.add_subparsers(dest="editor_command", required=True)
    editor_sub.add_parser("list", help="list editor sessions")
    p_ed_create = editor_sub.add_parser("create", help="create an AI editor session")
    p_ed_create.add_argument("title")
    p_ed_create.add_argument("--channel", default="default")

    publish_parser = subparsers.add_parser("publish", help="multi-channel & multi-platform distribution")
    publish_sub = publish_parser.add_subparsers(dest="publish_command", required=True)
    publish_sub.add_parser("readiness", help="check platform credentials for all channels")
    publish_sub.add_parser("jobs", help="list distribution jobs")

    brain_parser = subparsers.add_parser("brain", help="manage Controller Brain and per-channel Page Brains")
    brain_sub = brain_parser.add_subparsers(dest="brain_command", required=True)
    brain_sub.add_parser("controller", help="show global Controller Brain")
    p_brain_page = brain_sub.add_parser("page", help="show a channel's Page Brain")
    p_brain_page.add_argument("channel_id")
    p_brain_lesson = brain_sub.add_parser("lesson", help="record a lesson in Controller or Page Brain")
    p_brain_lesson.add_argument("summary")
    p_brain_lesson.add_argument("--channel", default="", help="channel_id for Page Brain (omit for Controller Brain)")
    p_brain_lesson.add_argument("--kind", default="rule", choices=("win", "avoid", "qc_reject", "rule"))
    p_brain_ctx = brain_sub.add_parser("context", help="print merged Controller + Page prompt context")
    p_brain_ctx.add_argument("channel_id")
    p_brain_ctx.add_argument("--task", default="")

    status_parser = subparsers.add_parser("status", help="show project pipeline progress and next action")
    status_parser.add_argument("project", type=Path, help="project name or workspace path")
    status_parser.add_argument("--root", type=Path, default=Path("workspaces/projects"))

    init_parser = subparsers.add_parser("init", help="create a new project workspace")
    init_parser.add_argument("project_name", help="project name or slug")
    init_parser.add_argument(
        "--root", type=Path, default=Path("workspaces/projects"), help="projects root directory"
    )

    validate_parser = subparsers.add_parser("validate", help="validate a project workspace")
    validate_parser.add_argument("project", type=Path, help="project name or workspace path")
    validate_parser.add_argument(
        "--root", type=Path, default=Path("workspaces/projects"), help="projects root directory"
    )

    research_parser = subparsers.add_parser("research", help="manage research artifacts")
    research_subparsers = research_parser.add_subparsers(dest="research_command", required=True)
    research_status = research_subparsers.add_parser("status", help="show research status")
    research_status.add_argument("project", type=Path)
    research_status.add_argument("--root", type=Path, default=Path("workspaces/projects"))
    research_validate = research_subparsers.add_parser("validate", help="validate research artifacts")
    research_validate.add_argument("project", type=Path)
    research_validate.add_argument("--root", type=Path, default=Path("workspaces/projects"))
    research_radar = research_subparsers.add_parser("radar", help="collect & score trend ideas for a channel")
    research_radar.add_argument("--channel", default="default")
    research_radar.add_argument("--query", default="")
    research_radar.add_argument("--subreddit", default="")
    research_radar.add_argument("--youtube", action="store_true")
    research_radar.add_argument("--limit", type=int, default=10)

    qc_parser = subparsers.add_parser("qc", help="run pre-publish quality controller")
    qc_sub = qc_parser.add_subparsers(dest="qc_command", required=True)
    p_qc_check = qc_sub.add_parser("check", help="evaluate candidate title/media against QC gates")
    p_qc_check.add_argument("--channel", default="default")
    p_qc_check.add_argument("--title", required=True)
    p_qc_check.add_argument("--score", type=float, required=True)
    p_qc_check.add_argument("--media", default="")
    p_qc_check.add_argument("--requires-fact-check", action="store_true")
    p_qc_check.add_argument("--verified", action="store_true")

    ap_parser = subparsers.add_parser("autopilot", help="manage multi-channel autopilot queue and matrix")
    ap_sub = ap_parser.add_subparsers(dest="autopilot_command", required=True)
    ap_sub.add_parser("matrix", help="show per-channel and global autopilot stage counts")
    p_ap_list = ap_sub.add_parser("list", help="list autopilot items")
    p_ap_list.add_argument("--channel", default="")
    p_ap_enq = ap_sub.add_parser("enqueue", help="enqueue an autopilot item")
    p_ap_enq.add_argument("--channel", default="default")
    p_ap_enq.add_argument("--title", required=True)
    p_ap_enq.add_argument("--score", type=float, default=7.0)
    p_ap_enq.add_argument("--media", default="")
    p_ap_tick = ap_sub.add_parser("tick", help="advance due scheduled items")
    p_ap_tick.add_argument("--execute", action="store_true")

    ana_parser = subparsers.add_parser("analytics", help="sync post analytics and update Page Brains")
    ana_sub = ana_parser.add_subparsers(dest="analytics_command", required=True)
    p_ana_sync = ana_sub.add_parser("sync", help="sync YouTube stats for a channel")
    p_ana_sync.add_argument("--channel", default="default")
    p_ana_sync.add_argument("--window", default="24h")
    p_ana_rep = ana_sub.add_parser("report", help="list recorded snapshots for a channel")
    p_ana_rep.add_argument("--channel", default="default")

    script_parser = subparsers.add_parser("script", help="manage script artifacts")
    script_subparsers = script_parser.add_subparsers(dest="script_command", required=True)
    script_list = script_subparsers.add_parser("list", help="list script versions")
    script_list.add_argument("project", type=Path)
    script_list.add_argument("--root", type=Path, default=Path("workspaces/projects"))
    for command, help_text in (("show", "show a script version"), ("validate", "validate a script version"),
                               ("estimate", "estimate narration duration"), ("approve", "approve a script version")):
        command_parser = script_subparsers.add_parser(command, help=help_text)
        command_parser.add_argument("project", type=Path)
        command_parser.add_argument("version")
        command_parser.add_argument("--root", type=Path, default=Path("workspaces/projects"))

    fact_parser = subparsers.add_parser("fact-check", help="manage fact-check artifacts")
    fact_subparsers = fact_parser.add_subparsers(dest="fact_command", required=True)
    for command, help_text in (("status", "show fact-check status"), ("validate", "validate a fact-check")):
        command_parser = fact_subparsers.add_parser(command, help=help_text)
        command_parser.add_argument("project", type=Path)
        command_parser.add_argument("version")
        command_parser.add_argument("--root", type=Path, default=Path("workspaces/projects"))

    scenes_parser = subparsers.add_parser("scenes", help="manage adaptive scene plans")
    scenes_subparsers = scenes_parser.add_subparsers(dest="scenes_command", required=True)
    for command, help_text in (("status", "show scene-plan status"), ("validate", "validate the latest scene plan"), ("show", "show the latest scene plan")):
        command_parser = scenes_subparsers.add_parser(command, help=help_text)
        command_parser.add_argument("project", type=Path)
        command_parser.add_argument("--root", type=Path, default=Path("workspaces/projects"))

    flow_parser = subparsers.add_parser("flow", help="manage manual Google Flow prompt and generation artifacts")
    flow_subparsers = flow_parser.add_subparsers(dest="flow_command", required=True)
    for command, help_text in (("prompts", "show the latest prompt package"), ("validate", "validate prompts and scene references"), ("status", "show manual generation status")):
        command_parser = flow_subparsers.add_parser(command, help=help_text)
        command_parser.add_argument("project", type=Path)
        command_parser.add_argument("--root", type=Path, default=Path("workspaces/projects"))
    record_parser = flow_subparsers.add_parser("record", help="record a manual Flow submission")
    record_parser.add_argument("project", type=Path)
    record_parser.add_argument("shot_id")
    record_parser.add_argument("--model")
    record_parser.add_argument("--resolution")
    record_parser.add_argument("--duration", type=float, dest="requested_duration")
    record_parser.add_argument("--account-alias")
    record_parser.add_argument("--downloaded-filename")
    record_parser.add_argument("--charge", type=float, dest="actual_generation_charge")
    record_parser.add_argument("--notes", default="")
    record_parser.add_argument("--root", type=Path, default=Path("workspaces/projects"))
    review_parser = flow_subparsers.add_parser("review", help="append a manual Flow review event")
    review_parser.add_argument("project", type=Path)
    review_parser.add_argument("shot_id")
    review_parser.add_argument("--status", required=True, choices=("reviewing", "approved", "rejected"))
    review_parser.add_argument("--notes", default="")
    review_parser.add_argument("--root", type=Path, default=Path("workspaces/projects"))
    transition_parser = flow_subparsers.add_parser("transition", help="advance a manual Flow lifecycle state")
    transition_parser.add_argument("project", type=Path)
    transition_parser.add_argument("shot_id")
    transition_parser.add_argument("--status", required=True,
                                   choices=("ready_for_flow", "generated", "downloaded", "retry_pending", "failed"))
    transition_parser.add_argument("--downloaded-filename")
    transition_parser.add_argument("--action-source", default="cli")
    transition_parser.add_argument("--notes", default="")
    transition_parser.add_argument("--root", type=Path, default=Path("workspaces/projects"))

    assets_parser = subparsers.add_parser("assets", help="register and validate project assets")
    assets_sub = assets_parser.add_subparsers(dest="assets_command", required=True)
    for command in ("status", "scan", "validate", "list", "report"):
        p = assets_sub.add_parser(command); p.add_argument("project", type=Path); p.add_argument("--root", type=Path, default=Path("workspaces/projects"))
    p = assets_sub.add_parser("show"); p.add_argument("project", type=Path); p.add_argument("asset_id"); p.add_argument("--root", type=Path, default=Path("workspaces/projects"))
    p = assets_sub.add_parser("register"); p.add_argument("project", type=Path); p.add_argument("shot_id"); p.add_argument("file_path", type=Path); p.add_argument("--asset-type", default="flow_video"); p.add_argument("--asset-source", default="flow_generated"); p.add_argument("--scene-id"); p.add_argument("--attempt-id"); p.add_argument("--prompt-id"); p.add_argument("--prompt-version"); p.add_argument("--notes", default=""); p.add_argument("--root", type=Path, default=Path("workspaces/projects"))

    budget_parser = subparsers.add_parser("budget", help="estimate and record manual Flow credits")
    budget_sub = budget_parser.add_subparsers(dest="budget_command", required=True)
    for command in ("show", "report"):
        p = budget_sub.add_parser(command); p.add_argument("project", type=Path); p.add_argument("--root", type=Path, default=Path("workspaces/projects"))
    p = budget_sub.add_parser("pricing"); p.add_argument("--path", type=Path, default=Path("config/flow-pricing.json"))
    p = budget_sub.add_parser("set-balance"); p.add_argument("account"); p.add_argument("--category", required=True); p.add_argument("--balance", required=True, type=float); p.add_argument("--balance-date"); p.add_argument("--expiry-date"); p.add_argument("--notes", default="")
    p = budget_sub.add_parser("record-charge"); p.add_argument("project", type=Path); p.add_argument("shot_id"); p.add_argument("--actual-credits", required=True, type=float); p.add_argument("--attempt-id"); p.add_argument("--account-alias"); p.add_argument("--source", default="manual_flow_interface"); p.add_argument("--is-retry", action="store_true"); p.add_argument("--notes", default=""); p.add_argument("--root", type=Path, default=Path("workspaces/projects"))
    p = budget_sub.add_parser("estimate"); p.add_argument("project", type=Path); p.add_argument("--timing-basis", choices=("estimated_script", "actual_audio"), default="estimated_script"); p.add_argument("--audio-id"); p.add_argument("--audio-sha256"); p.add_argument("--root", type=Path, default=Path("workspaces/projects"))

    audio_parser = subparsers.add_parser("audio", help="generate, import, and inspect narration audio")
    audio_sub = audio_parser.add_subparsers(dest="audio_command", required=True)
    p = audio_sub.add_parser("status"); p.add_argument("project", type=Path); p.add_argument("--root", type=Path, default=Path("workspaces/projects"))
    p = audio_sub.add_parser("import"); p.add_argument("project", type=Path); p.add_argument("file", type=Path); p.add_argument("--script-version"); p.add_argument("--root", type=Path, default=Path("workspaces/projects"))
    p = audio_sub.add_parser("generate", help="generate narration from the explicitly approved script with VoiceStudio")
    p.add_argument("project", type=Path); p.add_argument("--voice"); p.add_argument("--model")
    p.add_argument("--speed", type=float); p.add_argument("--guidance-scale", type=float)
    p.add_argument("--language"); p.add_argument("--retries", type=int)
    p.add_argument("--force", action="store_true", help="create a new generation even when a matching verified output exists")
    p.add_argument("--root", type=Path, default=Path("workspaces/projects"))
    for command in ("inspect", "analyze", "show", "timeline"):
        p = audio_sub.add_parser(command); p.add_argument("project", type=Path); p.add_argument("audio_id"); p.add_argument("--root", type=Path, default=Path("workspaces/projects"))
    p = audio_sub.add_parser("align"); p.add_argument("project", type=Path); p.add_argument("audio_id"); p.add_argument("script_version"); p.add_argument("--root", type=Path, default=Path("workspaces/projects"))
    p = audio_sub.add_parser("validate"); p.add_argument("project", type=Path); p.add_argument("--root", type=Path, default=Path("workspaces/projects"))
    provider = audio_sub.add_parser("provider"); provider_sub = provider.add_subparsers(dest="provider_command", required=True)
    for command in ("status", "test"):
        p = provider_sub.add_parser(command); p.add_argument("project", type=Path); p.add_argument("--provider", default="voicestudio_local_api"); p.add_argument("--root", type=Path, default=Path("workspaces/projects"))

    subtitles_parser = subparsers.add_parser("subtitles", help="manage checksum-bound ASS subtitles")
    subtitles_sub = subtitles_parser.add_subparsers(dest="subtitles_command", required=True)
    p = subtitles_sub.add_parser("status"); p.add_argument("project", type=Path); p.add_argument("--root", type=Path, default=Path("workspaces/projects"))
    p = subtitles_sub.add_parser("transcript"); p.add_argument("project", type=Path); p.add_argument("audio_id"); p.add_argument("--root", type=Path, default=Path("workspaces/projects"))
    p = subtitles_sub.add_parser("align"); p.add_argument("project", type=Path); p.add_argument("audio_id"); p.add_argument("script_version"); p.add_argument("--root", type=Path, default=Path("workspaces/projects"))
    aligner = subtitles_sub.add_parser("aligner", help="use optional Montreal Forced Aligner integration")
    aligner_sub = aligner.add_subparsers(dest="aligner_command", required=True)
    p = aligner_sub.add_parser("status", help="detect MFA without installing or downloading anything"); p.add_argument("--root", type=Path, default=Path("workspaces/projects"))
    p = aligner_sub.add_parser("prepare", help="prepare a project-local WAV/transcript corpus"); p.add_argument("project", type=Path); p.add_argument("audio_id"); p.add_argument("script_version"); p.add_argument("--root", type=Path, default=Path("workspaces/projects"))
    p = aligner_sub.add_parser("run", help="run MFA with existing local models"); p.add_argument("project", type=Path); p.add_argument("audio_id"); p.add_argument("script_version"); p.add_argument("--dictionary", type=Path, required=True); p.add_argument("--acoustic-model", type=Path, required=True); p.add_argument("--workers", type=int); p.add_argument("--root", type=Path, default=Path("workspaces/projects"))
    p = aligner_sub.add_parser("convert", help="convert an MFA TextGrid into an importable alignment input"); p.add_argument("project", type=Path); p.add_argument("audio_id"); p.add_argument("textgrid", type=Path); p.add_argument("--script-version", default="approved"); p.add_argument("--destination", type=Path); p.add_argument("--root", type=Path, default=Path("workspaces/projects"))
    p = subtitles_sub.add_parser("import-alignment"); p.add_argument("project", type=Path); p.add_argument("audio_id"); p.add_argument("file", type=Path); p.add_argument("--root", type=Path, default=Path("workspaces/projects"))
    p = subtitles_sub.add_parser("validate"); p.add_argument("project", type=Path); p.add_argument("--root", type=Path, default=Path("workspaces/projects"))
    p = subtitles_sub.add_parser("generate"); p.add_argument("project", type=Path); p.add_argument("--alignment-id"); p.add_argument("--root", type=Path, default=Path("workspaces/projects"))
    p = subtitles_sub.add_parser("show"); p.add_argument("project", type=Path); p.add_argument("--root", type=Path, default=Path("workspaces/projects"))
    p = subtitles_sub.add_parser("approve"); p.add_argument("project", type=Path); p.add_argument("--subtitle-id"); p.add_argument("--root", type=Path, default=Path("workspaces/projects"))
    p = subtitles_sub.add_parser("export-ass"); p.add_argument("project", type=Path); p.add_argument("--subtitle-id"); p.add_argument("--destination", type=Path); p.add_argument("--root", type=Path, default=Path("workspaces/projects"))

    captions_parser = subparsers.add_parser("captions", help="generate PyCaps word-level caption data")
    captions_sub = captions_parser.add_subparsers(dest="captions_command", required=True)
    p = captions_sub.add_parser("status", help="check the dedicated PyCaps installation");
    p = captions_sub.add_parser("generate", help="transcribe audio with PyCaps"); p.add_argument("audio", type=Path); p.add_argument("destination", type=Path); p.add_argument("--model", default="tiny"); p.add_argument("--language");

    remotion_parser = subparsers.add_parser("remotion", help="inspect, preview, render, and validate Remotion")
    remotion_sub = remotion_parser.add_subparsers(dest="remotion_command", required=True)
    remotion_sub.add_parser("status", help="check the local Remotion installation")
    p = remotion_sub.add_parser("preview", help="start Remotion Studio"); p.add_argument("--port", type=int, default=3000)
    p = remotion_sub.add_parser("render", help="render a Remotion composition"); p.add_argument("project", type=Path); p.add_argument("--destination", type=Path, default=Path("outputs/remotion.mp4")); p.add_argument("--title", default="MeldCut"); p.add_argument("--captions", type=Path); p.add_argument("--root", type=Path, default=Path("workspaces/projects"))
    p = remotion_sub.add_parser("validate", help="validate a Remotion MP4 with FFprobe"); p.add_argument("file", type=Path)

    render_parser = subparsers.add_parser("render", help="prepare and render deterministic media outputs")
    render_sub = render_parser.add_subparsers(dest="render_command", required=True)
    for command in ("status", "inspect", "prepare", "timeline", "validate", "execute", "report"):
        p = render_sub.add_parser(command)
        p.add_argument("project", type=Path)
        if command in {"prepare", "timeline", "execute"}: p.add_argument("--audio-id")
        if command == "execute": p.add_argument("--subtitles", action="store_true", help="burn in the approved ASS subtitle artifact")
        if command == "inspect": p.add_argument("--asset-id")
        p.add_argument("--root", type=Path, default=Path("workspaces/projects"))
    p = render_sub.add_parser("cancel"); p.add_argument("project", type=Path); p.add_argument("render_id"); p.add_argument("--root", type=Path, default=Path("workspaces/projects"))

    qa_parser = subparsers.add_parser("qa", help="run final-render quality assurance")
    qa_sub = qa_parser.add_subparsers(dest="qa_command", required=True)
    for command in ("status",):
        p = qa_sub.add_parser(command); p.add_argument("project", type=Path); p.add_argument("--root", type=Path, default=Path("workspaces/projects"))
    for command in ("inspect", "frames", "validate", "report"):
        p = qa_sub.add_parser(command); p.add_argument("project", type=Path); p.add_argument("render_id"); p.add_argument("--root", type=Path, default=Path("workspaces/projects"))
    return parser


def main(argv: list[str] | None = None) -> int:
    if argv is None and sys.argv and Path(sys.argv[0]).stem.lower() == "studio":
        print("Note: 'studio' is a legacy alias; use 'meldcut' instead.", file=sys.stderr)
    parser = build_parser()
    args = parser.parse_args(argv)
    configure_logging(logging.DEBUG if args.verbose else logging.INFO)
    service = ProjectService()
    research_service = ResearchService()
    script_service = ScriptService()
    fact_check_service = FactCheckService()
    scene_service = ScenePlanService()
    flow_service = FlowPromptService(scene_service=scene_service)
    asset_service = AssetService()
    budget_service = BudgetService()
    audio_service = AudioService()
    render_service = RenderService()

    try:
        if args.command == "version":
            print(__version__)
            return 0
        if args.command == "doctor":
            report = run_doctor()
            if args.json:
                print(json.dumps(report.to_dict(), indent=2))
            else:
                print(format_doctor_report(report))
            return 1 if report.overall == "fail" else 0
        if args.command == "clipper":
            clipper = ClipperService()
            if args.clipper_command == "status":
                print(json.dumps(clipper.status().__dict__, indent=2))
                return 0
            if args.clipper_command == "list":
                print(json.dumps([c.__dict__ for c in clipper.list_clips()], indent=2))
                return 0
            if args.clipper_command == "ingest":
                rec = clipper.create_clip_from_vod(
                    channel_id=args.channel,
                    source=args.source,
                    start_seconds=args.start,
                    end_seconds=args.end,
                    is_url=args.url,
                )
                print(json.dumps(rec.__dict__, indent=2))
                return 0
            if args.clipper_command == "render":
                rec = clipper.render_clip(args.clip_id)
                print(json.dumps(rec.__dict__, indent=2))
                return 0
        if args.command == "editor":
            ed = EditorService()
            if args.editor_command == "list":
                print(json.dumps([s.__dict__ for s in ed.list_sessions()], indent=2))
                return 0
            if args.editor_command == "create":
                plan = ed.create_session(title=args.title, channel_id=args.channel)
                print(json.dumps(plan.__dict__, indent=2))
                return 0
        if args.command == "publish":
            dist = DistributionService()
            if args.publish_command == "readiness":
                print(json.dumps(dist.platform_readiness(), indent=2))
                return 0
            if args.publish_command == "jobs":
                print(json.dumps([j.__dict__ for j in dist.list_jobs()], indent=2))
                return 0
        if args.command == "brain":
            from dataclasses import asdict
            from meldcut.brain.service import BrainService

            brain_svc = BrainService()
            if args.brain_command == "controller":
                print(json.dumps(asdict(brain_svc.load_controller()), indent=2))
                return 0
            if args.brain_command == "page":
                print(json.dumps(asdict(brain_svc.load_page(args.channel_id)), indent=2))
                return 0
            if args.brain_command == "lesson":
                if args.channel:
                    updated = brain_svc.add_page_lesson(args.channel, kind=args.kind, summary=args.summary)
                else:
                    updated = brain_svc.add_controller_lesson(kind=args.kind, summary=args.summary)
                print(json.dumps(asdict(updated), indent=2))
                return 0
            if args.brain_command == "context":
                print(brain_svc.compose_prompt_context(args.channel_id, task=args.task))
                return 0
        if args.command == "status":
            result = ProjectStatusService().status(args.project, args.root)
            print(json.dumps(result, indent=2))
            return 0
        if args.command == "init":
            project_path = service.initialize(args.project_name, args.root)
            print(f"Created project: {project_path}")
            return 0
        if args.command == "validate":
            result = service.validate(args.project, args.root)
            print(f"Valid project: {result}")
            return 0
        if args.command == "research":
            if args.research_command == "status":
                print(research_service.status(args.project, args.root))
            elif args.research_command == "radar":
                from dataclasses import asdict
                from meldcut.research.radar import TrendRadarService

                ideas = TrendRadarService().collect(
                    args.channel,
                    query=args.query,
                    subreddit=args.subreddit,
                    include_youtube=args.youtube,
                    limit=args.limit,
                )
                print(json.dumps([{**asdict(i), "source_urls": list(i.source_urls)} for i in ideas], indent=2))
            else:
                research_service.validate(args.project, args.root)
                print("Valid research package")
            return 0
        if args.command == "qc":
            from meldcut.qc.controller import QCCheckInput, QCController

            res = QCController().evaluate(
                QCCheckInput(
                    channel_id=args.channel,
                    title=args.title,
                    score=args.score,
                    media_path=args.media,
                    requires_fact_check=args.requires_fact_check,
                    fact_check_verified=args.verified,
                )
            )
            print(json.dumps(res.to_dict(), indent=2))
            return 0 if res.passed else 1
        if args.command == "autopilot":
            from dataclasses import asdict
            from meldcut.autopilot.service import AutopilotService

            ap_svc = AutopilotService()
            if args.autopilot_command == "matrix":
                print(json.dumps(ap_svc.matrix(), indent=2))
                return 0
            if args.autopilot_command == "list":
                print(json.dumps([asdict(i) for i in ap_svc.list_items(args.channel)], indent=2))
                return 0
            if args.autopilot_command == "enqueue":
                item = ap_svc.enqueue(
                    channel_id=args.channel,
                    title=args.title,
                    score=args.score,
                    media_path=args.media,
                )
                print(json.dumps(asdict(item), indent=2))
                return 0
            if args.autopilot_command == "tick":
                processed = ap_svc.tick(execute_publish=args.execute)
                print(json.dumps([asdict(i) for i in processed], indent=2))
                return 0
        if args.command == "analytics":
            from dataclasses import asdict
            from meldcut.analytics.service import AnalyticsService

            ana_svc = AnalyticsService()
            if args.analytics_command == "sync":
                snaps = ana_svc.sync_channel(args.channel, window=args.window)
                learnings = ana_svc.apply_learnings(args.channel)
                print(json.dumps({"snapshots": [asdict(s) for s in snaps], "learnings": learnings}, indent=2))
                return 0
            if args.analytics_command == "report":
                print(json.dumps([asdict(s) for s in ana_svc.list_snapshots(args.channel)], indent=2))
                return 0
        if args.command == "script":
            if args.script_command == "list":
                for script in script_service.list(args.project, args.root):
                    print(f"{script.version}\t{script.title}\t{script.workflow_status}")
            elif args.script_command == "show":
                print(json.dumps(script_service.read(args.project, args.version, args.root).to_dict(), indent=2))
            elif args.script_command == "validate":
                script_service.validate(args.project, args.version, args.root)
                print(f"Valid script: {args.version}")
            elif args.script_command == "estimate":
                print(json.dumps(script_service.estimate(args.project, args.version, args.root), indent=2))
            else:
                approved_path = script_service.approve(args.project, args.version, args.root)
                print(f"Approved script artifact: {approved_path}")
            return 0
        if args.command == "fact-check":
            if args.fact_command == "status":
                print(fact_check_service.status(args.project, args.version, args.root))
            else:
                fact_check_service.validate(args.project, args.version, args.root)
                print(f"Valid fact-check: {args.version}")
            return 0
        if args.command == "scenes":
            if args.scenes_command == "status":
                plan = scene_service.read_latest(args.project, args.root)
                print(json.dumps({"version": plan.version, "approval_status": plan.approval_status,
                                  "timing_basis": plan.timing_basis, "shots": len(plan.shots),
                                  "estimated_total_duration": plan.estimated_total_duration}, indent=2))
            elif args.scenes_command == "validate":
                plan = scene_service.validate(args.project, args.root)
                print(f"Valid scene plan: {plan.version}")
            else:
                print(json.dumps(scene_service.read_latest(args.project, args.root).to_dict(), indent=2))
            return 0
        if args.command == "flow":
            if args.flow_command == "prompts":
                print(json.dumps(flow_service.read_latest(args.project, args.root).to_dict(), indent=2))
            elif args.flow_command == "validate":
                package = flow_service.validate(args.project, args.root)
                print(f"Valid Flow prompt package: {package.version}")
            elif args.flow_command == "status":
                print(json.dumps(flow_service.generation_status(args.project, args.root), indent=2))
            elif args.flow_command == "record":
                record = flow_service.record(args.project, args.shot_id, args.model, args.resolution,
                                              args.requested_duration, args.account_alias, args.downloaded_filename,
                                              args.actual_generation_charge, args.notes, args.root)
                print(f"Recorded manual Flow submission: {record.record_id}")
            elif args.flow_command == "review":
                event = flow_service.review(args.project, args.shot_id, args.status, args.notes, args.root)
                event_id = event.get("review_id") or event.get("transition_id") or event.get("event_id")
                print(f"Recorded Flow review: {event_id or 'identifier unavailable'}")
            else:
                event = flow_service.transition(args.project, args.shot_id, args.status, args.notes,
                                                args.action_source, args.downloaded_filename, args.root)
                print(f"Recorded Flow transition: {event['from_status']} -> {event['to_status']}")
            return 0
        if args.command == "assets":
            if args.assets_command == "register":
                record = asset_service.register(args.project, args.file_path, args.shot_id, asset_type=args.asset_type, asset_source=args.asset_source, scene_id=args.scene_id, attempt_id=args.attempt_id, prompt_id=args.prompt_id, prompt_version=args.prompt_version, notes=args.notes, root=args.root); print(json.dumps(record.to_dict(), indent=2))
            elif args.assets_command == "list": print(json.dumps(asset_service.read_manifest(args.project, args.root).to_dict(), indent=2))
            elif args.assets_command == "show":
                record = next((x for x in asset_service.read_manifest(args.project, args.root).assets if x.asset_id == args.asset_id), None)
                if record is None: raise ProjectError(f"Unknown asset: {args.asset_id}")
                print(json.dumps(record.to_dict(), indent=2))
            else:
                result = asset_service.scan(args.project, args.root) if args.assets_command in {"status", "scan"} else asset_service.validate(args.project, args.root)
                print(json.dumps(result, indent=2));
                if args.assets_command == "validate" and not result.get("valid"): return 1
            return 0
        if args.command == "budget":
            if args.budget_command == "pricing": print(json.dumps(budget_service.pricing(args.path), indent=2))
            elif args.budget_command == "set-balance": print(json.dumps(budget_service.set_balance(args.account, args.category, args.balance, balance_date=args.balance_date, expiry_date=args.expiry_date, notes=args.notes), indent=2))
            elif args.budget_command == "record-charge": print(json.dumps(budget_service.record_charge(args.project, args.shot_id, args.actual_credits, attempt_id=args.attempt_id, account_alias=args.account_alias, source=args.source, notes=args.notes, is_retry=args.is_retry, root=args.root), indent=2))
            elif args.budget_command == "show": print(json.dumps(budget_service.show(args.project, args.root), indent=2))
            elif args.budget_command == "estimate":
                timeline = audio_service.timeline(args.project, args.audio_id, args.root) if args.audio_id else None
                if args.timing_basis == "actual_audio" and (not timeline or timeline.get("status") not in {"provisional_mapping", "successful"}):
                    raise ProjectError("Actual-audio budget estimates require a verified, non-stale audio timeline")
                overrides = {item["shot_id"]: item["duration_seconds"] for item in (timeline or {}).get("shots", [])} or None
                print(json.dumps(budget_service.estimate(args.project, args.root, timing_basis=args.timing_basis, duration_overrides=overrides, audio_sha256=(timeline or {}).get("audio_sha256", args.audio_sha256)), indent=2))
            else: print(json.dumps(budget_service.report(args.project, args.root), indent=2))
            return 0
        if args.command == "audio":
            if args.audio_command == "import": print(json.dumps(audio_service.import_manual(args.project, args.file, args.script_version, args.root).to_dict(), indent=2))
            elif args.audio_command == "generate":
                artifact = audio_service.generate_voicestudio(
                    args.project, voice=args.voice, model=args.model, speed=args.speed,
                    guidance_scale=args.guidance_scale, language=args.language, retries=args.retries,
                    force=args.force, root=args.root,
                )
                print(json.dumps(artifact.to_dict(), indent=2))
                if artifact.technical_metadata.inspection_status not in {"valid", "valid_with_warnings"}:
                    return 1
            elif args.audio_command == "status": print(json.dumps({"artifacts": [item.to_dict() for item in audio_service.list(args.project, args.root)], **audio_service.generation_status(args.project, args.root)}, indent=2))
            elif args.audio_command == "validate": print(json.dumps(audio_service.validate(args.project, args.root), indent=2))
            elif args.audio_command == "inspect": print(json.dumps(audio_service.show(args.project, args.audio_id, args.root).technical_metadata.__dict__, indent=2))
            elif args.audio_command == "analyze": print(json.dumps(audio_service.analyze(args.project, args.audio_id, args.root).to_dict(), indent=2))
            elif args.audio_command == "align": print(json.dumps(audio_service.align(args.project, args.audio_id, args.script_version, args.root).to_dict(), indent=2))
            elif args.audio_command == "timeline": print(json.dumps(audio_service.timeline(args.project, args.audio_id, args.root), indent=2))
            elif args.audio_command == "show": print(json.dumps(audio_service.show(args.project, args.audio_id, args.root).to_dict(), indent=2))
            elif args.provider_command == "status": print(json.dumps(audio_service.provider_status(args.provider), indent=2))
            else:
                result = audio_service.provider_test(args.provider)
                print(json.dumps(result, indent=2))
                if result.get("status") != "available": return 1
            return 0
        if args.command == "render":
            if args.render_command == "cancel": print(json.dumps(render_service.cancel(args.project, args.render_id, args.root), indent=2))
            elif args.render_command == "status" or args.render_command == "report":
                print(json.dumps(render_service.status(args.project, args.root), indent=2))
            elif args.render_command == "inspect":
                if args.asset_id:
                    print(json.dumps(render_service.inspect_asset(args.project, args.asset_id, args.root), indent=2))
                else:
                    manifest = asset_service.read_manifest(args.project, args.root)
                    results = []
                    for asset in manifest.assets:
                        if asset.asset_type == "flow_video":
                            results.append({"asset_id": asset.asset_id, "inspection": render_service.inspect_asset(args.project, asset.asset_id, args.root)})
                    print(json.dumps({"assets": results}, indent=2))
            elif args.render_command == "timeline": print(json.dumps(render_service.timeline(args.project, args.root, args.audio_id), indent=2))
            elif args.render_command == "prepare": print(json.dumps(render_service.prepare(args.project, args.root, args.audio_id), indent=2))
            elif args.render_command == "execute": print(json.dumps(render_service.execute(args.project, args.root, args.audio_id, args.subtitles), indent=2))
            else:
                status = render_service.status(args.project, args.root)
                valid = all(item.get("status") == "complete" and item.get("validation", {}).get("valid") for item in status["renders"])
                print(json.dumps({"valid": valid, **status}, indent=2))
                if not valid: return 1
            return 0
        if args.command == "subtitles":
            subtitle_service = SubtitleService()
            mfa_service = MFAService()
            if args.subtitles_command == "status": print(json.dumps(subtitle_service.status(args.project, args.root), indent=2))
            elif args.subtitles_command == "transcript": print(json.dumps(subtitle_service.transcript_status(args.project, args.audio_id, args.root), indent=2))
            elif args.subtitles_command == "align": print(json.dumps(subtitle_service.align_status(args.project, args.audio_id, args.script_version, args.root), indent=2))
            elif args.subtitles_command == "aligner":
                if args.aligner_command == "status": print(json.dumps(mfa_service.detect().__dict__, indent=2))
                elif args.aligner_command == "prepare": print(json.dumps(mfa_service.prepare(args.project, args.audio_id, args.script_version, args.root), indent=2))
                elif args.aligner_command == "run": print(json.dumps(mfa_service.run(args.project, args.audio_id, args.script_version, dictionary=args.dictionary, acoustic_model=args.acoustic_model, workers=args.workers, root=args.root), indent=2))
                else: print(json.dumps(mfa_service.convert_to_file(args.project, args.audio_id, args.textgrid, args.script_version, args.destination, args.root), indent=2))
            elif args.subtitles_command == "import-alignment": print(json.dumps(subtitle_service.import_alignment(args.project, args.audio_id, args.file, args.root).to_dict(), indent=2))
            elif args.subtitles_command == "validate": print(json.dumps(subtitle_service.validate(args.project, args.root), indent=2))
            elif args.subtitles_command == "generate": print(json.dumps(subtitle_service.generate(args.project, args.root, args.alignment_id).to_dict(), indent=2))
            elif args.subtitles_command == "approve": print(json.dumps(subtitle_service.approve(args.project, args.root, args.subtitle_id).to_dict(), indent=2))
            elif args.subtitles_command == "export-ass": print(json.dumps(subtitle_service.export_ass(args.project, args.destination, args.root, args.subtitle_id), indent=2))
            else: print(json.dumps(subtitle_service.status(args.project, args.root), indent=2))
            return 0
        if args.command == "captions":
            if args.captions_command == "status":
                print(json.dumps(pycaps_status(), indent=2))
            else:
                print(json.dumps(generate_captions(args.audio, args.destination, args.model, args.language), indent=2))
            return 0
        if args.command == "remotion":
            if args.remotion_command == "status":
                print(json.dumps(remotion_status(), indent=2))
                return 0
            if args.remotion_command == "preview":
                npm = shutil.which("npm") or shutil.which("npm.cmd")
                if not npm:
                    raise ProjectError("npm is not available on PATH")
                process = subprocess.Popen([npm, "exec", "--", "remotion", "studio", "remotion/index.ts", "--port", str(args.port)], cwd=Path.cwd())
                print(json.dumps({"pid": process.pid, "url": f"http://localhost:{args.port}"}, indent=2))
                return 0
            if args.remotion_command == "render":
                print(json.dumps(remotion_render(args.project, args.destination, args.title, args.root, args.captions), indent=2))
                return 0
            result = validate_remotion_output(args.file)
            print(json.dumps(result, indent=2))
            return 0 if result["valid"] else 1
        if args.command == "qa":
            qa_service = QualityAssuranceService()
            if args.qa_command == "status":
                print(json.dumps({"renders": render_service.status(args.project, args.root), "qa_directory": "qa/", "manual_review_required": True}, indent=2))
            elif args.qa_command == "inspect": print(json.dumps(qa_service.inspect(args.project, args.render_id, args.root), indent=2))
            elif args.qa_command == "frames": print(json.dumps(qa_service.frames(args.project, args.render_id, args.root), indent=2))
            elif args.qa_command == "validate":
                result = qa_service.validate(args.project, args.render_id, args.root); print(json.dumps(result, indent=2)); return 0 if result["valid"] else 1
            else: print(json.dumps(qa_service.report(args.project, args.render_id, args.root), indent=2))
            return 0
        parser.print_help()
        return 0
    except ProjectError as exc:
        logging.getLogger(__name__).error("%s", exc)
        return 1


if __name__ == "__main__":
    sys.exit(main())
