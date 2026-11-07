"""Entry point for the ``studio`` command."""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

from ai_video_studio import __version__
from ai_video_studio.core.logging import configure_logging
from ai_video_studio.projects.service import ProjectError, ProjectService
from ai_video_studio.phase1.services import FactCheckService, ResearchService, ScriptService


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="studio",
        description="CLI-first AI Video Studio for vertical short-form videos.",
    )
    parser.add_argument("--verbose", action="store_true", help="enable debug logging")
    subparsers = parser.add_subparsers(dest="command")

    subparsers.add_parser("version", help="show the installed Studio version")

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
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    configure_logging(logging.DEBUG if args.verbose else logging.INFO)
    service = ProjectService()
    research_service = ResearchService()
    script_service = ScriptService()
    fact_check_service = FactCheckService()

    try:
        if args.command == "version":
            print(__version__)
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
            else:
                research_service.validate(args.project, args.root)
                print("Valid research package")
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
        parser.print_help()
        return 0
    except ProjectError as exc:
        logging.getLogger(__name__).error("%s", exc)
        return 1


if __name__ == "__main__":
    sys.exit(main())
