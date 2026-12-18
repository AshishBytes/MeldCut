"""Reference-driven AI Editor: style rules, reference notes, storyboard plan, and 9.7+ critic gate."""

from __future__ import annotations

import json
import os
import re
import tempfile
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from meldcut.projects.service import ProjectError

CRITIC_PASS_SCORE = 9.7
DEFAULT_EDITOR_ROOT = Path("workspaces/editor")
NOTE_PATTERN = re.compile(r"^(?P<ref>[^,]+),\s*(?P<start>\d{1,2}:\d{2}(?::\d{2})?)-(?P<end>\d{1,2}:\d{2}(?::\d{2})?)\s*:\s*(?P<note>.+)$")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _atomic_write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    encoded = json.dumps(payload, indent=2) + "\n"
    fd, tmp_name = tempfile.mkstemp(prefix=".edit-", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(encoded)
        os.replace(tmp_name, path)
    except Exception:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise


@dataclass(frozen=True)
class ReferenceNote:
    """One timestamped editing reference cue from references/NOTES.txt."""

    reference_name: str
    start_time: str
    end_time: str
    instruction: str


@dataclass(frozen=True)
class CriticResult:
    """Independent critic evaluation; must score >= 9.7 with 0 blockers to pass."""

    score: float
    blockers: tuple[str, ...]
    notes: str
    passed: bool


@dataclass
class EditPlan:
    """Persisted storyboard/edit plan for a raw-footage editing session."""

    session_id: str
    channel_id: str
    title: str
    raw_footage_dir: str
    references_dir: str
    brolls_dir: str
    style_rules_path: str
    reference_notes: list[dict[str, Any]] = field(default_factory=list)
    storyboard: list[dict[str, Any]] = field(default_factory=list)
    status: str = "draft_plan"  # "draft_plan" | "plan_approved" | "edited" | "critic_passed" | "human_approved"
    critic: dict[str, Any] | None = None
    output_path: str = ""
    created_at: str = ""
    updated_at: str = ""


def parse_reference_notes(notes_path: Path) -> list[ReferenceNote]:
    """Parse lines like 'Ref 2, 00:45-01:20: motion graphics' from references/NOTES.txt."""
    if not notes_path.is_file():
        return []
    parsed: list[ReferenceNote] = []
    for raw_line in notes_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        match = NOTE_PATTERN.match(line)
        if match:
            parsed.append(
                ReferenceNote(
                    reference_name=match.group("ref").strip(),
                    start_time=match.group("start").strip(),
                    end_time=match.group("end").strip(),
                    instruction=match.group("note").strip(),
                )
            )
        else:
            parsed.append(
                ReferenceNote(reference_name="general", start_time="00:00", end_time="end", instruction=line)
            )
    return parsed


class EditorService:
    """Manages reference-driven long-form & Reels editing sessions."""

    def __init__(self, root: Path = DEFAULT_EDITOR_ROOT) -> None:
        self.root = root.resolve()

    def _session_dir(self, session_id: str) -> Path:
        if not session_id or "/" in session_id or "\\" in session_id or ".." in session_id:
            raise ProjectError(f"Invalid editor session_id: {session_id}")
        return self.root / session_id

    def create_session(
        self,
        *,
        title: str,
        channel_id: str = "default",
        style_rules: str = "",
        raw_footage: list[str] | None = None,
    ) -> EditPlan:
        """Create a new AI Editor workspace with raw footage, references, B-rolls, and STYLE_RULES.md."""
        if not title.strip():
            raise ProjectError("Editor session title cannot be empty.")
        session_id = f"edit-{uuid4().hex[:10]}"
        sdir = self._session_dir(session_id)
        raw_dir = sdir / "raw_footage"
        ref_dir = sdir / "references"
        broll_dir = sdir / "b_rolls"
        out_dir = sdir / "output"
        for d in (raw_dir, ref_dir, broll_dir, out_dir):
            d.mkdir(parents=True, exist_ok=True)

        rules_path = sdir / "STYLE_RULES.md"
        if style_rules.strip():
            rules_text = style_rules.strip() + "\n"
        else:
            from meldcut.brain.service import BrainService

            rules_text = BrainService().compose_prompt_context(channel_id, task="editor")
        rules_path.write_text(rules_text, encoding="utf-8")
        notes_path = ref_dir / "NOTES.txt"
        notes_path.write_text("# Example: Ref 1, 00:15-00:30: fast zoom + whoosh SFX\n", encoding="utf-8")

        storyboard = [
            {
                "beat": idx + 1,
                "source": item,
                "action": "remove_pauses_and_retakes",
                "sfx": ["whoosh", "pop"],
                "broll": "match_if_available",
            }
            for idx, item in enumerate(raw_footage or ["main_recording.mp4"])
        ]

        now = _now()
        plan = EditPlan(
            session_id=session_id,
            channel_id=channel_id,
            title=title.strip(),
            raw_footage_dir=str(raw_dir),
            references_dir=str(ref_dir),
            brolls_dir=str(broll_dir),
            style_rules_path=str(rules_path),
            reference_notes=[asdict(n) for n in parse_reference_notes(notes_path)],
            storyboard=storyboard,
            status="draft_plan",
            created_at=now,
            updated_at=now,
        )
        _atomic_write_json(sdir / "plan.json", asdict(plan))
        return plan

    def get_session(self, session_id: str) -> EditPlan:
        path = self._session_dir(session_id) / "plan.json"
        if not path.is_file():
            raise ProjectError(f"Editor session '{session_id}' does not exist.")
        return EditPlan(**json.loads(path.read_text(encoding="utf-8")))

    def list_sessions(self) -> list[EditPlan]:
        if not self.root.is_dir():
            return []
        sessions: list[EditPlan] = []
        for entry in sorted(self.root.iterdir(), reverse=True):
            plan_file = entry / "plan.json"
            if plan_file.is_file():
                sessions.append(EditPlan(**json.loads(plan_file.read_text(encoding="utf-8"))))
        sessions.sort(key=lambda s: s.created_at, reverse=True)
        return sessions

    def approve_plan(self, session_id: str) -> EditPlan:
        plan = self.get_session(session_id)
        plan.status = "plan_approved"
        plan.updated_at = _now()
        _atomic_write_json(self._session_dir(session_id) / "plan.json", asdict(plan))
        return plan

    def record_critic_review(
        self,
        session_id: str,
        *,
        score: float,
        blockers: list[str] | None = None,
        notes: str = "",
    ) -> EditPlan:
        """Enforce PDF 1's >= 9.7/10 + 0 blockers Critic Agent gate."""
        if not (0.0 <= score <= 10.0):
            raise ProjectError("Critic score must be between 0.0 and 10.0.")
        plan = self.get_session(session_id)
        blocker_tuple = tuple(b.strip() for b in (blockers or []) if b.strip())
        passed = score >= CRITIC_PASS_SCORE and len(blocker_tuple) == 0
        critic = CriticResult(score=round(score, 2), blockers=blocker_tuple, notes=notes.strip(), passed=passed)
        plan.critic = {**asdict(critic), "blockers": list(critic.blockers)}
        plan.status = "critic_passed" if passed else "edited"
        plan.updated_at = _now()
        _atomic_write_json(self._session_dir(session_id) / "plan.json", asdict(plan))
        return plan

    def approve_final(self, session_id: str) -> EditPlan:
        """Human final sign-off after critic_passed."""
        plan = self.get_session(session_id)
        if plan.status != "critic_passed":
            raise ProjectError(
                f"Cannot approve final edit until critic passes (>= {CRITIC_PASS_SCORE} with 0 blockers)."
            )
        plan.status = "human_approved"
        plan.updated_at = _now()
        _atomic_write_json(self._session_dir(session_id) / "plan.json", asdict(plan))
        return plan
