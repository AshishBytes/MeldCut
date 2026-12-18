"""Persistent hierarchical memory service (Controller Brain + Page Brains)."""

from __future__ import annotations

import json
import os
import tempfile
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from meldcut.brain.models import BrainLesson, ControllerBrain, PageBrain
from meldcut.channels.registry import CHANNEL_ID_PATTERN, load_channels
from meldcut.core.config import ConfigError
from meldcut.projects.service import ProjectError

DEFAULT_BRAIN_ROOT = Path("workspaces/brain")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".brain-", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
        os.replace(tmp_name, path)
    except Exception:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise


def _atomic_write_json(path: Path, payload: dict[str, Any]) -> None:
    _atomic_write_text(path, json.dumps(payload, indent=2) + "\n")


def _parse_lessons(raw: Any) -> tuple[BrainLesson, ...]:
    if not isinstance(raw, list):
        return ()
    lessons: list[BrainLesson] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        lessons.append(
            BrainLesson(
                lesson_id=str(item.get("lesson_id") or f"lsn-{uuid4().hex[:8]}"),
                kind=str(item.get("kind", "rule")),
                summary=str(item.get("summary", "")).strip(),
                source=str(item.get("source", "manual")),
                created_at=str(item.get("created_at", "")),
            )
        )
    return tuple(lessons)


def _str_tuple(raw: Any) -> tuple[str, ...]:
    if not isinstance(raw, (list, tuple)):
        return ()
    return tuple(str(x).strip() for x in raw if str(x).strip())


