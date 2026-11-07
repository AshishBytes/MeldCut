"""Entry point for the ``studio`` command."""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from ai_video_studio import __version__
from ai_video_studio.core.logging import configure_logging
from ai_video_studio.projects.service import ProjectError, ProjectService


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
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    configure_logging(logging.DEBUG if args.verbose else logging.INFO)
    service = ProjectService()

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
        parser.print_help()
        return 0
    except ProjectError as exc:
        logging.getLogger(__name__).error("%s", exc)
        return 1


if __name__ == "__main__":
    sys.exit(main())