class BrainService:
    """Manages global ControllerBrain and per-channel PageBrain storage and prompt context."""

    def __init__(self, root: Path = DEFAULT_BRAIN_ROOT) -> None:
        self.root = root.resolve()
        self.pages_dir = self.root / "pages"
        self.controller_json_path = self.root / "controller.json"
        self.controller_md_path = self.root / "CONTROLLER_RULES.md"

    def _validate_channel_id(self, channel_id: str) -> str:
        cid = channel_id.strip()
        if not CHANNEL_ID_PATTERN.match(cid):
            raise ProjectError(
                f"Invalid channel_id '{channel_id}'. Use 1-48 lowercase letters, digits, '-' or '_'."
            )
        return cid

    def _page_json_path(self, channel_id: str) -> Path:
        cid = self._validate_channel_id(channel_id)
        return self.pages_dir / f"{cid}.json"

    def _page_md_path(self, channel_id: str) -> Path:
        cid = self._validate_channel_id(channel_id)
        return self.pages_dir / f"{cid}_RULES.md"

    def load_controller(self) -> ControllerBrain:
        """Load the global ControllerBrain, returning defaults if not yet persisted."""
        if not self.controller_json_path.is_file():
            return ControllerBrain()
        raw = json.loads(self.controller_json_path.read_text(encoding="utf-8"))
        return ControllerBrain(
            schema_version=int(raw.get("schema_version", 1)),
            global_guidelines=_str_tuple(raw.get("global_guidelines")) or ControllerBrain().global_guidelines,
            anti_strike_rules=_str_tuple(raw.get("anti_strike_rules")) or ControllerBrain().anti_strike_rules,
            default_formats=_str_tuple(raw.get("default_formats")) or ControllerBrain().default_formats,
            min_qc_score=float(raw.get("min_qc_score", 6.0)),
            lessons=_parse_lessons(raw.get("lessons")),
            updated_at=str(raw.get("updated_at", "")),
        )

    def save_controller(self, brain: ControllerBrain) -> ControllerBrain:
        """Persist ControllerBrain JSON and regenerate CONTROLLER_RULES.md."""
        updated = ControllerBrain(
            schema_version=brain.schema_version,
            global_guidelines=brain.global_guidelines,
            anti_strike_rules=brain.anti_strike_rules,
            default_formats=brain.default_formats,
            min_qc_score=brain.min_qc_score,
            lessons=brain.lessons,
            updated_at=_now(),
        )
        payload = asdict(updated)
        payload["global_guidelines"] = list(updated.global_guidelines)
        payload["anti_strike_rules"] = list(updated.anti_strike_rules)
        payload["default_formats"] = list(updated.default_formats)
        payload["lessons"] = [asdict(l) for l in updated.lessons]
        _atomic_write_json(self.controller_json_path, payload)
        _atomic_write_text(self.controller_md_path, self._render_controller_markdown(updated))
        return updated

    def add_controller_lesson(self, *, kind: str, summary: str, source: str = "manual") -> ControllerBrain:
        """Append a lesson to ControllerBrain and persist."""
        current = self.load_controller()
        lesson = BrainLesson(
            lesson_id=f"lsn-{uuid4().hex[:8]}",
            kind=kind,
            summary=summary.strip(),
            source=source,
            created_at=_now(),
        )
        updated = ControllerBrain(
            schema_version=current.schema_version,
            global_guidelines=current.global_guidelines,
            anti_strike_rules=current.anti_strike_rules,
            default_formats=current.default_formats,
            min_qc_score=current.min_qc_score,
            lessons=(*current.lessons, lesson),
            updated_at=current.updated_at,
        )
        return self.save_controller(updated)

    def load_page(self, channel_id: str) -> PageBrain:
        """Load a channel's PageBrain, returning an empty template if not yet persisted."""
        cid = self._validate_channel_id(channel_id)
        path = self._page_json_path(cid)
        if not path.is_file():
            return PageBrain(channel_id=cid)
        raw = json.loads(path.read_text(encoding="utf-8"))
        return PageBrain(
            channel_id=cid,
            schema_version=int(raw.get("schema_version", 1)),
            niche=str(raw.get("niche", "")),
            target_audience=str(raw.get("target_audience", "")),
            tone=str(raw.get("tone", "")),
            do_rules=_str_tuple(raw.get("do_rules")),
            avoid_rules=_str_tuple(raw.get("avoid_rules")),
            winning_hooks=_str_tuple(raw.get("winning_hooks")),
            competitors=_str_tuple(raw.get("competitors")),
            covered_topics=_str_tuple(raw.get("covered_topics")),
            lessons=_parse_lessons(raw.get("lessons")),
            updated_at=str(raw.get("updated_at", "")),
        )

    def save_page(self, page: PageBrain) -> PageBrain:
        """Persist PageBrain JSON and regenerate its Markdown rules summary."""
        cid = self._validate_channel_id(page.channel_id)
        updated = PageBrain(
            channel_id=cid,
            schema_version=page.schema_version,
            niche=page.niche.strip(),
            target_audience=page.target_audience.strip(),
            tone=page.tone.strip(),
            do_rules=page.do_rules,
            avoid_rules=page.avoid_rules,
            winning_hooks=page.winning_hooks,
            competitors=page.competitors,
            covered_topics=page.covered_topics,
            lessons=page.lessons,
            updated_at=_now(),
        )
        payload = asdict(updated)
        for key in ("do_rules", "avoid_rules", "winning_hooks", "competitors", "covered_topics"):
            payload[key] = list(getattr(updated, key))
        payload["lessons"] = [asdict(l) for l in updated.lessons]
        _atomic_write_json(self._page_json_path(cid), payload)
        _atomic_write_text(self._page_md_path(cid), self._render_page_markdown(updated))
        return updated

    def add_page_lesson(
        self,
        channel_id: str,
        *,
        kind: str,
        summary: str,
        source: str = "manual",
    ) -> PageBrain:
        """Append a lesson to a channel's PageBrain and update avoid/win lists when relevant."""
        current = self.load_page(channel_id)
        clean_summary = summary.strip()
        lesson = BrainLesson(
            lesson_id=f"lsn-{uuid4().hex[:8]}",
            kind=kind,
            summary=clean_summary,
            source=source,
            created_at=_now(),
        )
        avoid_rules = current.avoid_rules
        winning_hooks = current.winning_hooks
        if kind in {"avoid", "qc_reject"} and clean_summary not in avoid_rules:
            avoid_rules = (*avoid_rules, clean_summary)
        elif kind == "win" and clean_summary not in winning_hooks:
            winning_hooks = (*winning_hooks, clean_summary)
        updated = PageBrain(
            channel_id=current.channel_id,
            schema_version=current.schema_version,
            niche=current.niche,
            target_audience=current.target_audience,
            tone=current.tone,
            do_rules=current.do_rules,
            avoid_rules=avoid_rules,
            winning_hooks=winning_hooks,
            competitors=current.competitors,
            covered_topics=current.covered_topics,
            lessons=(*current.lessons, lesson),
            updated_at=current.updated_at,
        )
        return self.save_page(updated)

    def list_pages(self) -> list[PageBrain]:
        """List all persisted PageBrains sorted by channel_id."""
        if not self.pages_dir.is_dir():
            return []
        pages: list[PageBrain] = []
        for path in sorted(self.pages_dir.glob("*.json")):
            pages.append(self.load_page(path.stem))
        return pages

    def compose_prompt_context(
        self,
        channel_id: str,
        *,
        task: str = "",
        style_rules_path: str = "",
    ) -> str:
        """Merge ControllerBrain, PageBrain, and optional channel style_rules_path into one prompt block."""
        controller = self.load_controller()
        page = self.load_page(channel_id)

        resolved_style_path = style_rules_path
        channel_meta = ""
        try:
            registry = load_channels()
            if page.channel_id in registry.channels:
                ch = registry.channels[page.channel_id]
                channel_meta = f"Channel: {ch.name} ({ch.handle}) | Language: {ch.language}"
                if not resolved_style_path and ch.style_rules_path:
                    resolved_style_path = ch.style_rules_path
        except ConfigError:
            pass

        lines: list[str] = ["=== CONTROLLER BRAIN (GLOBAL RULES) ==="]
        if task:
            lines.append(f"Task: {task}")
        for rule in controller.global_guidelines:
            lines.append(f"- {rule}")
        if controller.anti_strike_rules:
            lines.append("Anti-strike rules:")
            for rule in controller.anti_strike_rules:
                lines.append(f"- {rule}")
        if controller.lessons:
            lines.append("Global lessons:")
            for lsn in controller.lessons[-5:]:
                lines.append(f"- [{lsn.kind}] {lsn.summary}")

        lines.append("")
        lines.append(f"=== PAGE BRAIN ({page.channel_id}) ===")
        if channel_meta:
            lines.append(channel_meta)
        if page.niche:
            lines.append(f"Niche: {page.niche}")
        if page.target_audience:
            lines.append(f"Audience: {page.target_audience}")
        if page.tone:
            lines.append(f"Tone: {page.tone}")
        if page.do_rules:
            lines.append("Do:")
            for rule in page.do_rules:
                lines.append(f"- {rule}")
        if page.avoid_rules:
            lines.append("Avoid:")
            for rule in page.avoid_rules:
                lines.append(f"- {rule}")
        if page.winning_hooks:
            lines.append("Winning hooks:")
            for hook in page.winning_hooks[-5:]:
                lines.append(f"- {hook}")
        if page.competitors:
            lines.append(f"Competitors/references: {', '.join(page.competitors)}")

        if resolved_style_path:
            style_file = Path(resolved_style_path)
            if style_file.is_file():
                extra = style_file.read_text(encoding="utf-8").strip()
                if extra:
                    lines.extend(["", "=== CHANNEL STYLE RULES ===", extra])

        return "\n".join(lines).strip() + "\n"

    @staticmethod
    def _render_controller_markdown(brain: ControllerBrain) -> str:
        lines = ["# Controller Brain (Global Rules)", "", "## Global Guidelines"]
        lines.extend(f"- {r}" for r in brain.global_guidelines)
        lines.extend(["", "## Anti-Strike Rules"])
        lines.extend(f"- {r}" for r in brain.anti_strike_rules)
        if brain.lessons:
            lines.extend(["", "## Recent Lessons"])
            lines.extend(f"- [{l.kind}] {l.summary}" for l in brain.lessons[-10:])
        return "\n".join(lines) + "\n"

    @staticmethod
    def _render_page_markdown(page: PageBrain) -> str:
        lines = [f"# Page Brain: {page.channel_id}", ""]
        if page.niche:
            lines.append(f"- **Niche:** {page.niche}")
        if page.target_audience:
            lines.append(f"- **Audience:** {page.target_audience}")
        if page.tone:
            lines.append(f"- **Tone:** {page.tone}")
        if page.do_rules:
            lines.extend(["", "## Do"])
            lines.extend(f"- {r}" for r in page.do_rules)
        if page.avoid_rules:
            lines.extend(["", "## Avoid"])
            lines.extend(f"- {r}" for r in page.avoid_rules)
        if page.winning_hooks:
            lines.extend(["", "## Winning Hooks"])
            lines.extend(f"- {h}" for h in page.winning_hooks)
        if page.competitors:
            lines.extend(["", "## Competitors", ", ".join(page.competitors)])
        return "\n".join(lines) + "\n"
